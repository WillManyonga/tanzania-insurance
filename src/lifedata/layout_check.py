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
    # Names: an insurer's income statement must be about the size of its premium in the premium table. A table read
    # against the wrong header row still adds up to its total, but fails here.
    own = d[(d.is_total == 0) & mapped & d.line_std.isin(["total", "nl_total"])]
    size = own[own.measure.isin(["gross_premium", "insurance_revenue"])].groupby(["year", "line_std", "raw_name", "table_key", "measure"]).value.sum().unstack(["table_key", "measure"])
    names = []
    for prem, stat in (("tz_gen_gwp", "tz_gen_is"), ("tz_life_gwp", "tz_life_is")):
        for m in ("gross_premium", "insurance_revenue"):
            if (stat, m) in size and (prem, "gross_premium") in size:
                x = size[[(prem, "gross_premium"), (stat, m)]].dropna()
                x.columns = ["premium", "statement"]
                x = x[x.premium > 2e9].reset_index()
                x["measure"], x["ratio"] = m, (x.statement / x.premium).round(3)
                names.append(x)
    if names:
        n = pd.concat(names)
        n["status"] = ["ok" if (0.7 if m == "gross_premium" else 0.4) <= q <= 1.6 else "check" for q, m in zip(n.ratio, n.measure)]
        n.to_csv(os.path.join(VALIDATION, "names_check.csv"), index=False)
        print(f"names: {(n.status == 'ok').sum()} of {len(n)} statements match the insurer's premium in size")
    r.to_csv(os.path.join(VALIDATION, "layout_totals_check.csv"), index=False)
    print(f"layout tables: {len(r)} totals checked, {(r.status == 'ok').sum()} within 1%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
