"""Check the build and write validation/SUMMARY.md.

Checks:
  totals      for every table, the insurers' values add up to the market total the regulator printed
  splits      for every insurer and year, the business lines add up to its printed total
  cross_table a market figure printed in two tables agrees (a mismatch usually means wrong units)
  names       every printed company name is mapped (in strict mode an unmapped name fails the build)
Also writes validation/coverage.csv: which years have which lines and measures, by source type.
"""
import os
import sys

import pandas as pd

from .common import DETAIL_LINES, SEGMENT_OF_LINE, PROCESSED, RAW, VALIDATION, country, read_csv, read_frame, write_csv

TOL = 0.005


def totals_check(long):
    out = []
    if long.empty:
        return out
    long = long[long["comparative"] == 0]
    keys = ["source_file", "where", "table_title", "label_raw"]
    tot = long[long["is_total"] == 1].groupby(keys)["value"].first()
    ins = long[long["is_total"] == 0].groupby(keys)["value"].agg(["sum", "size"])
    j = ins.join(tot.rename("printed"), how="inner").reset_index()
    for r in j.itertuples(index=False):
        if r.size < 2:
            continue
        gap = r.sum - r.printed
        ok = abs(gap) <= max(1.0, TOL * abs(r.printed))
        out.append(dict(check="totals", source_file=r.source_file, where=r.where, item=r.label_raw,
                        expected=r.printed, got=r.sum, gap=gap, ok=int(ok)))
    return out


def splits_check(std):
    out = []
    if std.empty:
        return out
    g = std[(std["measure"] == "gross_premium") & (std["company_id"] != "_market") & (std["table_key"] != "arseg_shares")]
    for (cid, pt, y, q), d in g.groupby(["company_id", "period_type", "year", "quarter"]):
        v = d.set_index("line")["value_local"]
        seg = v.index.map(SEGMENT_OF_LINE)
        inner = ~v.index.isin(["total", "nl_total", "all_classes"] + DETAIL_LINES)
        for name, total, parts in (("life lines", "total", v[inner & (seg == "life")]), ("non-life lines", "nl_total", v[inner & (seg == "non_life")]),
                                   ("life + non-life", "all_classes", v[v.index.isin(["total", "nl_total"])])):
            if total not in v or parts.empty or (total == "all_classes" and len(parts) < 2):
                continue
            gap = parts.sum() - v[total]
            ok = abs(gap) <= max(5e6, 0.01 * abs(v[total]))
            out.append(dict(check="splits", source_file=pt, where=f"{y}Q{q}", item=f"{cid}: {name}", expected=v[total],
                            got=parts.sum(), gap=gap, ok=int(ok)))
    return out


def cross_table_check(panel):
    """The same market figure printed in two tables (e.g. a summary table and an appendix) should agree.
    A disagreement usually means a table's units are set wrongly in reference/table_map.csv."""
    out = []
    if panel.empty:
        return out
    m = panel[(panel["company_id"] == "_market") & panel["line_std"].notna() & (panel["line_std"] != "")]
    m = m[~m["measure"].isin(["market_share_pct", "loss_ratio_pct"])]
    for (pt, y, q, line, meas), d in m.groupby(["period_type", "year", "quarter", "line_std", "measure"]):
        v = d.groupby("table_key")["value_local"].first()
        if len(v) < 2:
            continue
        lo, hi = v.min(), v.max()
        ok = hi - lo <= max(1000.0, 0.02 * abs(hi))
        out.append(dict(check="cross_table", source_file=" vs ".join(v.index), where=f"{y}Q{q} {pt}",
                        item=f"{line} {meas}", expected=hi, got=lo, gap=hi - lo, ok=int(ok)))
    return out


def asan_vs_arseg(panel):
    """ASAN members added up, as a share of ARSEG's printed market figure (validation/asan_vs_arseg.csv)."""
    a = panel[(panel["table_key"] == "asan") & (panel["company_id"] != "_market") & (panel["period_type"] == "annual")]
    if a.empty:
        return
    k = ["year", "line_std", "measure"]
    m = panel[(panel["table_key"] == "arseg_lines") & (panel["company_id"] == "_market")].groupby(k)["value_local"].first().rename("arseg")
    j = a.groupby(k)["value_local"].sum().rename("asan").to_frame().join(m, how="inner")
    j["asan_pct_of_arseg"] = (j["asan"] / j["arseg"] * 100).round(1)
    j.reset_index().to_csv(os.path.join(VALIDATION, "asan_vs_arseg.csv"), index=False)


def main():
    cfg = country()
    lp = os.path.join(PROCESSED, "life_long.csv.gz")
    long = read_frame(lp)
    sp = os.path.join(PROCESSED, "life_standard.csv.gz")
    std = read_frame(sp)
    pp = os.path.join(PROCESSED, "life_panel.csv.gz")
    panel = read_frame(pp)
    checks = totals_check(long) + splits_check(std) + cross_table_check(panel)
    write_csv(os.path.join(VALIDATION, "checks.csv"), checks,
              ["check", "source_file", "where", "item", "expected", "got", "gap", "ok"])
    asan_vs_arseg(panel)
    unmapped = read_csv(os.path.join(VALIDATION, "unmapped_names.csv"))
    manifest = read_csv(os.path.join(RAW, "manifest.csv"))
    inv = read_csv(os.path.join(VALIDATION, "table_inventory.csv"))
    cov = (std.groupby(["period_type", "year", "line", "measure"]).agg(insurers=("company_id", "nunique")).reset_index()
           if not std.empty else pd.DataFrame(columns=["period_type", "year", "line", "measure", "insurers"]))
    cov.to_csv(os.path.join(VALIDATION, "coverage.csv"), index=False)

    lines = [f"# Validation summary - {cfg['name']} ({cfg['regulator']})", ""]
    ok_files = [m for m in manifest if m["status"] == "ok"]
    lines += [f"- Source files: {len(ok_files)} downloaded, {len(manifest) - len(ok_files)} listed but not available",
              f"- Tables seen: {len(inv)}; read: {sum(1 for i in inv if i['rows_read'] not in ('', '0'))}; "
              f"not understood: {sum(1 for i in inv if i['layout'] == 'not_understood')}; errors: {sum(1 for i in inv if i['layout'] == 'error')}",
              f"- Values extracted: {len(long)}; on standard lines and measures: {len(std)}",
              f"- Unmapped company names: {len(unmapped)}"]
    for c in ("totals", "splits", "cross_table"):
        cc = [x for x in checks if x["check"] == c]
        lines.append(f"- {c} checks: {sum(x['ok'] for x in cc)} of {len(cc)} pass")
    if unmapped:
        lines += ["", "## Unmapped names (add to reference/name_patterns.csv)", ""]
        lines += [f"- {u['raw_name']} ({u['first_year']}-{u['last_year']})" for u in unmapped[:80]]
    if not cov.empty:
        lines += ["", "## Coverage (insurers with a value)", ""]
        for pt, d in cov[cov["measure"].isin(["gross_premium", "net_premium", "claims", "gross_claims"])].groupby("period_type"):
            piv = d.pivot_table(index=["line", "measure"], columns="year", values="insurers", aggfunc="first")
            lines += [f"### {pt}", "", piv.fillna(0).astype(int).to_markdown(), ""]
    missing = [m for m in manifest if m["status"] != "ok"]
    if missing:
        lines += ["", "## Listed sources not available", ""] + [f"- {m['kind']} {m['year']} Q{m['quarter'] or '-'}: {m['url']}" for m in missing]
    with open(os.path.join(VALIDATION, "SUMMARY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:9]))
    if cfg.get("strict") and unmapped:
        print("strict mode: unmapped names fail the build")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
