# tanzania-insurance

Tanzania's insurance market by insurer: **life and general (non-life) business**, rebuilt from TIRA's Annual Insurance Market Performance Reports. It covers 2014–2018 and 2023–2025, in TZS and US$.

This is the Tanzania instance of the pan-African insurance dataset. It uses the shared `lifedata` pipeline from the per-country life repositories, extended to non-life. Its outputs have the same schema as the Botswana and Angola repositories.

## What is in it

| | 2014 | 2015–2018 | 2019–2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| General gross premium by insurer and class | market total | ✓ | – | ✓ | ✓ | ✓ |
| General net premium by insurer and class | market total | ✓ | – | – | – | – |
| General income statement by insurer | market total | ✓ (IFRS 4) | – | ✓ (IFRS 17) | ✓ | ✓ |
| Life gross premium by insurer (individual, group, other) | market total | ✓ | – | ✓ | ✓ | ✓ |
| Life income statement by insurer | market total | ✓ (IFRS 4) | – | ✓ (IFRS 17) | – | ✓ |

The gaps:
- **2019–2021:** TIRA's single report for these years prints its tables as images, so they can't be read as text.
- **2022:** the report's link on TIRA's site is broken.
- **2014:** comes from the prior-year columns of the 2015 report.
- **2024 life income statement:** left out because its layout could not be read reliably.

## How the tables are read

TIRA's tables are text in the PDF, but often on rotated pages, with insurers in rows in some years and across columns in others. `src/lifedata/pdf_layout.py` reads them from `pdftotext -layout` output:
1. It finds the numeric columns on each page (by right or left edge).
2. It attaches the header words above each column to that column.
3. It reads every row against those columns.

`reference/pdf_tables.csv` lists every table read: the year, the pages, which side holds the insurers, the segment and the measure. It also lists the few fixes each page needs, such as an explicit column list or where a second table on the same page begins.

Printed names are resolved by segment in `reference/insurer_names.csv`, because NIC, Alliance and Jubilee are different companies in life and general tables. Two naming decisions:
- Jubilee (to 2018), Jubilee Allianz (2023–24) and Sanlam Allianz (2025, general) are one line.
- NHIF, the public health fund printed in the 2025 general appendix, is left out.

## Checks

- **Printed totals:** for every table, the insurers are summed against TIRA's printed total (`validation/layout_totals_check.csv`). 193 of 195 agree within 1%; the exceptions are 2024 "other" classes (+12%) and 2024 individual life (−6%).
- **Next year's report:** every insurer's own-year premium is compared with the prior-year column of the next report. 128 of 129 pairs agree within 2%.

## Caveats

- From 2023, insurers report under IFRS 17: incurred claims, insurance revenue and the insurance service result replace net claims, earned premium and the underwriting result, so ratios are not comparable across 2018/2023.
- General business includes health insurers (AAR, Strategis, Jubilee Health) as TIRA's appendices print them. TIRA's 2025 main text treats health as its own segment, so its headline "general" total differs from the appendix.
- Composite insurers (NIC) appear once in life and once in general.

## Outputs

As in the other country repositories, the file names keep the shared `life_` prefix; the `line` column says the segment (`total` = life, `nl_*` = general).

| File | What |
|---|---|
| `data/processed/life_long.csv.gz` | Every value read, with page and table |
| `data/processed/life_standard.csv.gz` | Standard lines and measures, TZS and US$ (World Bank rates) |
| `data/processed/life_annual_by_company.csv`, `life_consolidated.xlsx` | Views by insurer and year |
| `site/` | The explorer (index.html, app.js, data/explorer.json) |
| `validation/` | Totals checks, unmapped names, table inventory |

## Rebuild

```bash
sudo apt-get install poppler-utils   # pdftotext
pip install -r requirements.txt
./run_all.sh            # download (config/sources.csv) and rebuild
./run_all.sh --offline  # rebuild from data/raw
pytest -q
```

To add a year:
1. Put the report in `config/sources.csv`.
2. Find its appendix pages and add one row per table to `reference/pdf_tables.csv`.
3. Run the pipeline, then check `validation/layout_totals_check.csv` and `validation/unmapped_names.csv`.

Source: Tanzania Insurance Regulatory Authority, https://www.tira.go.tz/publications/annual-market-report
