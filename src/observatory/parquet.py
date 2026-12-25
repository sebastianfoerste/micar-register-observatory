"""Optional Parquet copies of the CSV exports: `python -m observatory parquet --out DIR`.

Needs pyarrow, which only the `parquet` extra installs (`uv sync --extra parquet`);
nothing else in the observatory imports it. The files are written for local use and
are not committed: Parquet bytes depend on the pyarrow version, so they could not be
checked against the recorded data as the CSV exports are.

Same rows, column names and column order as data/exports/*.csv, with types: dates are
dates and the lists the CSV joins with "|" are lists. A blank date or flag is null; a
blank text cell stays "" and a blank list is empty, as in the snapshot JSON.
"""

from __future__ import annotations

import datetime
import importlib
from pathlib import Path
from typing import Any

from observatory.export import EXPORT_COLUMNS, export_rows
from observatory.models import ChangeRecord, Snapshot
from observatory.notice import DATA_NOTICE_URL, ESMA_DISCLAIMER, ESMA_PUBLISHER

DATE_COLUMNS = {
    "snapshot_date",
    "authorisation_date",
    "withdrawal_date",
    "offer_start_date",
    "decision_date",
    "last_update",
}
LIST_COLUMNS = {
    "services",
    "service_countries",
    "offer_countries",
    "dti",
    "subtypes",
    "changed_fields",
}
FLAG_COLUMNS = {"modification_noted"}
NUMBER_COLUMNS = {"record_version"}


class ParquetUnavailable(RuntimeError):
    """pyarrow is not installed."""


def _pyarrow() -> tuple[Any, Any]:
    try:
        return importlib.import_module("pyarrow"), importlib.import_module("pyarrow.parquet")
    except ImportError as error:
        raise ParquetUnavailable(
            "the Parquet export needs pyarrow; install it with `uv sync --extra parquet`"
        ) from error


def typed(column: str, cell: str) -> object:
    """A CSV cell as the value its Parquet column holds."""
    if column in DATE_COLUMNS:
        return datetime.date.fromisoformat(cell) if cell else None
    if column in LIST_COLUMNS:
        return cell.split("|") if cell else []
    if column in FLAG_COLUMNS:
        return cell == "true" if cell else None
    if column in NUMBER_COLUMNS:
        return int(cell)
    return cell


def _schema(pa: Any, name: str, snapshot_date: str) -> Any:
    def kind(column: str) -> Any:
        if column in DATE_COLUMNS:
            return pa.date32()
        if column in LIST_COLUMNS:
            return pa.list_(pa.string())
        if column in FLAG_COLUMNS:
            return pa.bool_()
        return pa.int64() if column in NUMBER_COLUMNS else pa.string()

    return pa.schema(
        [(column, kind(column)) for column in EXPORT_COLUMNS[name]],
        # A Parquet file travels without the repository, so it carries the source,
        # ESMA's disclaimer and the snapshot date itself.
        metadata={
            "snapshot_date": snapshot_date,
            "source": f"{ESMA_PUBLISHER}, interim MiCA register",
            "notice": ESMA_DISCLAIMER,
            "data_notice": DATA_NOTICE_URL,
        },
    )


def write_parquet(folder: Path, snapshot: Snapshot, changes: list[ChangeRecord]) -> list[Path]:
    """Write one Parquet file per CSV export; raises ParquetUnavailable without pyarrow."""
    pa, pq = _pyarrow()
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, rows in export_rows(snapshot, changes).items():
        columns = EXPORT_COLUMNS[name]
        table = pa.Table.from_pylist(
            [{column: typed(column, row[column]) for column in columns} for row in rows],
            schema=_schema(pa, name, snapshot.snapshot_date),
        )
        path = folder / f"{name}.parquet"
        pq.write_table(table, path)
        paths.append(path)
    return paths
