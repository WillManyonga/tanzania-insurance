# tanzania-insurance

Tanzania's insurance market by insurer: **life and general (non-life) business, 2004 to 2025**, rebuilt from the annual market reports of the regulator, TIRA, in TZS and US$.

This is the Tanzania instance of the pan-African insurance dataset. It uses the shared `lifedata` pipeline, and its outputs have the same schema as the Botswana and Angola repositories.

**Country profile:** [COUNTRY_PROFILE.md](COUNTRY_PROFILE.md) has the main indicators, premium by class and every insurer's premium for the latest two years, in local currency and US dollars. The [explorer](https://claude.ai/artifact/8K9jGNQdx4yUvCgVbtmJiW)'s Country profile page shows the same for every year, and `data/processed/country_profile.csv` holds the table. Rebuild with `python tools/country_profile.py`.

**Registered companies:** the explorer lists insurers and reinsurers by year on one page, and brokers and other licensed firms on another, one type at a time. `reference/register.csv` holds the names as printed, with the source; `reference/register_counts.csv` holds the numbers the regulator (or insurers' federation) published; `data/processed/register.csv` is the joined table. `reference/register_aliases.csv` holds the names joined by hand (renames and spellings); correct it there if a link is wrong. The `basis` column says where a name comes from: `register` is a printed list for that year, `filings` or `returns` means the insurer reported figures for the year (used when no list is available, so a licensed company that did not report is missing), and `licence_date` means the year was worked out from the licence date on a later list (so companies that have since closed are missing). Individual agents are counted, not named. Rebuild with `python tools/register.py`.

**Filled gaps (asterisk):** no list of registrants is available for 2005, 2007, 2014, 2019 and 2020. For those years a company is added when it is on both the last list before the gap and the first list after it. These rows have the basis `filled` and carry an asterisk in the explorer. Gaps longer than two years (for example loss adjusters, 2016 to 2022) are left empty; the limit is in `reference/register_options.csv`. A firm that joined or left inside the gap is missing. Alliance Life and Jubilee Life are also filled for the years when the printed list names only the parent company, because each reported life figures in those years. Filled rows are never used to work out who joined or left.

## What is in it

| | 2003 | 2004–2013 | 2014 | 2015–2018 | 2019–2020 | 2021–2022 | 2023–2025 (IFRS 17) |
|---|---|---|---|---|---|---|---|
| General gross premium by insurer | totals | by class | market total | by class | totals | by class | by class |
| General gross premium by class, market | – | ✓ | – | ✓ | ✓ | ✓ | ✓ |
| General net premium by insurer | – | 2011–2013 | market total | ✓ | totals | ✓ | – |
| General income statement by insurer | market total | ✓ | market total | ✓ | market total | ✓ | ✓ |
| Life gross premium by insurer | totals | by class | market total | by class | totals | by class | by class |
| Life income statement by insurer | – | ✓ | market total | ✓ | market total | ✓ | ✓ |

**The gap is 2014:** that report was not available, so 2014 comes from the prior-year columns of the 2015 report.

April–June 2021 is in `data/processed/quarter_2021_apr_jun.csv` (market by class). It is one quarter, not year to date, so it is kept out of the annual tables.

## The reports themselves, searchable

Every TIRA report used here is kept twice, under the same name:

| | Where | Example |
|---|---|---|
| Original PDF | `data/raw/<kind>/<year>/` | `TZA_2018_annual_report.pdf` |
| Markdown copy, tables included | [`reports/`](reports/README.md) | [`TZA_2018_annual_report.md`](reports/TZA_2018_annual_report.md) |

There are three kinds: `annual_report` (2004–2013, 2015–2025), `quarterly_report` (Q3 2019, Q1 2020, Q2 and Q4 2021) and `regulator_accounts` (TIRA's own audited accounts, years to June 2021–2025). Names follow `TZA_<year>[_Q<quarter>]_<kind>`.

- `reports/tables.csv` lists every table found, with its report, page and title. Start there to find figures that are not in the datasets.
- `reports/checks.csv` says how each page was read. Pages that are scans, or whose text is garbled in the PDF, were read by OCR and say so; confirm a figure from them in the PDF. Measured on proved tables, OCR got 99.0% of figures right in 2022 and 92.5% in 2021. The 2007 appendices are too coarsely scanned to read, and say so. `[?]` marks a figure that two OCR engines read differently.
- The datasets in `data/processed` do **not** use these copies. They have their own, stricter readings (below).
- `python tools/pdf_to_markdown.py` converts any new PDF; the scheduled refresh runs it.

**Missing:** the 2014 report. TIRA's link for 2014 opens the 2013 report again.

## How the tables are read

**Printed as text (most years).** `src/lifedata/pdf_layout.py` reads the tables by column position from `pdftotext -layout`. `reference/pdf_tables.csv` lists every table: year, pages, which side holds the insurers, segment, measure and units.

**Printed as pictures (2021) or with scrambled text (2022).** `tools/ocr_tables.py` finds the ruled lines, cuts out every cell and reads it with two unrelated OCR engines (Tesseract and RapidOCR). `tools/ocr_resolve.py` settles differences:
1. 3,126 of 3,269 cells: both engines read the same number.
2. 44 cells: the reading that makes the row add up.
3. 99 cells: read by eye from the page image and listed in `reference/ocr_corrections.csv`.

`validation/ocr_checks.csv` then tests class sums, column sums and accounting identities: 510 of 515 hold. Three of the five misses are one printing error in the 2021 report (underwriting result −2,232, where its insurers add up to −2,140; the 2022 report prints −2,139). The other two are minor investment rows that the dataset does not use.

**2007** is scanned too coarsely for OCR. It was read by eye, and every row, column and identity was checked by arithmetic. One cell was corrected that way (Jubilee's underwriting balance: 925).

**A few text tables with uneven columns** were typed in from the printed text. All read or typed pages are in `reference/ocr_pages/`, one text file a page, with the method on the first line. The scheduled refresh uses these files and does not run OCR.

## Checks

- **Printed totals** (`validation/layout_totals_check.csv`): 583 of 593 agree within 1%. In the ten misses the report's own total differs from its insurers: net income 2009 and 2010, the underwriting result 2021 and 2022, and six lines of the 2025 general statement (which has no column for Jubilee Health).
- **Classes against each insurer's total** (`validation/checks.csv`): 526 of 526 agree.
- **Right insurer** (`validation/names_check.csv`): each income statement is compared in size with the same insurer's premium table. 413 of 418 match; the other five are Star General and Maxinsure, small insurers with much inward reinsurance.
- **Next year's report:** 551 of 569 premium figures agree within 2% with the prior-year column of the next report. Fourteen misses are in the 2005 and 2008 reports, which print the prior-year column against the wrong insurers. The other four are restatements (the largest: NIC general 2023, 74,606m restated to 99,016m). Each year's own figure is always the one used.

The general premium in the premium tables includes inward reinsurance and the income statement's first line does not, so the two differ by 2–6%.

## Corrected on 23 December 2026

Earlier versions of this repository had these errors:
- 2016, 2018 and 2023: life premium by class was incomplete (group life missing in 2016 and 2018, all classes in 2023).
- 2023: general premium by insurer and class was missing; only the market figures were there.
- 2024: theft, travel, goods in transit and miscellaneous were only partly included in "Other non-life".
- 2025: most insurers had no split for the main general classes, and Strategis, Tanzindia and ZIC were missing from general premium, so the market total was too low.
- 2025: the general income statement (claims, revenue, profit) was attached to the wrong insurers for most companies.

## Names

Printed names are resolved by segment in `reference/insurer_names.csv`, because NIC, Alliance, Jubilee and ZIC are different businesses in life and general tables. Renamed insurers are one line, with the evidence in `reference/corporate_events.csv`. Where a report prints an old company's prior-year premium beside a new name, that is the proof. The link from Metropolitan to Meticulous is inferred from the 2021 change of ownership.

## Caveats

- From 2023, insurers report under IFRS 17, so ratios are not comparable across 2022/2023.
- To 2008 health is inside "Miscellaneous and accident" (shown as Other non-life). Life was split into pension, annuity and other business, not individual and group.
- Group credit life is printed only for 2025, inside group life.
- The 2020 class split is provisional (0.2% above the final total).
- NHIF, the public health fund printed in the 2025 general appendix, is left out.
- The printed 2024 total of the life insurance service result (−49,743) does not agree with its insurers (7,090) and is left out.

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
3. If the page is a picture, add it to `reference/ocr_tables.csv` and run the two scripts in `tools/` (they need opencv, pytesseract and rapidocr-onnxruntime).
4. Run the pipeline, then check `validation/layout_totals_check.csv`, `validation/checks.csv` and `validation/unmapped_names.csv`.

Source: Tanzania Insurance Regulatory Authority, https://www.tira.go.tz/publications/annual-market-report
