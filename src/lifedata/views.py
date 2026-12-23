"""Build the standard (pan-African) outputs from the panel.

Writes to data/processed/:
  life_standard.csv.gz         every value on a standard line and measure, in local currency and US$, with its source
  life_annual_by_company.csv   per insurer, year and line: gross and net premium, claims, risk loss ratio, share, rank
  life_market_by_line.csv      the market per year and line: summed over insurers, or as printed where only totals exist
  life_quarterly_by_company.csv  year-to-date quarterly figures on the same lines
  life_consolidated.xlsx       all of the above for Excel

Risk loss ratio (as in the Kenya repository): claims / net written premium, on the protection lines
(individual life, group life, credit life). Where a source prints no net premium the gross premium is used
and loss_ratio_basis says so. "total_risk" sums the three risk lines. On the total line the same
calculation is reported as claims_ratio (all life business; may include maturities where the source does).
"""
import os
import sys

import pandas as pd

from .common import CONFIG, DETAIL_LINES, PROCESSED, REF, STANDARD_LINES, STANDARD_MEASURES, country, read_csv, read_frame

RISK = [k for k, (_, r) in STANDARD_LINES.items() if r and k not in DETAIL_LINES]
OUT_COLS = ["country", "currency", "company_id", "stream_id", "display_name", "segment", "period_type", "year",
            "quarter", "period_end", "line", "measure", "value_local", "value_usd", "lcu_per_usd", "table_key",
            "source_file", "where", "source_ref"]


def fx_table():
    rows = read_csv(os.path.join(CONFIG, "fx_usd.csv"))
    return {int(r["year"]): float(r["lcu_per_usd"]) for r in rows if r.get("lcu_per_usd")}


def standardise(panel, cfg):
    order = {r["table_key"]: int(r["order"]) for r in read_csv(os.path.join(REF, "table_map.csv"))}
    s = panel[panel["line_std"].isin(STANDARD_LINES) & panel["measure"].isin(STANDARD_MEASURES)].copy()
    s["table_order"] = s["table_key"].map(lambda k: order.get(k, 999))
    s = s.sort_values(["table_order", "comparative"])
    s = s.drop_duplicates(["company_id", "period_type", "year", "quarter", "line_std", "measure"], keep="first")
    fx = fx_table()
    s["lcu_per_usd"] = s["year"].map(fx)
    s["value_usd"] = s["value_local"] / s["lcu_per_usd"]
    pct = s["measure"].isin(["market_share_pct", "loss_ratio_pct", "policies"])
    s.loc[pct, ["value_usd", "lcu_per_usd"]] = None
    s["country"], s["currency"] = cfg["iso3"], cfg["currency"]
    s = s.rename(columns={"line_std": "line"})
    return s[OUT_COLS].sort_values(["year", "quarter", "company_id", "line", "measure"])


def annual(std, cfg):
    """One figure per company, year, line and measure: annual reports first, else Q4 year to date."""
    pref = cfg.get("annual_source_preference", ["annual", "ytd"])
    a = std[(std["period_type"] == "annual") | ((std["period_type"] == "ytd") & (std["quarter"] == 4))].copy()
    a["pref"] = a["period_type"].map(lambda p: pref.index(p) if p in pref else 9)
    a = a.sort_values("pref").drop_duplicates(["company_id", "year", "line", "measure"], keep="first")
    return a


def ratio_frame(wide):
    for c in ("gross_premium", "net_premium", "claims", "benefits"):
        if c not in wide:
            wide[c] = float("nan")
    denom = wide["net_premium"].where(wide["net_premium"] > 0)
    basis = pd.Series("net", index=wide.index).where(denom.notna(), "gross")
    denom = denom.fillna(wide["gross_premium"].where(wide["gross_premium"] > 0))
    wide["risk_loss_ratio"] = (wide["claims"] / denom).where(wide["line"].isin(RISK + ["total_risk"]))
    # All-life claims ratio on the total line: includes maturities and surrenders where the source does.
    wide["claims_ratio"] = (wide["claims"] / denom).where(wide["line"].isin(["total", "all_classes"]))
    wide["loss_ratio_basis"] = basis.where(wide["risk_loss_ratio"].notna() | wide["claims_ratio"].notna(), "")
    if "gross_claims" in wide:  # before reinsurance: the basis ARSEG prints its loss ratios on
        wide["gross_loss_ratio"] = wide["gross_claims"] / wide["gross_premium"].where(wide["gross_premium"] > 0)
    wide["benefits_ratio"] = wide["benefits"] / wide["gross_premium"].where(wide["gross_premium"] > 0)
    return wide


def by_company(a):
    money = a[~a["measure"].isin(["market_share_pct", "loss_ratio_pct", "policies"])]
    ins = money[money["company_id"] != "_market"]
    idx = ["company_id", "stream_id", "display_name", "year", "line"]
    wide = (ins.pivot_table(index=idx, columns="measure", values="value_local", aggfunc="first").reset_index()
            if not ins.empty else pd.DataFrame(columns=idx + ["gross_premium"]))
    risk = wide[wide["line"].isin(RISK)].groupby(["company_id", "stream_id", "display_name", "year"]).sum(numeric_only=True,
                                                                                                         min_count=1).reset_index()
    risk["line"] = "total_risk"
    wide = pd.concat([wide, risk], ignore_index=True)
    wide = ratio_frame(wide)
    # Share and rank on total life premium, and on all classes where a composite market prints that instead.
    tot = wide[wide["line"].isin(["total", "all_classes"])][["company_id", "year", "line", "gross_premium"]]
    tot = tot[tot["gross_premium"] > 0]
    tot["market_share"] = tot["gross_premium"] / tot.groupby(["year", "line"])["gross_premium"].transform("sum")
    tot["rank"] = tot.groupby(["year", "line"])["gross_premium"].rank(ascending=False, method="min")
    wide = wide.merge(tot[["company_id", "year", "line", "market_share", "rank"]], on=["company_id", "year", "line"], how="left")
    share = a[(a["measure"] == "market_share_pct") & (a["company_id"] != "_market")]
    if not share.empty:  # printed shares (Angola) where no premium by insurer exists
        ps = (share.groupby(["company_id", "stream_id", "display_name", "year", "line"])["value_local"].first()
              .rename("printed_share_pct").reset_index())
        wide = wide.merge(ps, on=["company_id", "stream_id", "display_name", "year", "line"], how="outer")
    if wide.empty:
        return wide
    return wide.sort_values(["year", "line", "rank"])


def by_market(a):
    money = a[~a["measure"].isin(["market_share_pct", "loss_ratio_pct", "policies"])]
    ins = money[money["company_id"] != "_market"]
    # The regulator's printed market total wins where there is one (an appendix may list only the larger
    # insurers); otherwise the market is the sum over insurers.
    summed = ins.groupby(["year", "line", "measure"]).agg(value_local=("value_local", "sum"),
                                                          insurers=("company_id", "nunique")).reset_index()
    summed["source"] = "sum_of_insurers"
    printed = money[money["company_id"] == "_market"].groupby(["year", "line", "measure"])["value_local"].first().reset_index()
    printed["source"] = "printed_market_total"
    printed = printed.merge(summed[["year", "line", "measure", "insurers"]], on=["year", "line", "measure"], how="left")
    have = set(zip(printed["year"], printed["line"], printed["measure"]))
    summed = summed[[k not in have for k in zip(summed["year"], summed["line"], summed["measure"])]]
    m = pd.concat([printed, summed], ignore_index=True)
    if m.empty:
        return m
    wide = m.pivot_table(index=["year", "line"], columns="measure", values="value_local", aggfunc="first").reset_index()
    src = m.groupby(["year", "line"])["source"].first().reset_index()
    wide = wide.merge(src, on=["year", "line"])
    risk = wide[wide["line"].isin(RISK)].groupby("year").sum(numeric_only=True, min_count=1).reset_index()
    risk["line"], risk["source"] = "total_risk", "sum_of_risk_lines"
    wide = ratio_frame(pd.concat([wide, risk], ignore_index=True))
    printed_lr = a[(a["measure"] == "loss_ratio_pct") & (a["company_id"] == "_market")]
    if not printed_lr.empty:
        p = printed_lr.groupby(["year", "line"])["value_local"].first().rename("printed_loss_ratio_pct").reset_index()
        wide = wide.merge(p, on=["year", "line"], how="left")
    return wide.sort_values(["year", "line"])


def main():
    cfg = country()
    path = os.path.join(PROCESSED, "life_panel.csv.gz")
    panel = read_frame(path, keep_default_na=False, na_values=[""])
    if panel.empty:
        for f in ("life_annual_by_company.csv", "life_market_by_line.csv", "life_quarterly_by_company.csv"):
            pd.DataFrame().to_csv(os.path.join(PROCESSED, f), index=False)
        pd.DataFrame(columns=OUT_COLS).to_csv(os.path.join(PROCESSED, "life_standard.csv.gz"), index=False)
        print("no panel rows yet")
        return 0
    for c in ("line_std", "measure"):
        panel[c] = panel[c].fillna("")
    std = standardise(panel, cfg)
    std.to_csv(os.path.join(PROCESSED, "life_standard.csv.gz"), index=False)
    a = annual(std, cfg)
    comp, mkt = by_company(a), by_market(a)
    comp.to_csv(os.path.join(PROCESSED, "life_annual_by_company.csv"), index=False)
    mkt.to_csv(os.path.join(PROCESSED, "life_market_by_line.csv"), index=False)
    q = std[std["period_type"] == "ytd"]
    qw = (q.pivot_table(index=["company_id", "display_name", "year", "quarter", "line"], columns="measure",
                        values="value_local", aggfunc="first").reset_index()) if not q.empty else pd.DataFrame()
    if not qw.empty:
        qw = ratio_frame(qw)
    qw.to_csv(os.path.join(PROCESSED, "life_quarterly_by_company.csv"), index=False)
    with pd.ExcelWriter(os.path.join(PROCESSED, "life_consolidated.xlsx")) as xw:
        notes = pd.DataFrame({"item": ["Country", "Regulator", "Currency", "Units", "Risk loss ratio", "Lines"],
                              "value": [cfg["name"], cfg["regulator"], cfg["currency"],
                                        "Local currency units (already multiplied out); US$ at annual average rates",
                                        "claims / net written premium on individual, group and credit life",
                                        "; ".join(f"{k} = {v[0]}" for k, v in STANDARD_LINES.items())]})
        notes.to_excel(xw, sheet_name="README", index=False)
        comp.to_excel(xw, sheet_name="annual_by_company", index=False)
        mkt.to_excel(xw, sheet_name="market_by_line", index=False)
        if not qw.empty:
            qw.to_excel(xw, sheet_name="quarterly_by_company", index=False)
        names = pd.read_csv(os.path.join(REF, "companies.csv"))
        names.to_excel(xw, sheet_name="companies", index=False)
        pd.read_csv(os.path.join(REF, "corporate_events.csv")).to_excel(xw, sheet_name="corporate_events", index=False)
    print(f"standard rows {len(std)}; company-years {comp[['company_id', 'year']].drop_duplicates().shape[0] if not comp.empty else 0}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
