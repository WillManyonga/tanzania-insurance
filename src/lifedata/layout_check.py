"""Check every table read through reference/pdf_tables.csv: the sum of insurers against the total the regulator
printed in the same table (own-year figures only). Writes validation/layout_totals_check.csv."""
import os
import sys

import pandas as pd

from .common import PROCESSED, VALIDATION


def main():
    path = os.path.join(PROCESSED, "life_long.csv.gz")
    d = pd.read_csv(path, keep_default_na=False)
    d = d[d.source_ref.str.contains(r"^\S+ p\d", regex=True) & (d.year == d.label_year)]
    if d.empty:
        return 0
    mapped = d.raw_name.str.fullmatch(r"[A-Z0-9 ]+")  # resolved company ids (unmapped printed names keep their case)
    rows = []
    for k, x in d.groupby(["table_key", "year", "line_std", "measure"]):
        tot = x[x.is_total == 1]
        if tot.empty:
            continue
        ins = x[(x.is_total == 0) & mapped[x.index]]
        s, t = ins.value.sum(), tot.value.sum()
        rows.append(dict(table_key=k[0], year=k[1], line=k[2], measure=k[3], insurers=len(ins),
                         sum_of_insurers=s, printed_total=t, diff_pct=round((s / t - 1) * 100, 2) if t else None))
    r = pd.DataFrame(rows)
    r["status"] = ["ok" if (d is not None and d == d and abs(d) <= 1) or (s == 0 and t == 0) else "check"
                   for d, s, t in zip(r.diff_pct, r.sum_of_insurers, r.printed_total)]
    r.to_csv(os.path.join(VALIDATION, "layout_totals_check.csv"), index=False)
    print(f"layout tables: {len(r)} totals checked, {(r.status == 'ok').sum()} within 1%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
