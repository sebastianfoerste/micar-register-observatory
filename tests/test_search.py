"""The register search of docs/index.html: embedded rows, filters and script.

The filter functions of search.js run in Node where it is installed (GitHub's runners
have it); everything else about the page is checked as text. All rows are synthetic.
"""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

from observatory.models import RegisterEntry, RegisterSnapshot, Snapshot
from report.analyze import analyze
from report.render import render_html
from report.search import COLUMNS, SCRIPT, SEARCH_REGISTERS, recorded_search_date, search_rows

DATE = "2026-11-02"
NODE = shutil.which("node")
HOSTILE = '</script><script>alert(1)</script><!-- \u2028 & "quoted"'


def _entry(slug: str, name: str, state: str, **values: object) -> RegisterEntry:
    base = {
        "entry_id": "0" * 16,
        "authority": "NCA",
        "lei": "",
        "wp_url": "",
        "last_update": "",
        "format_class": "n/a" if slug in ("casps", "ncasp") else "pdf",
        "row_hash": "0" * 16,
    }
    return RegisterEntry.model_validate(
        {**base, "register_slug": slug, "entity_name": name, "member_state": state, **values}
    )


def _register(slug: str, *entries: RegisterEntry) -> RegisterSnapshot:
    return RegisterSnapshot(
        slug=slug,
        title=slug,
        kind="entity" if slug in ("casps", "ncasp") else "whitepaper",
        source_url="https://esma.example/x.csv",
        fetched=True,
        entries=list(entries),
    )


def _snapshot() -> Snapshot:
    return Snapshot(
        snapshot_date=DATE,
        registers=[
            _register(
                "other-wp",
                _entry("other-wp", "Issuer A", "IE", wp_url="https://a.example/wp.pdf", lei="LEIA"),
                _entry("other-wp", HOSTILE, "DE", wp_url="javascript:alert(1)"),
                _entry(
                    "other-wp",
                    "ae_lei_name",
                    "ae_homeMemberState",
                    authority="ae_competentAuthority",
                    lei="ae_lei",
                ),
            ),
            _register("emt-wp", _entry("emt-wp", "Issuer B", "IE", wp_url="EMT_NO_WP")),
            _register("art-wp"),
            _register(
                "casps",
                _entry(
                    "casps",
                    "Société Provider C",
                    "IE",
                    commercial_name="Brand C",
                    services=["a", "c"],
                    website="www.c.example",
                    authorisation_date="2026-01-15",
                    withdrawal_date="2026-04-30",
                ),
                _entry("casps", "Provider D", "DE", services=["b"]),
            ),
            _register("ncasp", _entry("ncasp", "Entity E", "BE")),
        ],
    )


def _page(snapshot: Snapshot | None = None) -> str:
    dump = (snapshot or _snapshot()).model_dump(mode="json")
    return render_html(analyze(dump), "Edition", dump)


class _Scripts(HTMLParser):
    """The page as a browser splits it: each script's attributes and text."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.scripts: list[tuple[dict[str, str | None], str]] = []
        self._open = False
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self.scripts.append((dict(attrs), ""))
            self._open = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._open = False

    def handle_data(self, data: str) -> None:
        if self._open:
            attrs, text = self.scripts[-1]
            self.scripts[-1] = (attrs, text + data)


def _data(page: str) -> dict:
    return json.loads(_Scripts(page).scripts[0][1])


def test_the_rows_are_the_white_papers_and_casps_without_header_lines() -> None:
    rows = [dict(zip(COLUMNS, row, strict=True)) for row in search_rows(_snapshot())]
    assert [(row["register"], row["name"]) for row in rows] == [
        ("other-wp", "Issuer A"),
        ("other-wp", HOSTILE),
        ("emt-wp", "Issuer B"),
        ("casps", "Société Provider C"),
        ("casps", "Provider D"),
    ]
    casp = rows[3]
    assert casp["services"] == "ac" and casp["format"] == ""
    assert (casp["authorised"], casp["withdrawn"]) == ("2026-01-15", "2026-04-30")
    # Only one URL or bare host becomes a link, as in the dashboard.
    assert [row["is_link"] for row in rows] == [1, 0, 0, 1, 0]


def test_the_page_embeds_the_rows_and_hostile_values_stay_data() -> None:
    page = _page()
    scripts = _Scripts(page).scripts
    assert [attrs for attrs, _ in scripts] == [
        {"type": "application/json", "id": "search-data"},
        {},
    ]
    assert _data(page)["rows"] == search_rows(_snapshot())
    assert "alert(1)</script>" not in page
    assert "innerHTML" not in page and "insertAdjacentHTML" not in page


def test_the_page_loads_nothing_and_keeps_the_notice() -> None:
    page = _page()
    assert "src=" not in page and "http-equiv" not in page
    assert "<link" not in page and "@import" not in page and "url(" not in page
    script = SCRIPT.read_text(encoding="utf-8")
    for call in ("fetch(", "XMLHttpRequest", "import ", "import(", "eval("):
        assert call not in script
    # Apart from the search and its styles, the page is the one without a search.
    plain = render_html(analyze(_snapshot().model_dump(mode="json")), "Edition")
    assert page[page.index("<footer>") :] == plain[plain.index("<footer>") :]
    assert "<script" not in plain and recorded_search_date(plain) is None


def test_the_filters_offer_what_the_rows_hold() -> None:
    page = _page()
    assert recorded_search_date(page) == DATE
    for label in (
        '<option value="other-wp">Other crypto-assets (Title II): 2 rows</option>',
        '<option value="emt-wp">E-money tokens (Title IV): 1 rows</option>',
        '<option value="art-wp">Asset-referenced tokens (Title III): 0 rows</option>',
        '<option value="casps">Service providers (CASPs): 2 rows</option>',
        '<option value="IE">IE: 3 rows</option>',
        '<option value="b">b: operation of a trading platform for crypto-assets</option>',
    ):
        assert label in page
    assert '<option value="d">' not in page  # no row lists service d
    assert '<select id="search-service">' in page


def test_the_page_says_that_non_compliant_entities_are_not_searched() -> None:
    page = " ".join(_page().split())
    assert "ncasp" not in SEARCH_REGISTERS and "Entity E" not in page
    assert "The register of non-compliant entities is not part of this search" in page


def test_a_snapshot_without_services_disables_the_service_filter() -> None:
    snapshot = _snapshot()
    casps = snapshot.register("casps")
    assert casps is not None
    casps.entries = [entry.model_copy(update={"services": []}) for entry in casps.entries]
    page = _page(snapshot)
    assert '<select id="search-service" disabled>' in page
    assert "This snapshot records no services" in page


def test_every_element_the_script_reads_is_on_the_page() -> None:
    ids = set(re.findall(r'byId\("([^"]+)"\)', SCRIPT.read_text(encoding="utf-8")))
    page = _page()
    assert len(ids) >= 9
    for name in ids:
        assert page.count(f'id="{name}"') == 1, name


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["Issuer A", HOSTILE, "Issuer B", "Société Provider C", "Provider D"]),
        ({"state": "IE"}, ["Issuer A", "Issuer B", "Société Provider C"]),
        ({"register": "emt-wp"}, ["Issuer B"]),
        ({"register": "art-wp"}, []),
        ({"service": "a"}, ["Société Provider C"]),
        ({"service": "b", "state": "IE"}, []),
        ({"service": "a", "register": "other-wp"}, []),
        ({"text": "societe"}, ["Société Provider C"]),
        ({"text": "BRAND c.example"}, ["Société Provider C"]),
        ({"text": "leia"}, ["Issuer A"]),
        ({"text": "provider", "state": "DE"}, ["Provider D"]),
        ({"text": "  "}, ["Issuer A", HOSTILE, "Issuer B", "Société Provider C", "Provider D"]),
        ({"text": "nobody"}, []),
    ],
)
def test_the_script_filters_the_embedded_rows(filters: dict, expected: list[str]) -> None:
    # The page's own script and data, run without a document: only the filter runs.
    (_, data), (_, script) = _Scripts(_page()).scripts
    program = (
        'const input = JSON.parse(require("fs").readFileSync(0, "utf8"));'
        'const context = require("vm").createContext({ input });'
        'const run = (code) => require("vm").runInContext(code, context);'
        "run(input.script);"
        'run("const rows = readRows(JSON.parse(input.data));");'
        'const code = "JSON.stringify(filterRows(rows, input.filters).map((row) => row.name))";'
        "process.stdout.write(run(code));"
    )
    assert NODE is not None
    result = subprocess.run(
        [NODE, "-e", program],
        input=json.dumps({"script": script, "data": data, "filters": filters}),
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    )
    assert json.loads(result.stdout) == expected
