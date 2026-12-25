"""Flat CSV exports of the latest snapshot and of the changelog, under data/exports/.

One file per kind of register plus one for the change records, for people who
want a spreadsheet or a dataframe rather than the nested snapshot JSON. Every
column is a typed field of the snapshot (see docs/data-dictionary.md); the
verbatim ESMA columns stay in the snapshot's `fields`. Lists are joined with
"|", as ESMA's own exports do, and dates are ISO. The files are rewritten from
the recorded data by every refresh and by `render`.

Next to them, manifest.json lists what can be downloaded: the CSV files of the
latest snapshot and every dated snapshot, each with its SHA-256, size and number
of rows (contracts/download-manifest.v1.schema.json). It is computed from the
recorded data alone, so the same data gives the same bytes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from observatory.config import RAW_URL
from observatory.models import ChangeRecord, RegisterEntry, Snapshot
from observatory.normalize import iso_date
from observatory.notice import DATA_NOTICE_URL
from observatory.store import load_snapshot, snapshot_dates

DOWNLOAD_MANIFEST = "manifest.json"
# The manifest's format; a new number only when a field changes its meaning.
DOWNLOAD_MANIFEST_VERSION = 1

ENTRY_COLUMNS = (
    "snapshot_date",
    "register",
    "entry_id",
    "row_key",
    "lei",
    "entity_name",
    "commercial_name",
    "authority",
    "member_state",
)

# The column order of each export; contracts/exports.v1.schema.json lists the same.
EXPORT_COLUMNS: dict[str, tuple[str, ...]] = {
    "casps": (
        *ENTRY_COLUMNS,
        "authorisation_date",
        "withdrawal_date",
        "services",
        "service_countries",
        "website",
        "comments",
        "last_update",
    ),
    "ncasp": (
        *ENTRY_COLUMNS,
        "decision_date",
        "reason",
        "website",
        "comments",
        "last_update",
    ),
    "whitepapers": (
        *ENTRY_COLUMNS,
        "wp_url",
        "format_class",
        "dti_ffg",
        "dti",
        "offer_countries",
        "offer_start_date",
        "authorisation_date",
        "withdrawal_date",
        "casp_name",
        "casp_lei",
        "modification_noted",
        "comments",
        "last_update",
    ),
    "changes": (
        "snapshot_date",
        "register",
        "change",
        "entry_id",
        "lei",
        "entity_name",
        "member_state",
        "wp_url",
        "subtypes",
        "changed_fields",
        "detail",
        "record_version",
        "row_key",
        "row_hash",
    ),
}

# Which registers go into which export.
EXPORT_REGISTERS: dict[str, tuple[str, ...]] = {
    "casps": ("casps",),
    "ncasp": ("ncasp",),
    "whitepapers": ("other-wp", "emt-wp", "art-wp"),
}


def _cell(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "|".join(str(item) for item in value)
    return str(value)


def entry_row(snapshot_date: str, entry: RegisterEntry) -> dict[str, str]:
    """An entry as export cells, for every column any entry export has."""
    values = entry.model_dump(exclude={"fields"})
    values.update(
        snapshot_date=snapshot_date,
        register=entry.register_slug,
        last_update=iso_date(entry.last_update),
    )
    row = {key: _cell(value) for key, value in values.items()}
    if not entry.fields:  # written before the v2 fields: the flag was never computed
        row["modification_noted"] = ""
    return row


def change_row(record: ChangeRecord) -> dict[str, str]:
    values = record.model_dump()
    values.update(
        register=record.register_slug,
        changed_fields=[change.field for change in record.changed_fields],
    )
    return {key: _cell(value) for key, value in values.items()}


def to_csv(columns: tuple[str, ...], rows: Iterable[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def export_rows(
    snapshot: Snapshot, changes: list[ChangeRecord]
) -> dict[str, list[dict[str, str]]]:
    """The rows of every export as cells, by export name."""
    exports = {
        name: [
            entry_row(snapshot.snapshot_date, entry)
            for slug in slugs
            if (register := snapshot.register(slug)) is not None and register.fetched
            for entry in register.rows()
        ]
        for name, slugs in EXPORT_REGISTERS.items()
    }
    exports["changes"] = [change_row(record) for record in changes]
    return exports


def export_tables(snapshot: Snapshot, changes: list[ChangeRecord]) -> dict[str, str]:
    """The CSV text of every export, by name."""
    return {
        name: to_csv(EXPORT_COLUMNS[name], rows)
        for name, rows in export_rows(snapshot, changes).items()
    }


def _file_record(file: str, body: bytes, rows: int) -> dict[str, Any]:
    """One download: its path in the repository, SHA-256, size and number of rows."""
    return {
        "file": file,
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
        "rows": rows,
    }


def download_manifest(
    data_dir: Path, snapshot: Snapshot, changes: list[ChangeRecord]
) -> dict[str, Any]:
    """The download listing: the CSV exports of `snapshot`, then every recorded
    snapshot under data/snapshots/, oldest first, with its rows per register."""
    exports = []
    for name, rows in export_rows(snapshot, changes).items():
        body = to_csv(EXPORT_COLUMNS[name], rows).encode("utf-8")
        exports.append(_file_record(f"data/exports/{name}.csv", body, len(rows)))
    snapshots = []
    for date in snapshot_dates(data_dir):
        registers = {
            register.slug: len(register.rows())
            for register in load_snapshot(data_dir, date).registers
        }
        body = (data_dir / "snapshots" / f"{date}.json").read_bytes()
        record = _file_record(f"data/snapshots/{date}.json", body, sum(registers.values()))
        snapshots.append({"snapshot_date": date, **record, "registers": registers})
    return {
        "manifest_version": DOWNLOAD_MANIFEST_VERSION,
        "snapshot_date": snapshot.snapshot_date,
        "base_url": f"{RAW_URL}/",
        "data_notice": DATA_NOTICE_URL,
        "exports": exports,
        "snapshots": snapshots,
    }


def write_exports(data_dir: Path, snapshot: Snapshot, changes: list[ChangeRecord]) -> list[Path]:
    """Write data/exports/: one CSV file per export, then the manifest."""
    folder = data_dir / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in export_tables(snapshot, changes).items():
        path = folder / f"{name}.csv"
        # Bytes, not text: the manifest's SHA-256 must hold on every platform.
        path.write_bytes(text.encode("utf-8"))
        paths.append(path)
    manifest = download_manifest(data_dir, snapshot, changes)
    path = folder / DOWNLOAD_MANIFEST
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return [*paths, path]
