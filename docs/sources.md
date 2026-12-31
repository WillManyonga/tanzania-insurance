# Sources: Tanzania Insurance Regulatory Authority (TIRA)

| What | Format | Period | What it gives |
|---|---|---|---|
| Annual Insurance Market Performance Report | PDF, one a year (2019–2021 in one volume) | 2015 to 2025 | Market life premium by class, claims by class, life insurers' income statement; to 2018 also appendix tables by insurer (3B: long-term gross premium by insurer; 4B: life insurers' income statements) |

| Quarterly market reports | PDF, irregular | Q3 2019, Q1 2020, Q2 2021, Q4 2021 | Market figures by class for part of a year; kept in `data/raw` and `reports/`, only Q2 2021 is in the datasets |
| TIRA audited financial statements | PDF (scans) | Years to 30 June 2021 to 2025 | The regulator's own accounts: levies, licence fees, costs; kept in `data/raw` and `reports/` |

TIRA publishes no quarterly statistics workbooks. In recent reports, figures by insurer appear mainly in a
"market leaders" chart (gross premium, claims paid, claim ratio). The pipeline reads that only where it
is printed as a table, so insurer-level coverage after 2018 depends on what each year's report prints.
The 2025 report splits life premium into group credit life and other classes; earlier reports print
Individual Life, Group Life and Other Life.

Expected coverage: Partial. Market by class every year; insurer-level premium to 2018 and wherever later reports print a table. A Kenya-style risk ratio by insurer is possible only where an insurer's claims and net premium are both printed.
