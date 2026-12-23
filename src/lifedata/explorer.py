"""Build site/data/explorer.json for the explorer page (site/index.html + site/app.js).

The explorer covers every segment the regulator publishes (life, non-life, reinsurers), the printed
market totals and, where they exist, figures by insurer. Values are in local currency millions.
"""
import datetime as dt
import json
import math
import os

import pandas as pd

from .common import DETAIL_LINES, PROCESSED, SEGMENT_OF_LINE, SITE, STANDARD_LINES, STANDARD_MEASURES, country, read_csv, REF

SEG_LABEL = {"life": "Life", "non_life": "Non-life (general)", "reinsurance": "Reinsurers",
             "medical_aid": "Medical aid", "all": "All classes (life and non-life)"}
SEG_ORDER = ["life", "non_life", "reinsurance", "medical_aid", "all"]


def main():
    cfg = country()
    s = pd.read_csv(os.path.join(PROCESSED, "life_standard.csv.gz"), keep_default_na=False,
                    dtype={"value_local": float})
    s = s[s.value_local.notna() & s.value_local.apply(lambda v: isinstance(v, float) and math.isfinite(v))]
    s["seg"] = s.line.map(SEGMENT_OF_LINE).fillna("life")
    s["period"] = [f"{y}" if pt == "annual" else f"{y}Q{q}" for y, q, pt in zip(s.year, s.quarter, s.period_type)]
    if (s.period_type == "annual").any():  # keep a part-year only where it is a half-year (labelled as such on the page)
        s = s[(s.period_type == "annual") | (s.quarter == 2)]
    # A printed parent line gives way to its parts, so that lines never count twice.
    split = set(map(tuple, s[(s.line == "nl_health") & (s.stream_id != "_market")][["period", "measure"]].values))
    parent = (s.line == "nl_accident_health") & pd.Series([(p, m) in split for p, m in zip(s.period, s.measure)], index=s.index, dtype=bool)
    s = s[~parent]
    s = s.drop_duplicates(["seg", "stream_id", "period", "line", "measure"])
    segs = [g for g in SEG_ORDER if g in set(s.seg)]
    periods = sorted(s.period.unique())
    years = [p for p in periods if p.isdigit()]
    if years:  # show missing years as gaps, not as joined points
        periods = sorted({str(y) for y in range(int(years[0]), int(years[-1]) + 1)} | set(periods))
    lines = sorted(s.line.unique())
    meas = [m for m in STANDARD_MEASURES if m in set(s.measure)]
    comps = sorted(s.stream_id.unique(), key=lambda c: (c != "_market", c))
    try:
        ref = {r["company_id"]: r for r in read_csv(os.path.join(REF, "companies.csv"))}
    except Exception:
        ref = {}
    names = s.groupby("stream_id").display_name.last().to_dict()
    cinfo = {c: {"name": ("Market total (as printed)" if c == "_market" else ref.get(c, {}).get("display_name") or names.get(c, c)),
                 "group": ref.get(c, {}).get("group", ""), "notes": ref.get(c, {}).get("notes", ""),
                 "status": ref.get(c, {}).get("status", ""),
                 "segments": [g for g in segs if ((s.stream_id == c) & (s.seg == g)).any()]} for c in comps}
    idx = lambda lst: {v: i for i, v in enumerate(lst)}
    gi, ci, pi, li, mi = idx(segs), idx(comps), idx(periods), idx(lines), idx(meas)
    rows = [[gi[r.seg], ci[r.stream_id], pi[r.period], li[r.line], mi[r.measure], round(r.value_local / 1e6, 3)]
            for r in s.itertuples() if r.measure in mi]
    extra = {}
    out = {"country": cfg["name"], "iso3": cfg["iso3"], "currency": cfg["currency"], "regulator": cfg["regulator"],
           "source_label": extra.get("source_label") or cfg.get("source_label", ""), "regulator_url": cfg.get("regulator_url", ""), "built": dt.date.today().isoformat(),
           "notes": cfg.get("notes", []) + extra.get("notes", cfg.get("public_notes", [])), "coverage": extra.get("coverage", cfg.get("coverage", [])), "highlight": cfg.get("highlight_company", ""),
           "segments": segs, "segment_labels": {g: SEG_LABEL[g] for g in segs}, "periods": periods, "lines": lines,
           "detail_lines": DETAIL_LINES,
           "line_labels": {l: STANDARD_LINES[l][0] for l in lines}, "measures": meas,
           "measure_labels": {m: STANDARD_MEASURES[m] for m in meas}, "companies": comps, "company_info": cinfo,
           "rows": rows}
    os.makedirs(os.path.join(SITE, "data"), exist_ok=True)
    with open(os.path.join(SITE, "data", "explorer.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"), ensure_ascii=False)
    print(f"explorer: {len(rows)} values, {len(comps) - ('_market' in comps)} insurers, segments {segs}, periods {periods[0]}-{periods[-1]}")


if __name__ == "__main__":
    main()
