"""The optional Parquet export holds the rows of the CSV exports, with types. The tests
that read Parquet need the `parquet` extra; CI installs it."""

import argparse
import datetime
import sys
from pathlib import Path

import pytest

from observatory.__main__ import cmd_parquet, cmd_refresh
from observatory.export import EXPORT_COLUMNS, export_rows
from observatory.notice import ESMA_DISCLAIMER
from observatory.parquet import (
    DATE_COLUMNS,
    FLAG_COLUMNS,
    LIST_COLUMNS,
    NUMBER_COLUMNS,
    typed,
)
from observatory.store import load_latest, read_changelog
from test_pipeline import FIXTURES, args_for, seed_readme


@pytest.fixture
def data(tmp_path: Path) -> Path:
    seed_readme(tmp_path)
    (tmp_path / "data").mkdir()
    assert cmd_refresh(args_for(tmp_path, "2026-10-19", FIXTURES)) == 0
    return tmp_path / "data"


def _run(data: Path, out: Path) -> int:
    return cmd_parquet(argparse.Namespace(data_dir=str(data), out=str(out)))


def _cell(value: object) -> str:
    """A typed value back as its CSV cell."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "|".join(value)
    return value.isoformat() if isinstance(value, datetime.date) else str(value)


def test_every_typed_column_is_an_export_column() -> None:
    columns = {column for export in EXPORT_COLUMNS.values() for column in export}
    assert DATE_COLUMNS | LIST_COLUMNS | FLAG_COLUMNS | NUMBER_COLUMNS <= columns
    assert {column for column in columns if column.endswith("_date")} <= DATE_COLUMNS


def test_blank_cells_have_the_documented_values() -> None:
    assert typed("withdrawal_date", "") is None
    assert typed("services", "") == []
    assert typed("modification_noted", "") is None
    assert typed("lei", "") == ""


def test_parquet_files_hold_the_rows_of_the_csv_exports(data: Path, tmp_path: Path) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    assert _run(data, tmp_path / "parquet") == 0
    snapshot = load_latest(data)
    assert snapshot is not None
    for name, rows in export_rows(snapshot, read_changelog(data)).items():
        table = pq.read_table(tmp_path / "parquet" / f"{name}.parquet")
        assert tuple(table.column_names) == EXPORT_COLUMNS[name]
        read = [{key: _cell(value) for key, value in row.items()} for row in table.to_pylist()]
        assert read == [{column: row[column] for column in EXPORT_COLUMNS[name]} for row in rows]
        assert table.schema.metadata[b"snapshot_date"] == b"2026-10-19"
        assert table.schema.metadata[b"notice"].decode("utf-8") == ESMA_DISCLAIMER


def test_parquet_columns_are_typed(data: Path, tmp_path: Path) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    assert _run(data, tmp_path / "parquet") == 0
    first = pq.read_table(tmp_path / "parquet" / "casps.parquet").to_pylist()[0]
    assert first["authorisation_date"] == datetime.date(2026, 1, 15)
    assert first["services"] == ["a", "c"]
    changes = pq.read_table(tmp_path / "parquet" / "changes.parquet").to_pylist()
    assert [row["record_version"] for row in changes] == [
        record.record_version for record in read_changelog(data)
    ]


def test_without_pyarrow_the_command_says_what_to_install(
    data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    assert _run(data, tmp_path / "parquet") == 1
    assert "uv sync --extra parquet" in capsys.readouterr().err
    assert not (tmp_path / "parquet").exists()
