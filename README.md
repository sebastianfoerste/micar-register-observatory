# MiCAR Register Observatory

A living dashboard of the **ESMA interim MiCAR register**, refreshed every Monday from the public exports. [Full description](docs/readme-details.md).

## Dashboard

<!-- dashboard:start -->
**Register snapshot: 2026-12-28** (weekly, from the public ESMA interim MiCAR register). Rows/entities: Title II white papers 1120/693, e-money token issuers 51/26, asset-referenced token issuers 0/0, CASPs 441/437, non-compliant entities 221/218.

Changes: 33 added, 16 changed, 6 missing.

Full tables: [DASHBOARD.md](DASHBOARD.md); every change in prose: [digests/](digests/).
<!-- dashboard:end -->

## Quarterly report

| Edition | Snapshot | Headline |
| --- | --- | --- |
| [2026-Q3](editions/2026-Q3.md) | 2026-09-21 | 13.8% of white papers link to a URL ending in .xhtml/.html/.htm, .json or .docx (URL proxy; iXBRL not verified); 61.1% link a URL with no recognised file extension |

[How editions are built](docs/readme-details.md#quarterly-report-the-state-of-the-micar-register)

## Use it

Run `make install && make test`, then `make refresh` ([details](docs/readme-details.md#run-it)). Files and downloads: [using the data](docs/using-the-data.md), [data dictionary](docs/data-dictionary.md), [methodology](docs/methodology.md), [citation](CITATION.cff).

## Legal basis

Art. 109(1), Art. 109(8) and Art. 110 MiCAR; Delegated Regulation (EU) 2025/421; Art. 6(10), 19(9) and 51(9) MiCAR; Implementing Regulation (EU) 2024/2984; from 10 January 2030, Art. 110a(4) MiCAR, inserted by Regulation (EU) 2023/2869. [What each provides](docs/readme-details.md#legal-background).

## Data notice

Source: European Securities and Markets Authority (ESMA), interim MiCA register. The dashboard, `data/`, `docs/feed.json`, the digests and the editions republish that register in transformed form, so ESMA's [legal notice](https://www.esma.europa.eu/legal-notice) requires this disclaimer: This document has been drafted using material downloaded from ESMA’s website. ESMA does not endorse this publication and in no way is liable for copyright or other intellectual property rights infringements nor for any damages caused to third parties through this publication.

The MIT licence covers the code and its documentation files. The observatory's own prose in `editions/` and `docs/` is also licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No licence is granted for the register data. [DATA_NOTICE.md](DATA_NOTICE.md) quotes ESMA's legal notice with its URL and retrieval date and sets out what each licence covers.

## Legal

This repository records factual observations; it contains no legal assessment of any issuer or service provider and is not legal advice.
