"""Country profile: main indicators, market structure, premium by class and the list of insurers with their premium, for each year against the year before,
in local currency and US dollars.  Writes site/data/profile*.json (the explorer's Country profile page), COUNTRY_PROFILE.md or profiles/*.md, and data/processed/country_profile.csv.
Run after the main build: python tools/country_profile.py"""
import csv
import json
import os

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SEGS = [("non_life", "Non-life"), ("life", "Life"), ("hmo", "Health maintenance organisations"), ("micro", "Micro-insurance"), ("medical_aid", "Public medical schemes"), ("all", "All classes")]
TOTAL = {"life": "total", "non_life": "nl_total", "medical_aid": "medical_aid", "all": "all_classes", "hmo": "total", "micro": "total"}
GP, IR = "gross_premium", "insurance_revenue"
BASIS = {GP: "gross written premium", IR: "IFRS 17 insurance revenue"}
MEASURES = [GP, IR]


def facts():
    with open(os.path.join(ROOT, "reference", "country_facts.csv"), encoding="utf-8") as f:
        return {(r["iso3"], int(r["year"])): {k: float(v) for k, v in r.items() if v and k not in ("iso3", "year")} for r in csv.DictReader(f)}


FACTS = facts()


for (i, y), f in list(FACTS.items()):  # where the World Bank has no rate yet: the one implied by its GDP in both currencies
    if "lcu_per_usd" not in f and "gdp_usd" in f and "gdp_local" in f:
        f["lcu_implied"] = f["gdp_local"] / f["gdp_usd"]


def load():
    """[(code, config, long table with segment/company/line/measure/year/v, {year: rate}, {line: label})] whatever the repository's layout."""
    out = []
    if os.path.exists(os.path.join(ROOT, "src", "ugins")):  # Uganda
        p = pd.read_csv(os.path.join(ROOT, "data", "processed", "panel.csv.gz"), low_memory=False)
        p = p[(p.p_quarter == 4) & (p.measure == GP)]
        d = pd.DataFrame(dict(segment=p.segment, company_id=p.stream_id.replace({"_total": "_market"}), name=p.display_name, line=p.line.where(~((p.segment == "non_life") & (p.line == "total")), "nl_total"), measure=p.measure, year=p.p_year, v=p.value_ugx))
        j = json.load(open(os.path.join(ROOT, "site", "data", "uganda.json"), encoding="utf-8"))
        lab = {**{l: x for g in j["line_labels"].values() for l, x in g.items()}, **{(g, l): x for g, y in j["line_labels"].items() for l, x in y.items()}}
        names = {c: v["name"] for c, v in j["streams"].items()}
        d["v"] = pd.to_numeric(d.v)  # merged insurers share one line: add up the returns of a year
        d = d.groupby(["segment", "company_id", "line", "measure", "year"], as_index=False).agg(name=("name", "last"), v=("v", lambda x: x.sum(min_count=1)))
        d["name"] = [names.get(c, n) for c, n in zip(d.company_id, d.name)]
        cfg = dict(name="Uganda", iso3="UGA", currency="UGX", regulator="Insurance Regulatory Authority of Uganda", regulator_url="https://ira.go.ug", source_label="the Insurance Regulatory Authority's quarterly industry statistics (year to December, unaudited)")
        return [("", cfg, d, {y: (f["lcu_per_usd"], "World Bank, period average") for (i, y), f in FACTS.items() if i == "UGA" and "lcu_per_usd" in f}, lab)]
    multi = os.path.exists(os.path.join(ROOT, "countries"))
    for code in sorted(os.listdir(os.path.join(ROOT, "countries"))) if multi else [""]:
        base = os.path.join(ROOT, "countries", code) if multi else ROOT
        cfg = json.load(open(os.path.join(base, "config", "country.json"), encoding="utf-8"))
        x = pd.read_csv(os.path.join(base, "data", "processed", "life_standard.csv.gz"), keep_default_na=False, low_memory=False)
        x = x[(x.period_type == "annual") & x.measure.isin(MEASURES)]
        seg = ["non_life" if l.startswith("nl_") else l if l == "medical_aid" else "all" if l == "all_classes" else "" if l.startswith("re_") else "life" for l in x.line]
        d = pd.DataFrame(dict(segment=seg, company_id=x.company_id, name=x.display_name, line=x.line, measure=x.measure, year=x.year.astype(int), v=pd.to_numeric(x.value_local)))
        d = d[d.segment != ""]
        with open(os.path.join(base, "config", "fx_usd.csv"), encoding="utf-8") as f:
            fx = {int(r["year"]): (float(r["lcu_per_usd"]), r["source"].replace("World Bank PA.NUS.FCRF, period average", "World Bank PA.NUS.FCRF").replace("World Bank PA.NUS.FCRF", "World Bank, period average")) for r in csv.DictReader(f)}
        for (i, y), f in FACTS.items():
            if i == cfg["iso3"]:
                if "lcu_per_usd" in f:
                    fx.setdefault(y, (f["lcu_per_usd"], "World Bank, period average"))
                elif "lcu_implied" in f:
                    fx.setdefault(y, (round(f["lcu_implied"], 4), f"{y}: implied by the World Bank's GDP in both currencies"))
        page = os.path.join(ROOT, "site", "data", f"{code or 'explorer'}.json")
        lab = json.load(open(page, encoding="utf-8"))["line_labels"]
        out.append((code, cfg, d, fx, lab))
    return out


def currency(cfg, y):
    if cfg["iso3"] == "ZWE":
        return "US$" if y <= 2018 else "ZW$" if y <= 2023 else "ZiG"
    return cfg["currency"]


def num(x):
    return None if x is None or pd.isna(x) else round(float(x) / 1e6, 4)


def events(base, y, p):
    """Renames, mergers and exits between the two years, from the repository's own list."""
    if base is None:  # Uganda keeps no event table
        return ["August 2025: Sanlam General and Jubilee Allianz General merged into SanlamAllianz General. Its 2024 figure adds up the two.", "2025: AAR moved from the health maintenance organisations to the non-life insurers."] if y == 2025 else []
    out = []
    f = os.path.join(base, "reference", "corporate_events.csv")
    if os.path.exists(f) and p:
        for r in csv.DictReader(open(f, encoding="utf-8")):
            when = next((v for k, v in r.items() if k and ("date" in k or k == "year")), "")
            what = next((v for k, v in r.items() if k and k in ("description", "note", "notes", "event", "detail", "details", "what")), "")
            if when[:4].isdigit() and p <= int(when[:4]) <= y and what:
                out.append(f"{when}: {what}")
    f = os.path.join(base, "reference", "profile_notes.csv")  # year,note: figures to read with care
    if os.path.exists(f):
        out += [r["note"] for r in csv.DictReader(open(f, encoding="utf-8")) if r["year"] == str(y)]
    return sorted(set(out))


def pair(cfg, V, names, order, lab, y, p):
    """One page: year y against year p."""
    out = []
    zone, partial = cfg.get("member_states"), cfg.get("partial_insurers")
    detail = set(cfg.get("detail_lines", [])) | {l for l, x in lab.items() if isinstance(l, str) and x.lower().startswith("of which")}
    all_only = not any(c != "_market" and s in ("life", "non_life") for (s, c, l, m, yy) in V if yy == y)
    for s, label in SEGS:
        t = TOTAL[s]
        cos = sorted({c for (g, c, l, m, yy) in V if g == s and c != "_market" and l == t and yy in (y, p)})

        def tot(m, yy):
            v = V.get((s, "_market", t, m, yy))
            if v is None and cos and not partial:
                w = [V[s, c, t, m, yy] for c in cos if (s, c, t, m, yy) in V]
                v = sum(w) if w else None
            return v

        def line(l, m, yy):
            v = V.get((s, "_market", l, m, yy))
            if v is None and not partial:
                w = [V[s, c, l, m, yy] for c in {k[1] for k in V if k[0] == s} - {"_market"} if (s, c, l, m, yy) in V]
                v = sum(w) if w else None
            return v

        if s == "all" and any(x["total"][0] for x in out) and not (all_only and cos):  # already covered by life and non-life
            continue
        lines = [l for l in order if l != t and l not in detail and any((g, l) == (s, ll) for (g, c, ll, m, yy) in V if yy == y)]
        both = [m for m in MEASURES if tot(m, y) and p and tot(m, p)]
        split = [m for m in both if any(line(l, m, y) for l in lines)]
        m1 = (split or both or [m for m in MEASURES if tot(m, y)] or [None])[0]
        if not m1 and not cos:
            continue
        m0 = m1 if p and m1 and tot(m1, p) else next((m for m in MEASURES if p and tot(m, p)), None)
        a, b = (tot(m1, y) if m1 else None), (tot(m0, p) if m0 else None)
        rows = [[lab.get((s, l), lab.get(l, l)), num(line(l, m1, y)), num(line(l, m0, p)) if m0 else None] for l in lines] if m1 else []
        rows = [r for r in rows if r[1] or r[2]]
        if not any(r[1] for r in rows):  # no split for the year itself
            rows = []
        for k, whole in ((1, a), (2, b)):  # what the printed classes do not explain
            got = [r[k] for r in rows if r[k] is not None]
            if got and whole and abs(num(whole) - sum(got)) > 0.005 * num(whole):
                x = round(num(whole) - sum(got), 4)
                n_ = "Not split by class" if x > 0 else "Difference from the printed total"
                other = next((r for r in rows if r[0] == n_), None) or rows.append([n_, None, None]) or rows[-1]
                other[k] = x
        rows.sort(key=lambda r: (r[0] in ("Not split by class", "Difference from the printed total"), -(r[1] or 0)))
        # insurers: one basis for an insurer's two years; premium first, unless only revenue covers both
        n = {m: sum((s, c, t, m, y) in V for c in cos) for m in MEASURES}
        ins = []
        for c in cos:
            two = [m for m in MEASURES if (s, c, t, m, y) in V and (s, c, t, m, p) in V]
            m = two[0] if two else next((m for m in sorted(MEASURES, key=lambda m: -n[m]) if (s, c, t, m, y) in V), None)
            q = m if two else next((x for x in ([m] if m else []) + MEASURES if (s, c, t, x, p) in V), None)
            va, vb = (V[s, c, t, m, y] if m else None), (V[s, c, t, q, p] if q else None)
            whole = tot(m, y) if m else None
            if m == IR and whole is None and not partial:
                whole = None
            ins.append([names[c], num(va), num(vb), round(va / whole, 6) if va is not None and whole else None, m or q, q or m, c == cfg.get("highlight_company") or "sanlam" in c])
        ins.sort(key=lambda r: (-(r[1] or -1), -(r[2] or 0)))
        rest = None  # the market less the insurers listed, where both are on one basis
        if ins and tot(ins[0][4], y) and all(r[4] == ins[0][4] for r in ins if r[1] is not None):
            m = ins[0][4]
            x1 = num(tot(m, y)) - sum(r[1] or 0 for r in ins)
            x0 = num(tot(m, p)) - sum(r[2] or 0 for r in ins) if p and tot(m, p) and all(r[5] == m for r in ins if r[2] is not None) else None
            if any(r[1] is not None for r in ins) and (x1 > 0.005 * num(tot(m, y)) or (x0 or 0) > 0.005 * num(tot(m, p) or 1)):
                rest = [max(round(x1, 4), 0), None if x0 is None else max(round(x0, 4), 0), max(x1, 0) / num(tot(m, y))]
        gone = {}
        for (g, c, l, m, yy) in V:
            if g == s and c != "_market" and c not in cos and l == t and y - 5 <= yy < y:
                gone[c] = max(gone.get(c, 0), yy)
        over = sum(r[3] or 0 for r in ins)
        head = next((tot(m, y) for m in MEASURES if tot(m, y)), None)
        out.append(dict(key=s, label=label, premium=num(head), basis=m1, basis_prev=m0, total=[num(a), num(b)], lines=rows, insurers=ins, rest=rest, over=round(over, 3) if over > 1.02 else None, ids=[c for c in cos if any((s, c, t, m, y) in V for m in MEASURES)], count=sum(r[1] is not None for r in ins),
                        gone=[[names[c], yy] for c, yy in sorted(gone.items(), key=lambda z: (-z[1], names[z[0]]))]))
        if zone:
            for r in out[-1]["insurers"]:
                r[6] = False
    return out


def indicators(cfg, y, segs, fx, members):
    isos = members or [cfg["iso3"]]
    f = {}
    for m in ("area_km2", "population", "gdp_usd", "gdp_local", "gdp_growth_pct", "inflation_pct"):
        if m == "area_km2":
            v = [next((FACTS[i, yy][m] for yy in range(2025, 2000, -1) if m in FACTS.get((i, yy), {})), None) for i in isos]
        else:
            v = [FACTS.get((i, y), {}).get(m) for i in isos]
        if None not in v and (len(v) == 1 or not m.endswith("pct")):
            f[m] = sum(v)
    prem = sum(s["premium"] for s in segs if s["premium"] and (s["key"] != "all" or not any(x["premium"] for x in segs if x["key"] != "all"))) * 1e6
    if prem and y in fx:
        usd = prem / fx[y][0]
        f["premium_usd"] = usd
        if "population" in f:
            f["density_usd"] = usd / f["population"]
        if cfg["iso3"] == "ZWE":  # the World Bank's local-currency GDP mixes currencies
            f["penetration_pct"] = 100 * usd / f["gdp_usd"] if "gdp_usd" in f else None
        elif "gdp_local" in f:
            f["penetration_pct"] = 100 * prem / f["gdp_local"]
    return {k: float("%.6g" % v) for k, v in f.items() if v is not None}


def build(code, cfg, d, fx, lab):
    base = None if os.path.exists(os.path.join(ROOT, "src", "ugins")) else os.path.join(ROOT, "countries", code) if code else ROOT
    d = d[d.v.notna()]
    V = d.groupby(["segment", "company_id", "line", "measure", "year"]).v.first().to_dict()
    names = d.drop_duplicates("company_id", keep="last").set_index("company_id").name.to_dict()
    order = [l for l in lab if isinstance(l, str) and l in set(d.line)] + sorted(set(d.line) - set(lab))
    years = sorted({k[4] for k in V if k[2] == TOTAL[k[0]]})
    pages = {}
    for y in years:
        p = max([x for x in years if x < y], default=None)
        segs = pair(cfg, V, names, order, lab, y, p)
        if not segs or y not in fx:
            continue
        members = None
        if cfg.get("member_states"):
            have = {k[1].split("_")[0].upper() for k in V if k[4] == y and k[1] != "_market"}
            members = sorted(have)
        pages[y] = dict(prev=p, cur=[currency(cfg, y), currency(cfg, p) if p else ""], fx=[fx[y][0], fx[p][0] if p in fx else None], fx_source=sorted({fx[y][1]} | ({fx[p][1]} if p in fx else set())), facts=indicators(cfg, y, segs, fx, members), members=len(members or []), insurers=len(members) if members else len({c for s in segs for c in s["ids"]}), events=events(base, y, p), segments=segs)
        for s in segs:
            del s["ids"]
    return dict(country=cfg["name"], zone=bool(cfg.get("member_states")), regulator=cfg["regulator"], regulator_url=cfg.get("regulator_url", ""), source=cfg.get("source_label") or f"{cfg['regulator']}'s published statistics", years=pages)


# ---------- text page ----------
def f1(x):
    return "–" if x is None else f"{x:,.1f}" if abs(x) >= 0.1 or x == 0 else f"{x:,.2f}"


def f0(x, d=None):
    if x is None:
        return "–"
    return f"{x:,.{d if d is not None else 0 if abs(x) >= 100 else 1 if abs(x) >= 1 else 2}f}"


def grow(a, b, ok=True):
    return "–" if not ok or a is None or not b or b < 0 else f"{(a / b - 1) * 100:+.1f}%"


def cols(a, b, pg):
    fa, fb = pg["fx"]
    ua, ub = (a / fa if a is not None else None), (b / fb if b is not None and fb else None)
    return ua, ub


def markdown(P, link):
    y = max(P["years"])
    pg = P["years"][y]
    p, f = pg["prev"], pg["facts"]
    who = "Country" if P["zone"] else "Insurer"
    L = [f"# {P['country'][0].upper() + P['country'][1:]}: insurance market profile, {y}", "", f"Built from {P['source']}. Every other year, with the same tables, is on the explorer's **{'Zone' if P['zone'] else 'Country'} profile** page: {link}", "", "## Main indicators", "", "| | " + str(y) + " |", "|---|---|"]
    for k, lab, fmt in (("area_km2", "Surface area", "{:,.0f} km²"), ("population", "Population", "{:,.0f}"), ("gdp_usd", "GDP", None), ("gdp_growth_pct", "GDP growth", "{:.1f}%"), ("inflation_pct", "Inflation", "{:.1f}%"), ("premium_usd", "Insurance premium", None), ("penetration_pct", "Penetration (premium ÷ GDP)", "{:.2f}%"), ("density_usd", "Density (premium per person)", "US$ {:,.2f}")):
        if k in f:
            L.append(f"| {lab} | {fmt.format(f[k]) if fmt else ('US$ %.1f billion' % (f[k] / 1e9) if f[k] >= 1e9 else 'US$ %.1f million' % (f[k] / 1e6))} |")
        if k == "gdp_usd" and k in f and "population" in f:
            L.append(f"| GDP per person | US$ {f['gdp_usd'] / f['population']:,.0f} |")
    L += ["", "## Market structure", "", "| | |", "|---|---|"] + [f"| {s['label']}{'' if s['key'] in ('hmo', 'medical_aid') else ' countries' if P['zone'] else ' insurers'} with {y} figures | {s['count'] or 'not published by insurer'} |" for s in pg["segments"]] + ([f"| Insurers in all, counting those in both once | {pg["insurers"]} |"] if pg["insurers"] < sum(s["count"] for s in pg["segments"]) and not P["zone"] else []) + [f"| Supervisory authority | [{P['regulator']}]({P['regulator_url']}) |"]
    c1, c0 = pg["cur"]
    same = c1 == c0

    def table(title, rows, total, share):
        L.extend(["", f"### {title}", "", f"| {'Class' if share == 'class' else who} | {y} {c1} m | {y} US$ m | {p} {c0} m | {p} US$ m | Growth, local | Growth, US$ | Share {y} |", "|---|---:|---:|---:|---:|---:|---:|---:|"])
        for r in rows + ([["**Total**"] + total] if total else []):
            a, b = r[1], r[2]
            ua, ub = cols(a, b, pg)
            ok = (len(r) < 6 or r[4] == r[5]) and not r[0].startswith(("*Rest", "Not split", "Difference"))
            if r[0] == "**Total**" and not total[2]:
                ok = False
            s = (a / total[0] if a is not None and total and total[0] else None) if share == "class" or r[0] == "**Total**" else r[3]
            L.append(f"| {r[0]} | {f0(a)} | {f1(ua)} | {f0(b)} | {f1(ub)} | {grow(a, b, ok and same)} | {grow(ua, ub, ok)} | {'–' if s is None else f'{s * 100:.1f}%'} |")

    L += ["", f"## Premium by class, {y} and {p}"]
    for s in pg["segments"]:
        table(f"{s['label']} ({BASIS[s['basis']] if s['basis'] else 'no market total'})", s["lines"], s["total"] + [s["basis"] == s["basis_prev"]], "class")
        if any(r[0] == "Not split by class" and s["total"][0] and (r[1] or 0) > 0.05 * s["total"][0] for r in s["lines"]):
            L.append(f"\nPart of the {y} premium is not split by class, so class figures and their growth are too low.")
        if not s["lines"] and s["key"] != "medical_aid":
            L.append(f"\nNo split by class is published for {y}.")
        if s["basis"] != s["basis_prev"] and s["basis_prev"]:
            L.append(f"\n{p} is {BASIS[s['basis_prev']]}, so growth is not shown.")
    L += ["", f"## {'Countries' if P['zone'] else 'Insurers'} and their premium, {y} and {p}"]
    any_ = False
    for s in pg["segments"]:
        if not s["insurers"]:
            continue
        any_ = True
        ms = {r[4] for r in s["insurers"]}
        main = max(ms, key=lambda m: sum(r[4] == m for r in s["insurers"]))
        rows = [[r[0] + ("" if r[4] == main else " ‡")] + r[1:] for r in s["insurers"]]
        if s["rest"]:
            rows.append(["*Rest of the market, no figures by insurer*", s["rest"][0], s["rest"][1], s["rest"][2], main, main])
        table(f"{s['label']}, by {'country' if P['zone'] else 'insurer'} ({BASIS[main]})", rows, None, "ins")
        if all(r[3] is None for r in s["insurers"] if r[1] is not None and r[4] == main):
            L.append(f"\nNo shares: the market total is not published as {BASIS[main]}.")
        if s["over"]:
            L.append(f"\nThe figures add up to {s['over'] * 100:.0f}% of the published market total, so the shares are a little too high.")
        if len(ms) > 1:
            L.append(f"\n‡ {BASIS[(ms - {main}).pop()].capitalize()}.")
        if any(r[4] != r[5] for r in s["insurers"]):
            L.append("\nGrowth is left out where the two years are on different bases.")
        if s["gone"]:
            L.append(f"\nAlso in the data, without figures for {p} or {y}: " + "; ".join(f"{n} (last {yy})" for n, yy in s["gone"]) + ".")
    if not any_:
        L += ["", f"{P['regulator']} does not publish figures by insurer."]
    if pg["events"]:
        L += ["", f"## Changes in the market, {p} to {y}", ""] + [f"- {e}" for e in pg["events"]]
    L += ["", "## Notes", "", f"- Exchange rate: US$ 1 = {pg['fx'][0]:,.2f} {c1} in {y}" + (f" and {pg['fx'][1]:,.2f} {c0} in {p}" if pg["fx"][1] else "") + f" ({'; '.join(pg['fx_source'])}).", "- Country facts: World Bank World Development Indicators (December 2026), for the same year as the premium.",
          f"- Penetration and density use the premium shown here ({' + '.join(s['label'].lower() for s in pg['segments'])}): gross written premium where it is published, otherwise insurance revenue.", "- An insurer is listed when it has figures for either year. This is not the regulator's register of licensed companies.", "- See the README for sources, renamed insurers and known gaps.", ""]
    return "\n".join(L)


def main():
    link = ""
    for l in open(os.path.join(ROOT, "README.md"), encoding="utf-8"):
        if "claude.ai/" in l and not link:
            link = "https://claude.ai/" + l.split("claude.ai/")[1].split()[0].split(")")[0].rstrip(".,>*")
    rows, index = [], []
    for code, cfg, d, fx, lab in load():
        P = build(code, cfg, d, fx, lab)
        json.dump(P, open(os.path.join(ROOT, "site", "data", f"profile{'_' + code if code else ''}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        md = markdown(P, link)
        if code:
            os.makedirs(os.path.join(ROOT, "profiles"), exist_ok=True)
            open(os.path.join(ROOT, "profiles", f"{code}.md"), "w", encoding="utf-8").write(md)
            index.append((code, P))
        else:
            open(os.path.join(ROOT, "COUNTRY_PROFILE.md"), "w", encoding="utf-8").write(md)
        for y, pg in P["years"].items():
            for s in pg["segments"]:
                for kind, rr in (("class", s["lines"]), ("total", [["Total"] + s["total"]]), ("country" if P["zone"] else "insurer", s["insurers"])):
                    for r in rr:
                        if r[1] is not None:
                            rows.append([P["country"], y, s["label"], kind, r[0], r[4] if len(r) > 5 else s["basis"], pg["cur"][0], r[1], round(r[1] / pg["fx"][0], 4), pg["fx"][0], r[3] if len(r) > 5 else ""])
        y = max(P["years"])
        print(P["country"], y, "vs", P["years"][y]["prev"], [(s["label"], s["total"], s["count"]) for s in P["years"][y]["segments"]], {k: P["years"][y]["facts"].get(k) for k in ("penetration_pct", "density_usd")})
    if index:
        T = ["# Country profiles", "", "| Country | Latest year | Premium, US$ m | Penetration | Density, US$ |", "|---|---|---:|---:|---:|"]
        for code, P in sorted(index, key=lambda x: (not x[1]["zone"], x[1]["country"])):
            y = max(P["years"])
            f = P["years"][y]["facts"]
            T.append(f"| [{P['country'][0].upper() + P['country'][1:]}]({code}.md) | {y} | {f['premium_usd'] / 1e6:,.1f} | {f.get('penetration_pct', 0):.2f}% | {f.get('density_usd', 0):,.2f} |")
        open(os.path.join(ROOT, "profiles", "README.md"), "w", encoding="utf-8").write("\n".join(T) + "\n")
    with open(os.path.join(ROOT, "data", "processed", "country_profile.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["country", "year", "segment", "row_type", "name", "basis", "currency", "local_m", "usd_m", "lcu_per_usd", "market_share"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
