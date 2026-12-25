"""CLI: refresh the register snapshot, re-render the dashboard, query history.

Usage:
    python -m observatory refresh [--date YYYY-MM-DD] [--data-dir data] [--fixtures DIR]
                                  [--accept-shrink] [--force] [--no-archive]
                                  [--monitor-report PATH]
    python -m observatory render  [--data-dir data]
    python -m observatory monitor [--state PATH] [--report PATH] [--save] [--no-archive]
    python -m observatory asof    (--lei LEI | --name TEXT) [--date YYYY-MM-DD]
                                  [--register SLUG] [--json]
    python -m observatory parquet --out DIR [--data-dir data]

`refresh` and `render` rewrite DASHBOARD.md, the README summary block,
docs/feed.json, docs/changes.atom, data/exports/ and the latest digest under
digests/.
`--fixtures DIR` reads `<slug>.csv` files from DIR instead of fetching ESMA —
used by tests and offline runs. `--accept-shrink` records an export that would
otherwise be quarantined for a sharp drop in rows (see diff.export_shrinks).
A refresh is skipped, and records nothing, when an export was already fetched
(recorded or quarantined) within the last REFRESH_WINDOW_DAYS days: the weekly
workflow has a fallback slot that must not add a second snapshot to a week.
`--force` and `--accept-shrink` fetch anyway.
An export that ESMA's CDN refuses (a 403 from the CloudFront edge, as the
GitHub-hosted runner got on 2026-10-26) is taken from the newest copy in the
Wayback Machine when that copy is at most MAX_ARCHIVE_AGE_DAYS old; the snapshot
and the feed say so (`fetched_from`, `archived_at`), as do the raw manifest
(`url`, `archived_at`) and the dashboard. `--no-archive` fails instead of using
an archived copy.
`asof` prints what the last snapshot recorded on or before a date lists for a
firm, the firm's recorded changes up to then, and where the exports behind the
answer came from (SHA-256, Last-Modified header, download time and, when the raw
file is kept, a command that checks it).

Every refresh that fetches runs the source monitor (observatory.monitor) on the
bytes it used, from ESMA or from the archive, and on ESMA's MiCA page. It prints
annotations, saves the observation to `<data-dir>/source-monitor.json` with
whatever the refresh records, and never changes the refresh's exit status.
`--monitor-report PATH` also writes the Markdown report there and, inside GitHub
Actions, appends it to the job summary and sets the step outputs `monitor`
(issue, unknown, ok, or skipped when nothing was fetched), `fingerprint` and
`report`. `monitor` runs the same checks on a fresh download without recording
anything; it compares with `--state` (default `<data-dir>/source-monitor.json`),
saves only with `--save`, and exits 1 unless the outcome is ok.
`parquet` writes the rows of data/exports/*.csv as typed Parquet files to a folder
of your choice; it needs the `parquet` extra (`uv sync --extra parquet`).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import secrets
import sys
from collections.abc import Mapping
from pathlib import Path

from observatory.asof import as_of, render_text
from observatory.config import MICA_PAGE_URL, SOURCES, RegisterSource
from observatory.diff import Shrink, diff_snapshots, export_shrinks
from observatory.digest import write_atom, write_digests
from observatory.export import write_exports
from observatory.fetch import Download, fetch_export, fetch_url, utc_now
from observatory.models import ChangeRecord, RegisterSnapshot, Snapshot
from observatory.monitor import (
    STATE_FILE,
    MonitorReport,
    Outcome,
    annotation_lines,
    failed_report,
    load_state,
    run_monitor,
    save_state,
)
from observatory.normalize import column_drift, parse_register, unplaced_service_labels
from observatory.parquet import ParquetUnavailable, write_parquet
from observatory.render import (
    Quarantine,
    render_dashboard_document,
    render_summary,
    update_readme,
    write_dashboard,
    write_feed,
)
from observatory.store import (
    append_changelog,
    latest_quarantine,
    load_latest,
    quarantine_dates,
    read_changelog,
    save_quarantine,
    save_raw,
    save_snapshot,
    snapshot_dates,
)

# An export fetched this many days or fewer before the snapshot date counts as
# this week's: a second scheduled run then records nothing. Six would skip the
# Monday after a Tuesday-dated fallback snapshot; five does not.
REFRESH_WINDOW_DAYS = 5


def read_fixture(fixtures: Path, source: RegisterSource) -> Download:
    path = fixtures / f"{source.slug}.csv"
    # A fixture stands in for ESMA's file at its configured URL.
    return Download(
        body=path.read_bytes(),
        url=f"fixture:{path.name}",
        retrieved_at=utc_now(),
        final_url=source.url,
        content_type="text/csv",
    )


def fetch_page(archive: bool = True) -> Download | Exception:
    """ESMA's MiCA page for the source monitor, or the archive's recent copy;
    the error when neither answers."""
    try:
        return fetch_url(MICA_PAGE_URL, archive=archive)
    except Exception as error:  # noqa: BLE001 — the monitor reports it
        return error


def build_snapshot(
    snapshot_date: str,
    fixtures: Path | None,
    archive: bool = True,
    fetched: dict[str, Download | Exception] | None = None,
) -> tuple[Snapshot, dict[str, Download]]:
    """Fetch and parse every source; also return the downloads, by slug.

    `archive` allows the Wayback Machine to stand in for an export ESMA refuses.
    `fetched`, when given, receives every download by slug, including those that
    failed to parse, or the error that left a source without one.
    """
    registers = []
    downloads: dict[str, Download] = {}
    for source in SOURCES:
        try:
            if fixtures is not None:
                download = read_fixture(fixtures, source)
            else:
                download = fetch_export(source, archive=archive)
            if fetched is not None:
                fetched[source.slug] = download
            if download.archived_at:
                print(
                    f"::warning title=Archived copy used::{source.slug}: ESMA refused the "
                    f"download; using the Wayback Machine's copy captured "
                    f"{download.archived_at} ({download.url})"
                )
            parsed = parse_register(source, download.body, enforce_min_rows=fixtures is None)
            downloads[source.slug] = download
            registers.append(
                RegisterSnapshot(
                    slug=source.slug,
                    title=source.title,
                    kind=source.kind,
                    source_url=source.url,
                    fetched=True,
                    entries=parsed.entries,
                    columns=parsed.columns,
                    source_last_modified=download.last_modified,
                    source_sha256=hashlib.sha256(download.body).hexdigest(),
                    fetched_from=download.url,
                    archived_at=download.archived_at,
                )
            )
        except Exception as error:  # noqa: BLE001 — one failed source must not kill the run
            if fetched is not None:
                fetched.setdefault(source.slug, error)
            registers.append(
                RegisterSnapshot(
                    slug=source.slug,
                    title=source.title,
                    kind=source.kind,
                    source_url=source.url,
                    fetched=False,
                    # Room for ESMA's described refusal and the archive's reason
                    # (fetch.SourceUnavailable); a failed source is never recorded.
                    fetch_error=str(error)[:2000],
                )
            )
    return Snapshot(snapshot_date=snapshot_date, registers=registers), downloads


def report_column_drift(snapshot: Snapshot) -> list[str]:
    """Warn (as a GitHub Actions annotation) when ESMA changed a file's columns."""
    warnings = []
    for source in SOURCES:
        register = snapshot.register(source.slug)
        if register is None or not register.fetched:
            continue
        added, dropped = column_drift(source, register.columns)
        if added or dropped:
            warnings.append(
                f"::warning title=ESMA source change::{source.slug}: "
                f"columns added {added}, dropped {dropped}"
            )
    for warning in warnings:
        print(warning)
    return warnings


def report_unplaced_services(snapshot: Snapshot) -> list[str]:
    """Warn when service labels match no service: the count, never register text."""
    warnings = []
    for register in snapshot.registers:
        count = sum(
            unplaced_service_labels(entry.fields.get("ac_serviceCode", ""))
            for entry in register.rows()
        )
        if count:
            warnings.append(
                f"::warning title=Unplaced service labels::{register.slug}: "
                f"{count} label(s) in ac_serviceCode match no service"
            )
    for warning in warnings:
        print(warning)
    return warnings


def unconfirmed_shrinks(
    data_dir: Path, previous: Snapshot | None, current: Snapshot
) -> list[Shrink]:
    """Sharp drops in rows that the previous, quarantined export did not show too.

    One export with a sharp drop is set aside; when the next export shows the
    same register just as far below the last recorded snapshot, the drop is real.
    """
    shrinks = export_shrinks(previous, current)
    if previous is None or not shrinks:
        return []
    earlier = latest_quarantine(data_dir, previous.snapshot_date)
    confirmed = {shrink.slug for shrink in export_shrinks(previous, earlier)} if earlier else set()
    for shrink in shrinks:
        if shrink.slug in confirmed:
            print(
                f"::notice title=Register drop confirmed::{shrink.describe()} in two "
                "consecutive exports; recording it"
            )
    return [shrink for shrink in shrinks if shrink.slug not in confirmed]


def pending_quarantine(data_dir: Path, snapshot: Snapshot) -> Quarantine | None:
    """The export set aside after `snapshot`, when the last refresh quarantined one."""
    earlier = latest_quarantine(data_dir, snapshot.snapshot_date)
    shrinks = export_shrinks(snapshot, earlier) if earlier else []
    if earlier is None or not shrinks:
        return None
    return Quarantine(snapshot_date=earlier.snapshot_date, shrinks=shrinks)


def publish(
    args: argparse.Namespace,
    snapshot: Snapshot,
    changelog: list[ChangeRecord],
    note: Quarantine | None = None,
) -> None:
    """Rewrite every file derived from the recorded data: DASHBOARD.md, the README
    summary block, docs/feed.json, data/exports/, the digests and docs/changes.atom."""
    data_dir = Path(args.data_dir)
    write_dashboard(Path(args.dashboard), render_dashboard_document(snapshot, changelog, note))
    update_readme(Path(args.readme), render_summary(snapshot, changelog, note))
    write_feed(Path(args.feed), snapshot, changelog, note)
    write_exports(data_dir, snapshot, changelog)
    write_digests(Path(args.digests), data_dir, changelog)
    write_atom(Path(args.atom), data_dir, changelog)


def quarantine(
    args: argparse.Namespace,
    previous: Snapshot,
    current: Snapshot,
    shrinks: list[Shrink],
    downloads: dict[str, Download],
) -> int:
    """Set the export aside, leave the recorded history alone and say so."""
    data_dir = Path(args.data_dir)
    path = save_quarantine(data_dir, current)
    save_raw(data_dir, current.snapshot_date, downloads, recorded_as="quarantine")
    for shrink in shrinks:
        print(
            f"::warning title=Register export quarantined::{shrink.describe()} since "
            f"{previous.snapshot_date}; the export is kept in {path} and not recorded"
        )
    note = Quarantine(snapshot_date=current.snapshot_date, shrinks=shrinks)
    publish(args, previous, read_changelog(data_dir), note)
    print(
        f"snapshot {current.snapshot_date} quarantined; "
        f"the recorded snapshot stays {previous.snapshot_date}"
    )
    return 0


def fetched_this_week(data_dir: Path, snapshot_date: str) -> str:
    """The date of an export recorded or quarantined within REFRESH_WINDOW_DAYS
    days before `snapshot_date` (or on it); "" when there is none."""
    dates = [day for day in snapshot_dates(data_dir) + quarantine_dates(data_dir) if day]
    if not dates:
        return ""
    newest = max(dates)
    age = (datetime.date.fromisoformat(snapshot_date) - datetime.date.fromisoformat(newest)).days
    return newest if 0 <= age <= REFRESH_WINDOW_DAYS else ""


def write_monitor_report(
    report: MonitorReport | None, path: str | None, environ: Mapping[str, str]
) -> None:
    """Write the report to `path` and, inside GitHub Actions, to the job summary
    and the step outputs. Nothing happens without `path`, so tests and local
    runs never write to a workflow's files. No report: nothing was fetched."""
    if not path:
        return
    if report is None:
        markdown, outcome, fingerprint = "Nothing was fetched, so nothing was checked.\n", "", ""
    else:
        markdown, outcome, fingerprint = (
            report.to_markdown(),
            report.outcome.value,
            report.fingerprint(),
        )
    Path(path).write_text(markdown, encoding="utf-8")
    summary = environ.get("GITHUB_STEP_SUMMARY")
    if summary and report is not None:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")
    output = environ.get("GITHUB_OUTPUT")
    if output:
        # A random delimiter keeps text from ESMA's files from ending the value.
        delimiter = f"report_{secrets.token_hex(16)}"
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"monitor={outcome or 'skipped'}\n")
            handle.write(f"fingerprint={fingerprint}\n")
            handle.write(f"report<<{delimiter}\n{markdown}\n{delimiter}\n")


def check_sources(
    data_dir: Path,
    checked_on: str,
    fetched: Mapping[str, Download | Exception],
    page: Download | Exception | str,
    enforce_floors: bool,
) -> MonitorReport:
    """Run the source monitor against the last saved observation and announce it."""
    state = load_state(data_dir / STATE_FILE)
    report = run_monitor(
        SOURCES,
        fetched,
        page,
        state.observations if state else [],
        checked_on=checked_on,
        previous_checked_on=state.checked_on if state else "",
        enforce_floors=enforce_floors,
    )
    for line in annotation_lines(report):
        print(line)
    return report


def cmd_refresh(args: argparse.Namespace, environ: Mapping[str, str] = os.environ) -> int:
    data_dir = Path(args.data_dir)
    snapshot_date = args.date or datetime.date.today().isoformat()
    fixtures = Path(args.fixtures) if args.fixtures else None
    monitor_report = getattr(args, "monitor_report", None)

    force = bool(getattr(args, "force", False) or args.accept_shrink)
    recent = "" if force else fetched_this_week(data_dir, snapshot_date)
    if recent:
        print(
            f"::notice title=Export already fetched this week::an export dated {recent} is "
            f"recorded or quarantined; {snapshot_date} fetches nothing (use --force to fetch)"
        )
        write_monitor_report(None, monitor_report, environ)
        return 0

    archive = not getattr(args, "no_archive", False)
    used: dict[str, Download | Exception] = {}
    current, downloads = build_snapshot(snapshot_date, fixtures, archive=archive, fetched=used)
    # The monitor checks the bytes this refresh used, whichever source gave them,
    # and only reports: it never stops the refresh.
    page = fetch_page(archive) if fixtures is None else "not fetched in an offline run"
    try:
        report = check_sources(data_dir, snapshot_date, used, page, enforce_floors=fixtures is None)
    except Exception as error:  # noqa: BLE001 — a failing monitor reports UNKNOWN, never stops
        report = failed_report(snapshot_date, error)
        for line in annotation_lines(report):
            print(line)
    write_monitor_report(report, monitor_report, environ)
    failed = [r for r in current.registers if not r.fetched]
    if failed:
        # Fail closed: a partial snapshot would be committed and then trip the
        # freshness gate; better to keep the last good data and fail loudly.
        # The monitor's observation is not saved either.
        for register in failed:
            print(f"refresh failed: {register.slug}: {register.fetch_error}", file=sys.stderr)
        return 1

    report_column_drift(current)
    report_unplaced_services(current)
    save_state(data_dir / STATE_FILE, report)
    previous = load_latest(data_dir)
    unconfirmed = [] if args.accept_shrink else unconfirmed_shrinks(data_dir, previous, current)
    if previous is not None and unconfirmed:
        return quarantine(args, previous, current, unconfirmed, downloads)
    changes = diff_snapshots(previous, current, read_changelog(data_dir))
    save_snapshot(data_dir, current)
    save_raw(data_dir, snapshot_date, downloads, recorded_as="snapshot")
    append_changelog(data_dir, changes)

    publish(args, current, read_changelog(data_dir))

    fetched = sum(1 for register in current.registers if register.fetched)
    print(
        f"snapshot {snapshot_date}: {fetched}/{len(current.registers)} sources, "
        f"{sum(len(r.entries) for r in current.registers)} entries, "
        f"{len(changes)} change records"
    )
    return 0


def cmd_monitor(args: argparse.Namespace) -> int:
    """The source monitor on a fresh download, without recording anything."""
    data_dir = Path(args.data_dir)
    state_path = Path(args.state) if args.state else data_dir / STATE_FILE
    archive = not args.no_archive
    fetched: dict[str, Download | Exception] = {}
    for source in SOURCES:
        try:
            fetched[source.slug] = fetch_export(source, archive=archive)
        except Exception as error:  # noqa: BLE001 — the monitor reports it
            fetched[source.slug] = error
    state = load_state(state_path)
    report = run_monitor(
        SOURCES,
        fetched,
        fetch_page(archive),
        state.observations if state else [],
        checked_on=args.date or datetime.date.today().isoformat(),
        previous_checked_on=state.checked_on if state else "",
    )
    markdown = report.to_markdown()
    print(markdown)
    if args.report:
        Path(args.report).write_text(markdown, encoding="utf-8")
    if args.save:
        save_state(state_path, report)
    return 0 if report.outcome is Outcome.OK else 1


def cmd_render(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir)
    snapshot = load_latest(data_dir)
    if snapshot is None:
        print("no snapshot found; run refresh first", file=sys.stderr)
        return 1
    publish(args, snapshot, read_changelog(data_dir), pending_quarantine(data_dir, snapshot))
    print(f"rendered dashboard for snapshot {snapshot.snapshot_date}")
    return 0


def cmd_asof(args: argparse.Namespace) -> int:
    date = args.date or datetime.date.today().isoformat()
    answer = as_of(
        Path(args.data_dir),
        date,
        lei=args.lei or "",
        name=args.name or "",
        register=args.register or "",
    )
    if args.json:
        print(json.dumps(answer.to_json(), ensure_ascii=False, indent=1))
    else:
        print(render_text(answer), end="")
    return 0 if answer.snapshot_date else 1


def cmd_parquet(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir)
    snapshot = load_latest(data_dir)
    if snapshot is None:
        print("no snapshot found; run refresh first", file=sys.stderr)
        return 1
    try:
        paths = write_parquet(Path(args.out), snapshot, read_changelog(data_dir))
    except ParquetUnavailable as error:
        print(error, file=sys.stderr)
        return 1
    print(f"snapshot {snapshot.snapshot_date}: wrote {', '.join(map(str, paths))}")
    return 0


def iso_day(value: str) -> str:
    return datetime.date.fromisoformat(value).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser(prog="observatory")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--readme", default="README.md")
    parser.add_argument("--dashboard", default="DASHBOARD.md")
    parser.add_argument("--feed", default="docs/feed.json")
    parser.add_argument("--atom", default="docs/changes.atom")
    parser.add_argument("--digests", default="digests")
    subparsers = parser.add_subparsers(dest="command", required=True)

    refresh = subparsers.add_parser("refresh")
    refresh.add_argument("--date", default=None)
    refresh.add_argument("--fixtures", default=None)
    refresh.add_argument("--accept-shrink", action="store_true")
    refresh.add_argument(
        "--force", action="store_true", help="fetch even if an export was fetched this week"
    )
    refresh.add_argument(
        "--no-archive",
        action="store_true",
        help="fail when ESMA refuses an export instead of using the Wayback Machine's copy",
    )
    refresh.add_argument(
        "--monitor-report",
        default=None,
        help="write the source monitor's Markdown report here (and the GitHub step outputs)",
    )
    refresh.set_defaults(func=cmd_refresh)

    monitor = subparsers.add_parser(
        "monitor", help="check ESMA's sources now, without recording anything"
    )
    monitor.add_argument("--state", default=None, help="observation to compare with")
    monitor.add_argument("--report", default=None, help="also write the report here")
    monitor.add_argument("--date", default=None, help="check date for the report")
    monitor.add_argument("--save", action="store_true", help="save the observation to --state")
    monitor.add_argument("--no-archive", action="store_true", help="never use archived copies")
    monitor.set_defaults(func=cmd_monitor)

    render = subparsers.add_parser("render")
    render.set_defaults(func=cmd_render)

    asof = subparsers.add_parser(
        "asof", help="what the register listed for a firm on a date, from the recorded history"
    )
    who = asof.add_mutually_exclusive_group(required=True)
    who.add_argument("--lei", default=None)
    who.add_argument("--name", default=None, help="case-insensitive part of the name")
    asof.add_argument("--date", type=iso_day, default=None, help="YYYY-MM-DD; default today")
    asof.add_argument("--register", choices=[source.slug for source in SOURCES], default=None)
    asof.add_argument("--json", action="store_true")
    asof.set_defaults(func=cmd_asof)

    parquet = subparsers.add_parser(
        "parquet", help="write the exports as typed Parquet files (needs the parquet extra)"
    )
    parquet.add_argument("--out", required=True, help="folder for the .parquet files")
    parquet.set_defaults(func=cmd_parquet)

    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
