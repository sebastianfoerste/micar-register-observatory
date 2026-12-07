# MiCAR Register Observatory

A living dashboard of the **ESMA interim MiCAR register**. Every Monday a scheduled job pulls the public register exports (crypto-asset white papers under Titles II–IV, authorised CASPs, non-compliant entities), diffs them against the last snapshot, and rewrites the dashboard below: new filings, changed entries, entries no longer listed (in records after the 2026-10-12 snapshot, counted as removed only after two consecutive absences), and which file formats the white-paper links point to, judged by the URL alone.

The register is public by law. Art. 109(1) of Regulation (EU) 2023/1114 (MiCAR) requires ESMA to establish a register of crypto-asset white papers, of issuers of asset-referenced tokens and e-money tokens, and of crypto-asset service providers; the register must be publicly available on ESMA's website and updated on a regular basis. Art. 110 MiCAR adds a register of entities that provide crypto-asset services in violation of Art. 59 or 61 (the non-compliant entities), publicly available on ESMA's website in a machine-readable format. Within Art. 109, machine-readability enters through the regulatory technical standards under Art. 109(8): Commission Delegated Regulation (EU) 2025/421, which applies from 23 December 2025, specifies the data for classifying white papers in the register and the arrangements that make this data machine-readable. The duty to make each white paper itself available in a machine-readable format sits in the white-paper provisions, Art. 6(10), 19(9) and 51(9) MiCAR, with the forms, formats and templates set by Commission Implementing Regulation (EU) 2024/2984, which also applies from 23 December 2025. From 10 January 2030, Art. 110a(4) MiCAR, inserted by Regulation (EU) 2023/2869, makes the information in both registers accessible on the European single access point (ESAP), in a machine-readable format and with ESMA as the collection body. The [regulatory claim ledger](docs/regulatory-claim-ledger.md) records each pinpoint, checked against the [source snapshots](sources/README.md).

This repository makes the register's weekly movement visible: what appeared, what changed, what disappeared.

## Dashboard

<!-- dashboard:start -->
**Register snapshot: 2026-12-07** (refreshed weekly from the public ESMA interim MiCAR register)

### Register totals

| Register | Rows | Entities | Source status |
| --- | ---: | ---: | --- |
| [White papers — other crypto-assets (Title II)](https://www.esma.europa.eu/sites/default/files/2024-12/OTHER.csv) | 1102 | 687 | ok (file modified 2026-12-03) |
| [Issuers of e-money tokens (Title IV)](https://www.esma.europa.eu/sites/default/files/2024-12/EMTWP.csv) | 51 | 26 | ok (file modified 2026-12-03) |
| [Issuers of asset-referenced tokens (Title III)](https://www.esma.europa.eu/sites/default/files/2024-12/ARTZZ.csv) | 0 | 0 | ok (file modified 2025-02-14) |
| [Authorised crypto-asset service providers (CASPs)](https://www.esma.europa.eu/sites/default/files/2024-12/CASPS.csv) | 423 | 420 | ok (file modified 2026-12-03) |
| [Non-compliant entities flagged by NCAs](https://www.esma.europa.eu/sites/default/files/2024-12/NCASP.csv) | 218 | 215 | ok (file modified 2026-12-03) |

Rows are lines of the register export; entities are distinct LEIs, or names where a row has none. One entity can have several rows: several white papers, or a second CASP authorisation.

CASP register: 420 firms in 423 rows, 2 of them with a withdrawal date (`ac_authorisationEndDate`).

### White paper format coverage

Classified by link shape only; a format is a deep-lint candidate, not a verified fact, until the document is fetched.

| Linked format | Count | Deep-lint candidate |
| --- | ---: | --- |
| No recognised file extension (bare domain, landing page or other page) | 693 | no |
| PDF | 268 | no |
| XHTML / HTML | 188 | yes |
| No link in register | 4 | no |

### Home Member States (white papers)

| Member State | White papers |
| --- | ---: |
| IE | 423 |
| DE | 180 |
| MT | 179 |
| NL | 100 |
| LI | 74 |
| LU | 60 |
| FR | 40 |
| LV | 16 |
| AT | 10 |
| FI | 10 |
| ...and 15 more | |

### Changes in this snapshot (2026-12-07)

| Change | Register | Entity | MS | Link |
| --- | --- | --- | --- | --- |
| added | other-wp | Teroxx Rewards Ltd | CY | [https://www.teroxx.com/xrt/token](https://www.teroxx.com/xrt/token) |
| restored | other-wp | Planck Network ($PLANCK) | CY | [https://plancknetwork.com/whitepaper.pdf](https://plancknetwork.com/whitepaper.pdf) |
| added | other-wp | Extended Token (XTEN) | CY | [https://docs.extended.exchange/extended-resources/xten/is...](https://docs.extended.exchange/extended-resources/xten/issuer-and-white-paper) |
| added | other-wp | Gotchi Labs Ltd | IE | [https://whitepaper.sleepagotchi.com/](https://whitepaper.sleepagotchi.com/) |
| added | other-wp | The Sweat Foundation Ltd | IE | [https://whitepaper.swe.at/mica-compliant-white-paper](https://whitepaper.swe.at/mica-compliant-white-paper) |
| added | other-wp | Concrete Network, Ltd. | IE | [https://concretefoundation.xyz/](https://concretefoundation.xyz/) |
| added | other-wp | TIME'S FRIENDS LTD | IE | [https://docs.xagt.ai/litepaper/X-Agent-Micar-Whitepaper](https://docs.xagt.ai/litepaper/X-Agent-Micar-Whitepaper) |
| added | other-wp | RWAI TECH INC. | IE | [rwai.micarwhitepapers.eu](https://rwai.micarwhitepapers.eu) |
| added | other-wp | Somnia TokenCo. Ltd. | IE | [https://docs.somnia.network/concepts/miscellaneous/legal/...](https://docs.somnia.network/concepts/miscellaneous/legal/micar-whitepaper) |
| added | other-wp | XnY Foundation | IE | [https://xny.ai/mica](https://xny.ai/mica) |
| added | other-wp | Lofi The Yeti Corp. | IE | [https://lofitheyeti.com](https://lofitheyeti.com) |
| added | other-wp | Not Multiverse Ltd | LV | [https://almanak.co/almanak-mica-wp-v3.pdf](https://almanak.co/almanak-mica-wp-v3.pdf) |
| added | other-wp | Cancore Foundation | NL | [https://cancore.micarwhitepapers.eu](https://cancore.micarwhitepapers.eu) |
| added | other-wp | Variational Token Holding Limited | NL | [https://Variational.micarwhitepapers.eu](https://Variational.micarwhitepapers.eu) |
| missing | other-wp | Teroxx Rewards Ltd | CY | [https://abloxx.com/en](https://abloxx.com/en) |
| missing | other-wp | Extended Ecosystem Limited | CY | [https://token.extended.exchange/whitepaper](https://token.extended.exchange/whitepaper) |
| changed | casps | Coinfinity GmbH | AT |  |
| changed | casps | FF Digital EOOD | BG |  |
| added | casps | Bifinance EOOD | BG |  |
| added | casps | Raiffeisenbank Schwabmünchen-Stauden eG | DE |  |
| added | casps | Volksbank Möckmühl eG | DE |  |
| added | casps | Volksbank Raiffeisenbank Nordoberpfalz eG | DE |  |
| changed | casps | Penning Financial Services ApS | DK |  |
| changed | casps | Lunar Block A/S | DK |  |
| changed | casps | GC Exchange A/S | DK |  |
| ...and 25 more (see `data/changelog.jsonl`) | | | | |

`missing`: not in this export for the first time. `removed`: not in two consecutive exports. `restored`: listed again after an absence.
<!-- dashboard:end -->

## Quarterly report: The State of the MiCAR Register

A quarterly data report built from these snapshots. It answers one question with numbers instead of anecdote: how many white-paper links on the register end in an XHTML/HTML, JSON or DOCX file extension, rather than pointing to a PDF or to a URL with no recognised file extension? MiCAR requires white papers to be made available in a machine-readable format (Art. 6(10), 19(9) and 51(9)); the report measures a URL-based proxy for that, not compliance.

Latest edition: **[editions/2026-Q3.md](editions/2026-Q3.md)**

| Edition | Snapshot | Headline |
| --- | --- | --- |
| [2026-Q3](editions/2026-Q3.md) | 2026-09-21 | 13.8% of white papers link to a URL ending in .xhtml/.html/.htm, .json or .docx (URL proxy; iXBRL not verified); 61.1% link a URL with no recognised file extension |

Each edition is built from one dated snapshot committed in `data/snapshots/`, so its numbers are reproducible from a commit. The narrative in each edition is human-authored; the tables between the `data:start` / `data:end` markers are generated by `make report`, which also writes `docs/index.html`. `make report` builds the newest file in `editions/` and is meant for a new quarter's edition: while that file's data section is empty, it is filled from `data/latest.json`. Once an edition's data section records a snapshot date, `make report` rebuilds it from that dated snapshot, so its numbers do not move; `uv run python -m report build --use-latest` refills it from `data/latest.json` instead. To rebuild an existing edition, including 2026-Q3, from its own snapshot: `uv run python -m report build --edition 2026-Q3 --fixture data/snapshots/2026-09-21.json`. `docs/index.html` is the newest edition's page, so a build rewrites it only when the edition it builds is the newest. The tests check every edition whose data section is filled against the snapshot named in its row of the table above (`tests/test_editions.py`), and the weekly refresh runs those tests before it fetches, so add a new edition's row, with the snapshot date of `data/latest.json`, before its data section is filled. The report states facts about a public register and makes no assessment of any named issuer. It moved here on 25 September 2026 from the separate `state-of-the-micar-register` repository.

## Run it

```bash
git clone https://github.com/sebastianfoerste/micar-register-observatory
cd micar-register-observatory
make install && make test
make refresh
```

`make refresh` fetches the five register CSVs from esma.europa.eu, writes a dated snapshot under `data/snapshots/`, appends changes to `data/changelog.jsonl`, and regenerates this README and `docs/feed.json`. `make report` fills a new quarter's edition (the newest file in `editions/`) from `data/latest.json`, and rebuilds an edition that already records a snapshot from that snapshot. `make freshness` fails closed when `data/latest.json` is missing a register partition, records a failed fetch, or is older than 14 days; the snapshot contract is `contracts/micar-register.snapshot.v1.schema.json`. The test suite runs offline against committed fixtures.

## What this tracks

- **New, changed, missing, removed and restored register entries** per weekly snapshot. A row is `missing` the first time an export does not list it, `removed` once it is absent from two consecutive exports, and `restored` if it is listed again. Records up to the 2026-10-12 snapshot (record version 1) used `removed` for a first absence and `added` for a relisting; see [docs/methodology.md](docs/methodology.md#change-detection). A removal can be a withdrawal, an upstream correction or a changed white-paper URL; the export does not say which.
- **Format coverage**: how many linked white papers are XHTML/HTML, JSON, or DOCX (candidates for deterministic linting with [micar-whitepaper-linter](https://github.com/sebastianfoerste/micar-whitepaper-linter)) versus PDF or a URL with no recognised file extension (a bare domain, a landing page, or a document served without one). Classification is by link shape only and is marked as candidate, not verified, until a document is fetched.
- **Machine-readable feed**: `docs/feed.json` carries the current totals and recent changes for anyone building on top.

Deep-lint findings on individual white papers are deliberately **not** auto-published here. Rule findings against named issuers go through human legal review first; the review-gated study lives in the [linter repository](https://github.com/sebastianfoerste/micar-whitepaper-linter). A flag from a deterministic rule is a candidate gap in extracted text, not a confirmed deficiency by the named issuer.

## Method and limits

See [docs/methodology.md](docs/methodology.md) for sources, normalization, change detection, and known limitations. Two that matter most: the observatory reflects the register exports as published (upstream corrections appear as "changed" entries), and format classification is a URL-shape heuristic until documents are fetched.

## Data notice

Source: European Securities and Markets Authority (ESMA), interim MiCA register. The dashboard, `data/`, `docs/feed.json`, the digests and the editions republish that register in transformed form, so ESMA's [legal notice](https://www.esma.europa.eu/legal-notice) requires this disclaimer: This document has been drafted using material downloaded from ESMA’s website. ESMA does not endorse this publication and in no way is liable for copyright or other intellectual property rights infringements nor for any damages caused to third parties through this publication.

The MIT licence covers the code and its documentation files. The observatory's own prose in `editions/` and `docs/` is also licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No licence is granted for the register data. [DATA_NOTICE.md](DATA_NOTICE.md) quotes ESMA's legal notice with its URL and retrieval date and sets out what each licence covers.

## Legal

The underlying data is ESMA's public register. This repository records factual observations about that register; it contains no legal assessment of any issuer or service provider and is not legal advice. Code is MIT-licensed; that licence does not extend to the register data or to the prose (see [Data notice](#data-notice)).
