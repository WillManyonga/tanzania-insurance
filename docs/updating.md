# Keeping the data up to date

In a normal period nothing needs doing by hand. The **Refresh data** workflow runs on the 7th and
22nd of every month. It finds new files on the regulator's site, downloads them, rebuilds every
table, checks them and commits the result. When something needs attention it opens a GitHub issue.

## The usual fixes

All of them are edits to small CSV files in `reference/`. Committing an edit re-runs the build.

**A company name is not recognised.** The issue, and `validation/unmapped_names.csv`, list it.
Add a row to `reference/name_patterns.csv` with a regular expression for the printed name and the
`company_id` it belongs to. Names are matched upper-case, without accents, with LTD/LIMITED/PLC/S.A.
removed. A new insurer also needs a row in `reference/companies.csv`.

**A company changed its name, merged, or left the market.** Point the new name at the same
`company_id` (or a new id with the same `stream_id`), and add a dated row with a source to
`reference/corporate_events.csv`. `validation/name_timeline.csv` shows the first and last year
each printed name appears.

**A table is not being read.** `validation/table_inventory.csv` lists every table found in every
file, with its title and whether it was read. If a life table shows an empty `table_key`, add a
row to `reference/table_map.csv` with a pattern for its title, the measure it holds (gross_premium,
net_premium, claims, ...) and, if the regulator prints it in thousands or millions, the
`unit_multiplier`. If it shows `not_understood`, the company names were not found: add them to
`name_patterns.csv`.

**A column or row label is not mapped to a business line.** In `data/processed/life_panel.csv.gz`
such values have a `line_key` starting `raw:`. Add the label to `reference/label_map.csv`.

**Units look wrong.** The `cross_table` check in `validation/checks.csv` compares the same market
figure printed in two different tables. A gap of a factor of 1,000 or 1,000,000 means one table's
`unit_multiplier` in `reference/table_map.csv` is wrong.

**A file is missing.** Regulators move files. `validation/SUMMARY.md` lists every listed source
that could not be downloaded. Find the new link and put it in `config/sources.csv`. Leave `save_as`
blank unless you want a specific file name.

## Running it yourself

```bash
pip install -r requirements.txt
./run_all.sh            # discover + download + build
./run_all.sh --offline  # rebuild from the files already in data/raw
PYTHONPATH=src python -m pytest -q tests
```

## What each step does

| Step | Module | Output |
|---|---|---|
| Discover and download | `lifedata.download` | `data/raw/...`, `data/raw/manifest.csv` (SHA-256 of every file) |
| Exchange rates | `lifedata.fx` | `config/fx_usd.csv` (World Bank annual averages) |
| Read every table | `lifedata.extract` | `data/processed/life_long.csv.gz`, `validation/table_inventory.csv` |
| Company ids and units | `lifedata.panel` | `data/processed/life_panel.csv.gz`, `validation/name_timeline.csv` |
| Standard outputs | `lifedata.views` | `life_standard.csv.gz`, `life_annual_by_company.csv`, `life_market_by_line.csv`, `life_consolidated.xlsx` |
| Checks | `lifedata.validate` | `validation/checks.csv`, `validation/coverage.csv`, `validation/SUMMARY.md` |
| Explorer data | `lifedata.dashboard` | `site/data/data.json` |
