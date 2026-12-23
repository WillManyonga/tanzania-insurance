"""Write site/data/data.json for the explorer page (site/index.html)."""
import datetime as dt
import json
import math
import os
import sys

import pandas as pd

from .common import CONFIG, PROCESSED, SITE, STANDARD_LINES, country, read_csv, read_frame

KEEP = ["gross_premium", "net_premium", "claims", "benefits", "risk_loss_ratio", "claims_ratio", "loss_ratio_basis",
        "market_share", "rank", "printed_share_pct", "printed_loss_ratio_pct", "source"]


def records(df, idx):
    out = []
    if df.empty:
        return out
    for r in df.to_dict("records"):
        o = {k: r[k] for k in idx if k in r}
        for k in KEEP:
            v = r.get(k)
            if v is None or (isinstance(v, float) and math.isnan(v)) or v == "":
                continue
            o[k] = round(v, 6) if isinstance(v, float) else v
        out.append(o)
    return out


def load(name):
    p = os.path.join(PROCESSED, name)
    return read_frame(p)


def main():
    cfg = country()
    comp, mkt = load("life_annual_by_company.csv"), load("life_market_by_line.csv")
    fx = {int(r["year"]): float(r["lcu_per_usd"]) for r in read_csv(os.path.join(CONFIG, "fx_usd.csv")) if r.get("lcu_per_usd")}
    names = {}
    if not comp.empty:
        names = comp.groupby("company_id")["display_name"].first().fillna("").to_dict()
    data = dict(country=cfg["name"], iso3=cfg["iso3"], regulator=cfg["regulator"], currency=cfg["currency"],
                highlight=cfg.get("highlight_company", ""), generated=dt.date.today().isoformat(),
                notes=cfg.get("notes", []),
                lines={k: v[0] for k, v in list(STANDARD_LINES.items()) + [("total_risk", ("Risk lines combined", 1))]},
                fx=fx, companies=[{"id": k, "name": v or k} for k, v in sorted(names.items(), key=lambda kv: kv[1] or kv[0])],
                market=records(mkt, ["year", "line"]), company=records(comp, ["company_id", "year", "line"]))
    with open(os.path.join(SITE, "data", "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"site data: {len(data['market'])} market rows, {len(data['company'])} company rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
