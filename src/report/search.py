"""The register search of the shareable HTML page: rows, filters and script.

The page stays one self-contained file. The rows of a snapshot's white-paper and CASP
registers are embedded as JSON and filtered by search.js in the reader's browser, so the
search needs no server, no network and no external script.

The register of non-compliant entities is left out: its rows have no token type and no
services to filter by, and a searchable list of named firms is the owner's decision. The
page says so, because a search without a match must not read as "not on that register".
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from pathlib import Path

from observatory.config import REPO_URL, SERVICE_NAMES
from observatory.models import RegisterEntry, Snapshot
from observatory.render import link_target

SCRIPT = Path(__file__).with_name("search.js")

# The registers the search covers, with the token type each one stands for.
TOKEN_TYPES = {
    "other-wp": "Other crypto-assets (Title II)",
    "emt-wp": "E-money tokens (Title IV)",
    "art-wp": "Asset-referenced tokens (Title III)",
}
PROVIDERS = {"casps": "Service providers (CASPs)"}
SEARCH_REGISTERS = {**TOKEN_TYPES, **PROVIDERS}

COLUMNS = (
    "register",
    "name",
    "commercial_name",
    "lei",
    "member_state",
    "services",  # the letters a-j as one string; "" for white papers
    "format",  # the link's format class; "" for CASPs
    "authorised",
    "withdrawn",
    "link",  # the white paper link, or the CASP's website
    "is_link",  # 1 when `link` is one URL or bare host (observatory.render.link_target)
)

_SECTION = '<section id="register-search" data-snapshot="{date}">'
_RECORDED_DATE = re.compile(
    re.escape(_SECTION).replace(re.escape("{date}"), r"(\d{4}-\d{2}-\d{2})")
)

STYLE = """
 #search-form { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
        gap: .75rem; align-items: end; }
 #search-form label { font-size: .85rem; color: #334155; }
 #search-form input, #search-form select { display: block; width: 100%; box-sizing: border-box;
        font: inherit; padding: .35rem; margin-top: .2rem; }
 #register-search button { font: inherit; padding: .35rem .9rem; }
 #register-search small { display: block; color: #64748b; }
 .rows { overflow-x: auto; }
 .rows table { border-collapse: collapse; width: 100%; min-width: 700px; font-size: .85rem; }
 .rows th, .rows td { text-align: left; vertical-align: top; padding: .4rem .5rem;
        border-bottom: 1px solid #e2e8f0; overflow-wrap: anywhere; }
"""


def _row(entry: RegisterEntry) -> list[str | int]:
    is_casp = entry.register_slug in PROVIDERS
    link = " ".join((entry.website if is_casp else entry.wp_url).split())
    return [
        entry.register_slug,
        entry.entity_name,
        entry.commercial_name,
        entry.lei,
        entry.member_state or "?",
        "".join(entry.services),
        "" if is_casp else entry.format_class,
        entry.authorisation_date,
        entry.withdrawal_date,
        link,
        1 if link_target(link) else 0,
    ]


def search_rows(snapshot: Snapshot) -> list[list[str | int]]:
    """The rows the search covers, one list in the order of COLUMNS per register row."""
    return [
        _row(entry)
        for slug in SEARCH_REGISTERS
        if (register := snapshot.register(slug)) is not None and register.fetched
        for entry in register.rows()
    ]


def _script_json(value: object) -> str:
    """JSON that can stand inside a <script> element: no character of a register
    value can end the element or start a comment."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for char in "<>&\u2028\u2029":
        text = text.replace(char, f"\\u{ord(char):04x}")
    return text


def _data(rows: list[list[str | int]], formats: dict[str, str]) -> str:
    """The embedded data, one row per line so that a rebuild gives a readable diff."""
    head = _script_json({"columns": COLUMNS, "registers": SEARCH_REGISTERS, "formats": formats})
    lines = ",\n".join(_script_json(row) for row in rows)
    return f'{head[:-1]},"rows":[\n{lines}\n]}}'


def _option(value: str, label: str) -> str:
    return f'<option value="{html.escape(value)}">{html.escape(label)}</option>'


def _select(name: str, label: str, options: str, disabled: bool = False) -> str:
    return (
        f'<label>{label}<select id="search-{name}"{" disabled" if disabled else ""}>'
        f'<option value="">All</option>{options}</select></label>'
    )


def render_search(snapshot: Snapshot, figures_date: str, formats: dict[str, str]) -> str:
    """The search section. `figures_date` is the snapshot of the figures above it,
    `formats` the label of every link format class."""
    rows = search_rows(snapshot)
    registers = Counter(str(row[0]) for row in rows)
    states = Counter(str(row[4]) for row in rows)
    services = Counter(letter for row in rows for letter in str(row[5]))

    def register_options(slugs: dict[str, str]) -> str:
        return "".join(
            _option(slug, f"{label}: {registers[slug]} rows") for slug, label in slugs.items()
        )

    selects = "\n".join(
        [
            _select(
                "register",
                "Token type or register",
                f'<optgroup label="Token type">{register_options(TOKEN_TYPES)}</optgroup>'
                f'<optgroup label="No token type">{register_options(PROVIDERS)}</optgroup>',
            ),
            _select(
                "state",
                "Home Member State",
                "".join(
                    _option(state, f"{state}: {count} rows")
                    for state, count in sorted(states.items())
                ),
            ),
            _select(
                "service",
                "Crypto-asset service (CASPs only)",
                "".join(
                    _option(letter, f"{letter}: {name}")
                    for letter, name in SERVICE_NAMES.items()
                    if services[letter]
                ),
                disabled=not services,
            ),
        ]
    )
    dates = ""
    if figures_date != snapshot.snapshot_date:
        dates = f"\nThe figures above are from the edition's snapshot, {html.escape(figures_date)}."
    service_note = (
        "Services are recorded for CASPs only, so choosing one leaves the white papers out."
        if services
        else "This snapshot records no services; snapshots from 2026-10-19 on do."
    )
    exports = f"{REPO_URL}/tree/main/data/exports"
    head = "".join(
        f"<th>{title}</th>"
        for title in (
            "Entity",
            "Token type or register",
            "Home Member State",
            "Services, or format of the link",
            "Dates",
            "White paper link or website",
        )
    )
    return f"""{_SECTION.format(date=snapshot.snapshot_date)}
<h2>Search the register</h2>
<p>The {len(rows)} white-paper and CASP rows of the snapshot of {snapshot.snapshot_date}, the
latest one when this page was built.{dates} One entity can have several rows. The register of
non-compliant entities is not part of this search; its rows are in
<a href="{REPO_URL}/blob/main/data/exports/ncasp.csv">ncasp.csv</a>.
Newer data: <a href="{exports}">CSV exports</a>.</p>
<noscript><p>The search needs JavaScript. The same rows are in the
<a href="{exports}">CSV exports</a>.</p></noscript>
<div id="search-tools" hidden>
<form id="search-form">
<label>Name, LEI or link<input id="search-text" type="search" autocomplete="off"></label>
{selects}
<button type="reset">Clear filters</button>
</form>
<p><small>{service_note}</small></p>
<p id="search-count" role="status"></p>
<div class="rows"><table>
<thead><tr>{head}</tr></thead>
<tbody id="search-rows"></tbody>
</table></div>
<p><button type="button" id="search-more" hidden></button></p>
</div>
<script type="application/json" id="search-data">{_data(rows, formats)}</script>
<script>
{SCRIPT.read_text(encoding="utf-8")}</script>
</section>
"""


def recorded_search_date(page: str) -> str | None:
    """The date of the snapshot a page's search was built from; None without a search."""
    match = _RECORDED_DATE.search(page)
    return match.group(1) if match else None
