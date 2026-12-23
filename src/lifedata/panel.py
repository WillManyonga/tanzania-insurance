"""Put the extracted values on stable company ids, apply units, and derive single-quarter figures.

Writes:
  data/processed/life_panel.csv.gz    life_long + company_id, stream_id, value_local (in currency units), q_value
  validation/name_timeline.csv        every printed name, the id it maps to, first and last year seen
  validation/unmapped_names.csv       printed names no pattern matched

Prior-year comparative columns (a "2020 Total" printed in the 2021 report) are kept as values for 2020,
but a figure printed for its own year always wins over a comparative printed a year later.
Quarterly figures are year to date; the single quarter for Qn is YTD(Qn) - YTD(Qn-1).
"""
import os
import sys

import pandas as pd

from .common import PROCESSED, VALIDATION, country, load_refs, norm_name, period_end, read_frame, slug

UNITLESS = {"market_share_pct", "loss_ratio_pct", "policies"}


def map_names(df, companies, names):
    cache = {}
    for n, y, q in df[["raw_name", "year", "quarter"]].drop_duplicates().itertuples(index=False):
        if n == "_MARKET":
            cache[(n, y, q)] = "_market"
            continue
        period, cid = f"{y}Q{q}", ""
        for rx, row in names.items:
            lo, hi = row.get("valid_from") or "0000Q0", row.get("valid_to") or "9999Q9"
            if lo <= period <= hi and rx.search(norm_name(n)):
                cid = row["company_id"]
                break
        cache[(n, y, q)] = cid
    df["company_id"] = [cache[k] for k in zip(df["raw_name"], df["year"], df["quarter"])]
    meta = lambda c, f, d="": companies.get(c, {}).get(f, d)  # noqa: E731
    df["stream_id"] = df["company_id"].map(lambda c: meta(c, "stream_id", c) or c)
    df["display_name"] = df["company_id"].map(lambda c: "Market total (as printed)" if c == "_market" else meta(c, "display_name"))
    df["segment"] = df["company_id"].map(lambda c: "market" if c == "_market" else meta(c, "segment", "unknown"))
    return df


def single_quarter(df):
    df = df.sort_values(["company_id", "table_key", "line_key", "measure", "year", "quarter"]).copy()
    df["q_value"] = float("nan")
    df["q_flag"] = ""
    f = df[(df["period_type"] == "ytd") & (df["table_kind"] == "flow")]
    g = f.groupby(["company_id", "table_key", "line_key", "measure", "year"], sort=False)
    prev_val, prev_q = g["value_local"].shift(1), g["quarter"].shift(1)
    q1 = f["quarter"] == 1
    diff = (~q1) & (prev_q == f["quarter"] - 1)
    df.loc[f.index, "q_flag"] = "previous_quarter_missing"
    df.loc[f.index[q1], ["q_value", "q_flag"]] = [None, "q1_is_ytd"]
    df.loc[f.index[q1], "q_value"] = f.loc[q1, "value_local"]
    df.loc[f.index[diff], "q_value"] = (f["value_local"] - prev_val)[diff]
    df.loc[f.index[diff], "q_flag"] = "ytd_difference"
    return df


def main():
    cfg = country()
    companies, names, _, _, _ = load_refs()
    path = os.path.join(PROCESSED, "life_long.csv.gz")
    df = read_frame(path, dtype={"unit_multiplier": "object", "line_std": "object", "measure": "object"},
                    keep_default_na=False, na_values=[""])
    if df.empty:
        print("life_long.csv.gz is empty - nothing extracted yet")
        for f in ("life_panel.csv.gz",):
            pd.DataFrame().to_csv(os.path.join(PROCESSED, f), index=False)
        pd.DataFrame(columns=["raw_name"]).to_csv(os.path.join(VALIDATION, "unmapped_names.csv"), index=False)
        return 0
    for c in ("line_std", "measure", "unit_multiplier"):
        df[c] = df[c].fillna("")
    df = map_names(df, companies, names)
    base_mult = float(cfg.get("unit_multiplier", 1))
    mult = df["unit_multiplier"].map(lambda u: float(u) if str(u).strip() else base_mult)
    df["value_local"] = df["value"] * mult.where(~df["measure"].isin(UNITLESS), 1.0)
    # Comparative columns describe an earlier year: move them there.
    df["source_year"] = df["year"]
    df["year"] = df["label_year"].astype(int)
    df["period_end"] = [period_end(y, q) for y, q in zip(df["year"], df["quarter"])]
    df["line_key"] = df["line_std"]
    blank = df["line_key"] == ""
    df.loc[blank, "line_key"] = df.loc[blank, "label_raw"].map(lambda s: "raw:" + slug(s, 50))

    tl = (df[df["company_id"] != "_market"].groupby(["raw_name", "company_id"])
            .agg(first_year=("year", "min"), last_year=("year", "max"), values=("value", "size"))
            .reset_index().sort_values(["company_id", "first_year"]))
    tl.to_csv(os.path.join(VALIDATION, "name_timeline.csv"), index=False)
    unmapped = tl[tl["company_id"] == ""]
    unmapped.to_csv(os.path.join(VALIDATION, "unmapped_names.csv"), index=False)

    keys = ["company_id", "period_type", "year", "quarter", "table_key", "line_key", "measure"]
    mapped = df[df["company_id"] != ""].sort_values(["comparative", "source_year"], ascending=[True, False])
    dup = mapped.duplicated(keys, keep="first")
    mapped[dup & (mapped["comparative"] == 0)].to_csv(os.path.join(VALIDATION, "duplicate_rows.csv"), index=False)
    panel = single_quarter(mapped[~dup])
    panel.to_csv(os.path.join(PROCESSED, "life_panel.csv.gz"), index=False)
    print(f"{len(panel)} panel rows, {panel['company_id'].nunique()} ids; {len(unmapped)} unmapped names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
