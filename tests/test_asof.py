import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import observatory.__main__ as cli
from observatory.__main__ import cmd_refresh
from observatory.asof import as_of, render_text
from observatory.config import SOURCES
from observatory.models import Snapshot
from observatory.store import load_snapshot
from test_pipeline import FIXTURES, args_for, fetch_from, seed_readme

CASP_ONE = "529900CASPONE0000001"
CUSTODY = "529900EXAMPLECUST001"


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Two weekly refreshes: CASP One adds a country, Example Custody leaves the export."""
    seed_readme(tmp_path)
    (tmp_path / "data").mkdir()
    edited = tmp_path / "edited"
    shutil.copytree(FIXTURES, edited)
    casps = edited / "casps.csv"
    lines = casps.read_text(encoding="utf-8").splitlines(keepends=True)
    casps.write_text(
        "".join(line for line in lines if CUSTODY not in line).replace("FR|BE|DE", "FR|BE|DE|IT"),
        encoding="utf-8",
    )
    assert cmd_refresh(args_for(tmp_path, "2026-10-19", FIXTURES)) == 0
    assert cmd_refresh(args_for(tmp_path, "2026-10-26", edited)) == 0
    return tmp_path / "data"


def test_the_answer_comes_from_the_last_snapshot_on_or_before_the_date(data: Path) -> None:
    answer = as_of(data, "2026-10-25", lei=CASP_ONE)
    assert answer.snapshot_date == "2026-10-19"
    assert [row.authorisation_date for row in answer.rows] == ["2026-01-15", "2026-06-01"]
    assert answer.rows[0].service_countries == ["BE", "DE", "FR"]
    assert answer.not_listed_in == ["other-wp", "emt-wp", "art-wp", "ncasp"]
    assert answer.history == []

    later = as_of(data, "2026-10-26", lei=CASP_ONE.lower())
    assert later.snapshot_date == "2026-10-26"
    assert later.rows[0].service_countries == ["BE", "DE", "FR", "IT"]
    [record] = later.history
    assert (record.change, record.subtypes) == ("changed", ["service_countries_added"])


def test_history_follows_a_firm_that_left_the_export(data: Path) -> None:
    before = as_of(data, "2026-10-19", name="example CUSTODY")
    assert [row.withdrawal_date for row in before.rows] == ["2026-04-30"]
    after = as_of(data, "2026-11-30", lei=CUSTODY)
    assert after.snapshot_date == "2026-10-26"
    assert after.rows == [] and "casps" in after.not_listed_in
    assert [(r.snapshot_date, r.change) for r in after.history] == [("2026-10-26", "missing")]


def test_a_register_filter_and_dates_before_the_first_snapshot(data: Path) -> None:
    answer = as_of(data, "2026-10-26", name="unregistered", register="ncasp")
    assert len(answer.rows) == 2 and answer.not_listed_in == []
    assert as_of(data, "2026-10-26", name="unregistered", register="casps").rows == []
    early = as_of(data, "2026-07-01", lei=CASP_ONE)
    assert early.snapshot_date == "" and early.rows == []
    assert render_text(early) == "No snapshot was recorded on or before 2026-07-01.\n"


def test_quarantined_exports_after_the_snapshot_are_named(data: Path) -> None:
    (data / "quarantine").mkdir()
    (data / "quarantine" / "2026-11-02.json").write_text("{}", encoding="utf-8")
    assert as_of(data, "2026-11-01", lei=CASP_ONE).quarantined == []
    answer = as_of(data, "2026-11-05", lei=CASP_ONE)
    assert answer.quarantined == ["2026-11-02"]
    assert "Exports set aside after a sharp drop in rows and not recorded: 2026-11-02." in (
        render_text(answer)
    )


def test_render_text_lists_rows_services_and_changes(data: Path) -> None:
    text = render_text(as_of(data, "2026-10-26", lei=CASP_ONE))
    assert text.startswith(f"LEI {CASP_ONE}, as of 2026-10-26: the snapshot of 2026-10-26")
    assert "Authorised crypto-asset service providers (CASPs): 2 rows" in text
    assert "authorised 2026-01-15; services a, c; service countries BE, DE, FR, IT" in text
    assert "a = providing custody and administration of crypto-assets on behalf of clients" in text
    assert "Not listed in: other-wp, emt-wp, art-wp, ncasp." in text
    assert "2026-10-26  casps     changed   CASP One SAS" in text


def run_cli(data: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "observatory", "--data-dir", str(data), "asof", *args],
        capture_output=True,
        text=True,
    )


def test_the_cli_prints_text_or_json(data: Path) -> None:
    result = run_cli(data, "--lei", CUSTODY, "--date", "2026-10-26", "--json")
    assert result.returncode == 0, result.stderr
    answer = json.loads(result.stdout)
    assert answer["snapshot_date"] == "2026-10-26"
    assert answer["query"] == {"lei": CUSTODY, "name": "", "register": ""}
    assert [record["change"] for record in answer["history"]] == ["missing"]

    text = run_cli(data, "--name", "casp one", "--date", "2026-10-19")
    assert text.returncode == 0 and "CASP One SAS (LEI 529900CASPONE0000001)" in text.stdout
    assert run_cli(data, "--lei", CUSTODY, "--date", "2026-01-01").returncode == 1
    assert run_cli(data, "--lei", CUSTODY, "--date", "19/10/2026").returncode == 2


PROVENANCE_KEYS = [
    "register", "source_sha256", "source_last_modified", "fetched_from", "archived_at",
    "retrieved_at", "raw_file", "verify",
]


def by_register(answer: dict[str, list[dict[str, str | None]]]) -> dict[str, dict[str, str | None]]:
    return {str(item["register"]): item for item in answer["provenance"]}


def rewrite(data: Path, snapshot: Snapshot) -> None:
    (data / "snapshots" / f"{snapshot.snapshot_date}.json").write_text(
        snapshot.model_dump_json(), encoding="utf-8"
    )


@pytest.fixture
def downloaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """One refresh on 2026-11-02: ESMA answers, except for the CASP export, which
    comes from the Wayback Machine."""
    seed_readme(tmp_path)
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(cli, "fetch_export", fetch_from(FIXTURES, {"casps"}, []))
    monkeypatch.setattr(cli, "SOURCES", [s.model_copy(update={"min_rows": 0}) for s in SOURCES])
    args = args_for(tmp_path, "2026-11-02", FIXTURES)
    args.fixtures = None
    assert cmd_refresh(args) == 0
    return tmp_path / "data"


def test_the_answer_says_where_each_export_came_from(downloaded: Path) -> None:
    answer = as_of(downloaded, "2026-11-05", lei=CASP_ONE)
    provenance = by_register(answer.to_json())
    # "Not listed in" rests on the other exports, so they are covered as well.
    assert set(answer.not_listed_in) < set(provenance)
    assert list(provenance) == [source.slug for source in SOURCES]
    assert all(list(item) == PROVENANCE_KEYS for item in provenance.values())

    raw_file = str(downloaded / "raw" / "2026-11-02" / "ncasp.csv.gz")
    sha256 = hashlib.sha256((FIXTURES / "ncasp.csv").read_bytes()).hexdigest()
    ncasp_url = next(source.url for source in SOURCES if source.slug == "ncasp")
    assert provenance["ncasp"] == {
        "register": "ncasp",
        "source_sha256": sha256,
        "source_last_modified": "Fri, 30 Oct 2026 11:27:08 GMT",
        "fetched_from": ncasp_url,
        "archived_at": None,
        "retrieved_at": "2026-11-02T13:15:00Z",
        "raw_file": raw_file,
        "verify": f"gunzip -c {raw_file} | sha256sum",
    }
    text = render_text(answer)
    assert (
        f"  ncasp: SHA-256 {sha256}\n"
        "    Last-Modified Fri, 30 Oct 2026 11:27:08 GMT; downloaded 2026-11-02T13:15:00Z "
        f"from {ncasp_url}\n"
        f"    check: gunzip -c {raw_file} | sha256sum\n" in text
    )
    # The caveat stays: a hash of the export is not ESMA's register on that day.
    assert "(ESMA's export as fetched that week)" in text


def test_the_check_command_gives_the_recorded_hash(downloaded: Path, tmp_path: Path) -> None:
    moved = tmp_path / "data with space"
    shutil.copytree(downloaded, moved)
    [casps] = as_of(moved, "2026-11-02", lei=CASP_ONE, register="casps").provenance
    assert shlex.quote(casps.raw_file) in casps.verify
    result = subprocess.run(["bash", "-c", casps.verify], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split()[0] == casps.source_sha256


def test_an_archived_copy_is_named_as_one(downloaded: Path) -> None:
    answer = as_of(downloaded, "2026-11-02", lei=CASP_ONE)
    casps = by_register(answer.to_json())["casps"]
    copy = f"https://web.archive.org/web/20261102071326id_/{SOURCES[3].url}"
    assert casps["fetched_from"] == copy
    assert casps["archived_at"] == "Mon, 02 Nov 2026 07:13:26 GMT"
    text = render_text(answer)
    assert (
        f"from {copy}, the Wayback Machine's copy captured Mon, 02 Nov 2026 07:13:26 GMT\n" in text
    )
    assert text.count("Wayback Machine") == 1


def test_a_register_filter_limits_the_provenance(downloaded: Path) -> None:
    answer = as_of(downloaded, "2026-11-02", lei=CASP_ONE, register="ncasp")
    assert answer.rows == [] and answer.not_listed_in == ["ncasp"]
    assert [item.register for item in answer.provenance] == ["ncasp"]
    assert "casps: SHA-256" not in render_text(answer)


def test_an_export_that_was_not_fetched_has_no_provenance(downloaded: Path) -> None:
    snapshot = load_snapshot(downloaded, "2026-11-02")
    ncasp = snapshot.register("ncasp")
    assert ncasp is not None
    ncasp.fetched = False
    rewrite(downloaded, snapshot)
    answer = as_of(downloaded, "2026-11-02", lei=CASP_ONE)
    assert "ncasp" not in answer.not_listed_in
    assert "ncasp" not in by_register(answer.to_json())


def test_a_hash_without_a_matching_raw_file_gets_no_command(downloaded: Path) -> None:
    folder = downloaded / "raw" / "2026-11-02"
    (folder / "casps.csv.gz").unlink()
    snapshot = load_snapshot(downloaded, "2026-11-02")
    ncasp = snapshot.register("ncasp")
    assert ncasp is not None
    ncasp.source_sha256 = "0" * 64  # the archived file belongs to another download
    rewrite(downloaded, snapshot)
    answer = as_of(downloaded, "2026-11-02", lei=CASP_ONE)
    provenance = by_register(answer.to_json())
    for slug in ("casps", "ncasp"):
        item = provenance[slug]
        assert item["source_sha256"]
        assert item["retrieved_at"] is item["raw_file"] is item["verify"] is None
    assert provenance["other-wp"]["verify"] is not None
    text = render_text(answer)
    assert text.count("    no raw archive recorded\n") == 2
    assert text.count("check: gunzip") == 3

    shutil.rmtree(folder)
    bare = render_text(as_of(downloaded, "2026-11-02", lei=CASP_ONE))
    assert bare.count("    no raw archive recorded\n") == 5 and "gunzip" not in bare


def test_a_snapshot_without_download_fields_says_so(data: Path) -> None:
    snapshot = load_snapshot(data, "2026-10-19")
    snapshot.snapshot_date = "2026-10-12"
    for register in snapshot.registers:
        register.source_sha256 = register.source_last_modified = register.fetched_from = ""
        for entry in register.entries:
            entry.fields = {}
    rewrite(data, snapshot)
    answer = as_of(data, "2026-10-13", lei=CASP_ONE)
    assert answer.snapshot_date == "2026-10-12"
    for item in answer.to_json()["provenance"]:
        assert list(item) == PROVENANCE_KEYS
        assert [value for key, value in item.items() if key != "register"] == [None] * 7
    text = render_text(answer)
    assert (
        "Not recorded for this snapshot: the exports' SHA-256, Last-Modified header, download "
        "time and raw files. No snapshot up to 2026-10-12 has them.\n" in text
    )
    assert "gunzip" not in text and "no raw archive recorded" not in text


def test_the_first_snapshot_with_hashes_has_no_download_address(data: Path) -> None:
    # The snapshot of 2026-10-19 was written before `fetched_from` and `archived_at`
    # existed; the data dictionary reads them as empty.
    snapshot = load_snapshot(data, "2026-10-19")
    for register in snapshot.registers:
        register.fetched_from = ""
    rewrite(data, snapshot)
    answer = as_of(data, "2026-10-19", lei=CASP_ONE, register="casps")
    [casps] = answer.to_json()["provenance"]
    assert casps["fetched_from"] is None and casps["archived_at"] is None
    assert casps["source_last_modified"] is None  # the fixtures carry no header
    assert casps["retrieved_at"] and casps["verify"]
    assert f"    no Last-Modified header; downloaded {casps['retrieved_at']}\n" in (
        render_text(answer)
    )


def test_no_snapshot_means_no_provenance(data: Path) -> None:
    assert as_of(data, "2026-07-01", lei=CASP_ONE).to_json()["provenance"] == []
