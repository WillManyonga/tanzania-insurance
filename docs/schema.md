# The standard schema

Every country repository uses the same code and writes the same files, so they can be stacked into
one pan-African dataset. The Kenya repository (`kenya-life-insurance`) predates this layout; an
adapter that maps its `life_panel.csv.gz` onto this schema is the first step of the pan-African repository.

## `data/processed/life_standard.csv.gz`

One row per company (or printed market total), period, business line and measure.

| Column | Meaning |
|---|---|
| `country` | ISO 3166 alpha-3 code |
| `currency` | ISO 4217 code of `value_local` |
| `company_id`, `stream_id` | Stable id; `stream_id` groups a company with everything it absorbed. `_market` = total as printed by the regulator |
| `period_type` | `annual` (annual report) or `ytd` (quarterly, year to date) |
| `year`, `quarter`, `period_end` | Reporting period; annual figures carry quarter 4 |
| `line` | One of the standard lines below |
| `measure` | One of the standard measures below |
| `value_local` | In currency units (the regulator's thousands or millions already multiplied out) |
| `value_usd`, `lcu_per_usd` | At the World Bank annual average rate for the year; blank until the rate is published |
| `table_key`, `source_file`, `where`, `source_ref` | Exactly where the figure was printed: file, sheet or page/table, row or column |

## Lines

| line | Meaning | Risk line |
|---|---|---|
| `individual_life` | Individual (ordinary) life assurance | yes |
| `group_life` | Group life | yes |
| `credit_life` | Group credit / credit life | yes |
| `annuities` | Annuities | |
| `pensions` | Personal pensions and deposit administration | |
| `investments` | Linked and non-linked investment business | |
| `health` | Health written by life insurers | |
| `other_life` | Other life business | |
| `total` | Total life business | |
| `all_classes` | Life and non-life together (composite markets such as Angola) | |

## Measures

`gross_premium`, `ceded_premium`, `net_premium`, `claims`, `benefits`, `commission`,
`management_expenses`, `policies`, `market_share_pct` (as printed), `loss_ratio_pct` (as printed).

## Ratios (in `life_annual_by_company.csv` and `life_market_by_line.csv`)

| Column | Definition |
|---|---|
| `risk_loss_ratio` | claims ÷ net written premium, on `individual_life`, `group_life`, `credit_life` and `total_risk` (their sum). This is the Kenya repository's loss ratio. Where no net premium is printed, gross premium is used and `loss_ratio_basis` = `gross` |
| `claims_ratio` | The same calculation on `total` (all life business). Where the regulator prints "claims and benefits", this includes maturities and surrenders |
| `market_share`, `rank` | Share of the sum of insurers' gross premium on `total` (or `all_classes`) |
| `printed_share_pct` | The regulator's own market share, where it prints one |
