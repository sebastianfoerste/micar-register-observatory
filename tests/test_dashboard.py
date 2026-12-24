from pathlib import Path

from observatory.config import SOURCES
from observatory.models import ChangeRecord, RegisterEntry, RegisterSnapshot, Snapshot
from observatory.normalize import normalize_csv
from observatory.render import http_date, render_dashboard, render_summary

FIXTURES = Path(__file__).parent / "fixtures"


def register(slug: str, entries: list[RegisterEntry]) -> RegisterSnapshot:
    source = next(s for s in SOURCES if s.slug == slug)
    return RegisterSnapshot(
        slug=slug, title=source.title, kind=source.kind, source_url=source.url,
        fetched=True, entries=entries,
    )


def fixture_register(slug: str) -> RegisterSnapshot:
    source = next(s for s in SOURCES if s.slug == slug)
    return register(slug, normalize_csv(source, (FIXTURES / f"{slug}.csv").read_bytes()))


def test_totals_count_rows_and_entities_and_casp_withdrawal_dates():
    snapshot = Snapshot(
        snapshot_date="2026-10-19",
        registers=[fixture_register("other-wp"), fixture_register("casps")],
    )
    dashboard = render_dashboard(snapshot, [])
    assert "| Register | Rows | Entities | Source status |" in dashboard
    assert "Authorised crypto-asset service providers (CASPs)](" in dashboard
    assert "| 4 | 3 | ok |" in dashboard  # CASP One SAS has two authorisation rows
    assert (
        "CASP register: 3 firms in 4 rows, 1 of them with a withdrawal date "
        "(`ac_authorisationEndDate`)." in dashboard
    )


def test_header_lines_of_older_snapshots_are_not_counted():
    casps = fixture_register("casps")
    v1_rows = [entry.model_copy(update={"fields": {}}) for entry in casps.entries]
    echo = v1_rows[0].model_copy(
        update={
            "authority": "ae_competentAuthority", "entity_name": "ae_lei_name", "lei": "ae_lei",
            "member_state": "ae_homeMemberState",
        }
    )
    snapshot = Snapshot(
        snapshot_date="2026-10-12", registers=[register("casps", [*v1_rows, echo])]
    )
    dashboard = render_dashboard(snapshot, [])
    assert "| 4 | 3 | ok |" in dashboard
    # A v1 snapshot has no withdrawal dates to count, so none are claimed.
    assert "CASP register: 3 firms in 4 rows." in dashboard


def test_the_source_status_gives_the_date_esma_last_modified_the_file():
    casps = fixture_register("casps")
    casps.source_last_modified = "Tue, 07 Oct 2026 09:12:44 GMT"
    dashboard = render_dashboard(Snapshot(snapshot_date="2026-10-19", registers=[casps]), [])
    assert "| 4 | 3 | ok (file modified 2026-10-07) |" in dashboard
    assert http_date("") == "" and http_date("not a date") == ""


def test_the_source_status_says_when_an_archived_copy_was_used():
    casps = fixture_register("casps")
    casps.source_last_modified = "Fri, 30 Oct 2026 11:27:08 GMT"
    casps.archived_at = "Mon, 02 Nov 2026 07:13:26 GMT"
    casps.fetched_from = f"https://web.archive.org/web/20261102071326id_/{casps.source_url}"
    dashboard = render_dashboard(Snapshot(snapshot_date="2026-11-02", registers=[casps]), [])
    assert (
        "| 4 | 3 | ok (file modified 2026-10-30; archived copy from the Wayback Machine, "
        "captured 2026-11-02) |" in dashboard
    )
    # The link stays the ESMA export, whatever served the bytes.
    assert f"]({casps.source_url}) |" in dashboard
    casps.source_last_modified = ""
    casps.archived_at = "not | a date"
    dashboard = render_dashboard(Snapshot(snapshot_date="2026-11-02", registers=[casps]), [])
    assert "| ok (archived copy from the Wayback Machine, captured not \\| a date) |" in dashboard


def _changes_table(changes: list[ChangeRecord]) -> list[str]:
    snapshot = Snapshot(snapshot_date="2026-10-19", registers=[fixture_register("other-wp")])
    dashboard = render_dashboard(snapshot, changes)
    start = dashboard.index("| Change | Register | Entity | MS | Link |")
    rows = dashboard[start:].splitlines()[2:]
    return [row for row in rows if row.startswith("| ")]


def _change(entity_name: str, member_state: str = "DE", wp_url: str = "") -> ChangeRecord:
    return ChangeRecord(
        snapshot_date="2026-10-19", register_slug="other-wp", change="added",
        entry_id="e1", entity_name=entity_name, member_state=member_state, wp_url=wp_url,
    )


def test_register_values_are_escaped_in_the_changes_table():
    rows = _changes_table(
        [
            _change("Issuer A|B Ltd", "C*", "https://example.invalid/wp]"),
            _change("Issuer Two\nLines", "DE", "https://a.invalid/one\nhttps://b.invalid/two"),
            _change("Issuer Three", "FR", "www.example.invalid/whitepaper"),
            _change("Issuer Four", "IT", "EMT_NO_WP"),
            _change("Issuer Five", "NL", "https://example.invalid/wp (final).pdf"),
        ]
    )
    assert len(rows) == 5
    for row in rows:
        assert row.count(" | ") == 4 and row.endswith(" |"), row
    pipe, two_urls, bare, code, parens = rows
    assert "| Issuer A\\|B Ltd | C\\* |" in pipe
    assert "[https://example.invalid/wp\\]](https://example.invalid/wp%5D)" in pipe
    assert "| Issuer Two Lines |" in two_urls  # a newline cannot split a table row
    assert "](" not in two_urls and "https://a.invalid/one https://b.invalid/two" in two_urls
    assert "[www.example.invalid/whitepaper](https://www.example.invalid/whitepaper)" in bare
    assert "EMT\\_NO\\_WP" in code and "](" not in code
    assert "](" not in parens and "wp (final).pdf" in parens


def test_long_labels_are_cut_before_they_are_escaped():
    url = "https://example.invalid/" + "a_" * 40
    (row,) = _changes_table([_change("Issuer Six", "LU", url)])
    label = row.split("[", 1)[1].split("](", 1)[0]
    assert label.endswith("...") and not label.endswith("\\...")
    assert "\\_" in label  # escaped, after the cut


def test_a_fetch_error_is_escaped_in_the_source_status():
    failed = RegisterSnapshot(
        slug="casps", title="CASPs", kind="entity", source_url="u", fetched=False,
        fetch_error="HTTP Error 403: Forbidden (server=x|y)",
    )
    dashboard = render_dashboard(Snapshot(snapshot_date="2026-10-19", registers=[failed]), [])
    assert "| fetch failed: HTTP Error 403: Forbidden (server=x\\|y) |" in dashboard


def test_member_states_are_escaped_in_the_member_state_table():
    entry = fixture_register("other-wp").entries[0].model_copy(update={"member_state": "D|E"})
    snapshot = Snapshot(
        snapshot_date="2026-10-19",
        registers=[register("other-wp", [entry])],
    )
    assert "| D\\|E | 1 |" in render_dashboard(snapshot, [])


def test_the_summary_gives_totals_and_counts_without_register_values():
    snapshot = Snapshot(
        snapshot_date="2026-10-19",
        registers=[fixture_register("other-wp"), fixture_register("casps")],
    )
    summary = render_summary(snapshot, [])
    other, casps = snapshot.registers
    assert summary.startswith("**Register snapshot: 2026-10-19**")
    assert (
        f"Rows/entities: Title II white papers {len(other.rows())}/{other.entity_count()}, "
        f"CASPs {len(casps.rows())}/{casps.entity_count()}." in summary
    )
    assert "No register changes since the previous snapshot." in summary
    assert "[DASHBOARD.md](DASHBOARD.md)" in summary
    assert "|" not in summary  # no tables, no register values


def _section(markdown: str, heading: str) -> list[str]:
    """The non-empty lines under one `###` heading, up to the next one; [] without it."""
    lines = markdown.splitlines()
    if f"### {heading}" not in lines:
        return []
    start = lines.index(f"### {heading}") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("### ")), len(lines))
    return [line for line in lines[start:end] if line]


def _casp(number: int, member_state: str, countries: list[str]) -> RegisterEntry:
    """A synthetic CASP row; rows with the same number belong to the same firm."""
    return fixture_register("casps").entries[0].model_copy(
        update={
            "entity_name": f"Synthetic CASP {number}",
            "lei": f"529900SYNTHETIC{number:05d}",
            "member_state": member_state,
            "service_countries": countries,
        }
    )


def _casp_dashboard(entries: list[RegisterEntry], date: str = "2026-12-21") -> str:
    snapshot = Snapshot(snapshot_date=date, registers=[register("casps", entries)])
    return render_dashboard(snapshot, [])


HOME_STATES = "Home Member States (CASPs)"
SERVICE_COUNTRIES = "Member States named as service countries (CASPs)"
SERVICE_COUNTRIES_NOTE = (
    "ESMA describes `ac_serviceCode_cou` as the Member States where the CASP intends to provide "
    "the crypto-asset service the row refers to, the table counts what the column lists, and it "
    "makes no statement about where a CASP may lawfully operate. The column can include the "
    "CASP's own home Member State, so a count does not show how many CASPs intend to provide "
    "services across borders."
)


def test_casps_by_home_member_state_count_rows_and_entities():
    section = _section(
        _casp_dashboard(
            [
                _casp(1, "DE", ["DE"]),
                # The same firm's second row: one LEI, whatever the spelling of the name.
                _casp(1, "DE", ["FR"]).model_copy(update={"entity_name": "SYNTHETIC CASP 1"}),
                _casp(2, "FR", ["FR"]),
                _casp(3, "DE", ["DE"]),
                _casp(4, "", ["IE"]),
            ]
        ),
        HOME_STATES,
    )
    assert section == [
        "| Member State | Rows | Entities |",
        "| --- | ---: | ---: |",
        "| DE | 3 | 2 |",
        "| ? | 1 | 1 |",
        "| FR | 1 | 1 |",
    ]


def test_home_member_states_stop_at_ten_with_a_fixed_tie_break():
    # Twelve states: one leads, eleven tie. The export's row order must not decide
    # which of them make the cut.
    states = ["SE", "PL", "NL", "MT", "LU", "IT", "IE", "FR", "FI", "ES", "DE"]
    entries = [_casp(number, state, []) for number, state in enumerate(states)]
    entries += [_casp(50, "SK", []), _casp(51, "SK", [])]
    section = _section(_casp_dashboard(entries), HOME_STATES)
    assert [row.split(" | ")[0].removeprefix("| ") for row in section[2:-1]] == [
        "SK", "DE", "ES", "FI", "FR", "IE", "IT", "LU", "MT", "NL",
    ]
    assert section[-1] == "| ...and 2 more | | |"
    assert _section(_casp_dashboard(entries[::-1]), HOME_STATES) == section


def test_service_countries_are_counted_as_exported():
    # Greece appears in the export under two codes; both are counted, neither is merged.
    entries = [
        _casp(1, "DE", ["DE", "EL", "GR"]),
        _casp(2, "DE", ["DE", "GR"]),
        _casp(3, "FR", ["NO"]),
        _casp(4, "FR", []),
    ]
    assert _section(_casp_dashboard(entries), SERVICE_COUNTRIES) == [
        SERVICE_COUNTRIES_NOTE,
        "| Country code | Rows |",
        "| --- | ---: |",
        "| DE | 2 |",
        "| GR | 2 |",
        "| EL | 1 |",
        "| NO | 1 |",
    ]


def test_the_service_country_remainder_claims_no_member_state_count():
    codes = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "GR", "LI"]
    section = _section(_casp_dashboard([_casp(1, "AT", codes)]), SERVICE_COUNTRIES)
    assert section[-1] == "| ...and 2 more codes | |"
    assert len(section) == 3 + 10 + 1


def test_the_casp_tables_escape_register_values():
    dashboard = _casp_dashboard([_casp(1, "D|E", ["<b>"])])
    assert "| D\\|E | 1 | 1 |" in dashboard
    assert "| \\<b\\> | 1 |" in dashboard
    assert "<b>" not in dashboard


def test_a_snapshot_without_service_countries_has_the_home_state_table_only():
    v1 = [
        entry.model_copy(update={"fields": {}, "service_countries": []})
        for entry in fixture_register("casps").entries
    ]
    dashboard = _casp_dashboard(v1, date="2026-10-12")
    assert _section(dashboard, HOME_STATES)[2:] == [
        "| FR | 2 | 1 |", "| DE | 1 | 1 |", "| IE | 1 | 1 |",
    ]
    assert SERVICE_COUNTRIES not in dashboard and "ac_serviceCode_cou" not in dashboard


def test_repeated_header_lines_are_not_counted_in_the_casp_tables():
    echo = _casp(2, "ae_homeMemberState", ["XX"]).model_copy(
        update={
            "authority": "ae_competentAuthority", "entity_name": "ae_lei_name", "lei": "ae_lei",
        }
    )
    dashboard = _casp_dashboard([_casp(1, "DE", ["DE"]), echo])
    assert _section(dashboard, HOME_STATES)[2:] == ["| DE | 1 | 1 |"]
    assert _section(dashboard, SERVICE_COUNTRIES)[3:] == ["| DE | 1 |"]


def test_no_casp_table_without_casp_rows():
    unfetched = register("casps", [_casp(1, "DE", ["DE"])])
    unfetched.fetched = False
    for casps in (unfetched, register("casps", [])):
        dashboard = render_dashboard(Snapshot(snapshot_date="2026-12-21", registers=[casps]), [])
        assert HOME_STATES not in dashboard and SERVICE_COUNTRIES not in dashboard


NCASP_HEADING = "Rows in the register of non-compliant entities, by reporting authority"
NCASP_NOTE = (
    'Art. 110(1) MiCAR calls this register "non-exhaustive"; each row names the authority that '
    "declared the entity. An entity's absence from the register says nothing about whether the "
    "entity is authorised or otherwise allowed to provide crypto-asset services."
)


def _ncasp(*authorities: str) -> RegisterSnapshot:
    row = fixture_register("ncasp").entries[0]
    return register("ncasp", [row.model_copy(update={"authority": a}) for a in authorities])


def test_the_non_compliant_register_is_counted_by_reporting_authority():
    ncasp = _ncasp("Authority B", "Authority C", "Authority A", "Authority C", "A|<b>", "")
    snapshot = Snapshot(snapshot_date="2026-12-21", registers=[ncasp])
    dashboard = render_dashboard(snapshot, [])
    assert _section(dashboard, NCASP_HEADING) == [
        "| Reporting authority | Rows |",
        "| --- | ---: |",
        "| Authority C | 2 |",
        "| ? | 1 |",
        "| Authority A | 1 |",
        "| Authority B | 1 |",
        "| A\\|\\<b\\> | 1 |",
        NCASP_NOTE,
    ]
    # Counts only: no entity of the register is named in the dashboard.
    assert "Unregistered Entity" not in dashboard


def test_header_lines_of_older_snapshots_are_not_an_authority():
    ncasp = _ncasp("Authority A", "ae_competentAuthority")
    ncasp.entries[1] = ncasp.entries[1].model_copy(
        update={"entity_name": "ae_lei_name", "lei": "ae_lei"}
    )
    snapshot = Snapshot(snapshot_date="2026-10-12", registers=[ncasp])
    assert _section(render_dashboard(snapshot, []), NCASP_HEADING)[2:] == [
        "| Authority A | 1 |", NCASP_NOTE,
    ]


def test_no_authority_table_without_rows():
    unfetched = _ncasp("Authority A")
    unfetched.fetched = False
    other = fixture_register("other-wp")
    for registers in ([unfetched], [_ncasp()], [other]):
        dashboard = render_dashboard(Snapshot(snapshot_date="2026-12-21", registers=registers), [])
        assert NCASP_HEADING not in dashboard and "non-exhaustive" not in dashboard
