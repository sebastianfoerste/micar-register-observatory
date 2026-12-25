"""The README stays short, and what it only summarises is in docs/readme-details.md."""

import re
from pathlib import Path

import pytest

from observatory.render import DASHBOARD_END, DASHBOARD_START

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
DETAILS = ROOT / "docs" / "readme-details.md"
MAX_WORDS = 350
# The generated block's longest ordinary form: 47 words with one kind of change on
# 2026-12-21, two more for each of the other four kinds. A quarantine note is longer,
# but it leaves with the next export and must not stop the weekly refresh, which runs
# these tests first; so the block itself is not counted here.
BLOCK_WORDS = 55


def _anchors(path: Path) -> set[str]:
    """GitHub's anchors for the headings of a Markdown file."""
    headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}


def test_the_readme_has_at_most_350_words() -> None:
    text = README.read_text(encoding="utf-8")
    start, end = text.index(DASHBOARD_START), text.index(DASHBOARD_END) + len(DASHBOARD_END)
    words = len((text[:start] + text[end:]).split())
    assert words <= MAX_WORDS - BLOCK_WORDS, (
        f"{words} words outside the generated block; move text to docs/readme-details.md, "
        "for example the headline of an older edition"
    )


@pytest.mark.parametrize("document", [README, DETAILS], ids=lambda path: path.name)
def test_relative_links_lead_somewhere(document: Path) -> None:
    links = re.findall(r"\]\(([^)\s]+)\)", document.read_text(encoding="utf-8"))
    relative = [link for link in links if not re.match(r"https?://", link)]
    assert relative
    for link in relative:
        path, _, anchor = link.partition("#")
        target = (document.parent / path).resolve() if path else document
        assert target.exists(), link
        if anchor:
            assert anchor in _anchors(target), link


def test_the_details_page_keeps_the_sections_the_readme_summarises() -> None:
    details = DETAILS.read_text(encoding="utf-8")
    for sentence in (
        "Every Monday a scheduled job pulls the public register exports",
        "The register is public by law.",
        "The report states facts about a public register and makes no assessment of any "
        "named issuer.",
        "`make freshness` fails closed when `data/latest.json` is missing a register partition",
        "A row is `missing` the first time an export does not list it",
        "Deep-lint findings on individual white papers are deliberately **not** auto-published",
        "it contains no legal assessment of any issuer or service provider and is not legal advice",
    ):
        assert sentence in details
