# Tanzania Life Insurance Data

Tanzania's life insurance business, from TIRA's Annual Insurance Market Performance Reports. Renamed, merged and exited companies are kept on one continuous line, with a dated, sourced
note for every change.

This repository follows the method of [kenya-life-insurance](https://github.com/WillManyonga/kenya-life-insurance):
trace every figure to its file, page or sheet, and row; check insurers against the regulator's printed
totals; tie every printed name to one stable id. The code is shared with the other country repositories
(`uganda-life-insurance`, `tanzania-life-insurance`, `angola-life-insurance`, `botswana-life-insurance`), so the outputs have one
schema (see `docs/schema.md`) and can be stacked into a pan-African dataset.

## Status

**Built, waiting for its first data run.** The pipeline, reference tables and explorer are in place and
tested on mock-ups of the regulator's layouts. The first run of the **Refresh data** workflow downloads
the regulator's files and builds the tables; `validation/SUMMARY.md` then shows what was read, and
`docs/updating.md` explains the fixes that the first run will ask for (names, table titles, units).

Expected coverage: Partial. Market by class every year; insurer-level premium to 2018 and wherever later reports print a table. A Kenya-style risk ratio by insurer is possible only where an insurer's claims and net premium are both printed.

## What the regulator publishes

| What | Format | Period | What it gives |
|---|---|---|---|
| Annual Insurance Market Performance Report | PDF, one a year (2019–2021 in one volume) | 2015 to 2025 | Market life premium by class, claims by class, life insurers' income statement; to 2018 also appendix tables by insurer (3B: long-term gross premium by insurer; 4B: life insurers' income statements) |

TIRA publishes no quarterly statistics files. In recent reports, figures by insurer appear mainly in a
"market leaders" chart (gross premium, claims paid, claim ratio). The pipeline reads that only where it
is printed as a table, so insurer-level coverage after 2018 depends on what each year's report prints.
The 2025 report splits life premium into group credit life and other classes; earlier reports print
Individual Life, Group Life and Other Life.

## What you get

| File | What it holds |
|---|---|
| `data/processed/life_annual_by_company.csv` | Per insurer, year and line: gross and net premium, claims, risk loss ratio, market share and rank |
| `data/processed/life_market_by_line.csv` | The market per year and line, summed over insurers or as printed |
| `data/processed/life_quarterly_by_company.csv` | Year-to-date quarterly figures, where the regulator publishes them |
| `data/processed/life_standard.csv.gz` | Every value on a standard line and measure, in TZS and US$, with its source |
| `data/processed/life_consolidated.xlsx` | All of the above for Excel |
| `data/processed/life_long.csv.gz` | Every extracted value exactly as printed, with file, page or sheet, and row |
| `validation/SUMMARY.md` | What was downloaded, read and checked |
| `site/index.html` | The explorer, published to GitHub Pages |

Money is in TZS (TIRA prints millions in its main tables; appendix units are set per table). US$ figures use World Bank annual average rates (`config/fx_usd.csv`).

## Risk loss ratio

As in the Kenya repository: **claims ÷ net written premium** on the protection lines (individual life,
group life, credit life) and on their total. Where a source prints no net premium, gross premium is
used and `loss_ratio_basis` says so. On total life the same calculation is reported as
`claims_ratio`; it includes maturities and surrenders where the regulator's claims figure does.

## The explorer

Published at `https://willmanyonga.github.io/tanzania-life-insurance/` once Pages is switched on (Settings → Pages →
Source: GitHub Actions). It shows:
- headline tiles: life premium and growth, number of insurers, top-3 share, and the risk loss ratio;
- gross premium by business line over time;
- risk loss ratio by line, market against any insurer;
- market share by insurer;
- a sortable table that also serves as the text version of the charts.

## Keeping it up to date

`.github/workflows/refresh.yml` runs on the 7th and 22nd of every month. It discovers new files on the
regulator's site, downloads them, rebuilds and checks everything, and commits the result. If a name or
layout is not recognised it opens an issue. See `docs/updating.md`.

```bash
pip install -r requirements.txt
./run_all.sh            # discover + download + build
./run_all.sh --offline  # rebuild from files already in data/raw
PYTHONPATH=src python -m pytest -q tests
```

## Roadmap

1. **First run.** Check `validation/table_inventory.csv` for the appendix titles in each year's PDF, and
   set each table's units in `reference/table_map.csv`. The `cross_table` check will flag a wrong unit.
2. **Charts.** If the market-leaders and claims-by-class panels after 2018 are only charts, read their data
   labels from the PDF text layer with a dedicated reader, rather than leaving the years blank.
3. **Names.** Confirm Sanlam → SanlamAllianz and the Jubilee Life / Jubilee Allianz names.
