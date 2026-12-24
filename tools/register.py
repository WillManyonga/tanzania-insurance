"""Registered companies by year: insurers, reinsurers, brokers and the other licensed firms.
Reads reference/register.csv (one row per company, year and type), reference/register_counts.csv (the numbers the regulator prints) and
reference/register_aliases.csv (renames), adds the insurers that reported figures for years without a published list, and writes
site/data/register*.json (the explorer's Registered companies page) and data/processed/register.csv.
Individual agents are kept as numbers only.  Run after the main build: python tools/register.py"""
import csv
import difflib
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TYPES = [  # key, label, group: companies are followed from year to year within a group
    ("general", "General (non-life) insurers", "insurers"), ("life", "Life insurers", "insurers"), ("composite", "Composite insurers (life and non-life)", "insurers"),
    ("insurer", "Insurers, class not stated", "insurers"), ("health", "Health insurers", "insurers"), ("takaful", "Takaful insurers", "insurers"),
    ("microinsurer", "Microinsurers", "micro"), ("funeral", "Funeral insurers", "insurers"), ("captive", "Captive insurers", "insurers"), ("mutual", "Mutual insurers", "insurers"),
    ("public_scheme", "Public medical schemes", "insurers"), ("consortium", "Insurance consortia", "insurers"), ("other", "Other registered entities", "insurers"),
    ("hmo", "Health maintenance organisations", "hmo"), ("medical_aid", "Medical aid funds", "medical_aid"),
    ("reinsurer", "Reinsurers", "reinsurers"), ("contact_office", "Reinsurers' contact offices", "contact_office"),
    ("broker", "Insurance brokers", "brokers"), ("broker_re", "Insurance and reinsurance brokers", "brokers"), ("reinsurance_broker", "Reinsurance brokers", "reinsurance_brokers"),
    ("mip", "Medical insurance providers", "mip"), ("intermediary", "Brokers and loss adjusters, not split", "brokers"), ("bancassurance", "Bancassurance agents (banks)", "bancassurance"), ("agent_company", "Agents that are companies", "agent_company"),
    ("uma", "Underwriting management agencies", "uma"), ("aggregator", "Web aggregators", "aggregator"), ("digital_platform", "Digital platforms", "digital"),
    ("loss_adjuster", "Loss adjusters and assessors", "adjusters"), ("claims_agent", "Claims agents", "claims"), ("motor_assessor", "Motor assessors", "motor_assessors"), ("surveyor", "Insurance surveyors", "surveyors"), ("risk_surveyor", "Risk surveyors", "surveyors"), ("risk_manager", "Risk managers", "risk_managers"),
    ("investigator", "Investigators", "investigators"), ("actuarial_firm", "Actuarial firms", "actuaries"),
    ("multiple_agent", "Multiple agents", "agents"), ("corporate_agent", "Corporate agents", "agents"), ("agency", "Insurance agencies", "agents"), ("agent", "Agents", "agents"), ("individual_agent", "Individual agents", "agents")]
GROUP = {k: g for k, _, g in TYPES}
ORDER = {k: i for i, (k, _, _) in enumerate(TYPES)}
GENERIC = set("""insurance assurance assurances insurances reinsurance re company companies co limited ltd plc pty pvt private proprietary inc corporation corp corporate sa sarl lda and of the for de do da des du et la le mw gh zm bw rw ug zw tz
 uganda tanzania zambia botswana malawi rwanda ghana zimbabwe nigeria angola angolana general short term nonlife non life seguros seguradora business formerly smc services service brokers broker brokerage broking insurers insurer iard iardt vie cote ivoire ci
 loss adjusters adjustors adjuster adjustor assessors assessor assesors adjusting risk consultants consultant consultancy management group east africa african bank banking consulting consults consult advisory advisors solutions associates""".split())
WEAK = GENERIC - set("reinsurance re brokers broker risk management consultants consultancy group services bank africa african east solutions".split())


def read(name):
    p = os.path.join(ROOT, "reference", name)
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def words(n):
    n = n.lower().replace("&", " and ").replace("’", "'").replace("d'", " ").replace("l'", " ")
    n = "".join({"é": "e", "è": "e", "ê": "e", "ç": "c", "ã": "a", "á": "a", "â": "a", "í": "i", "ó": "o", "ô": "o", "ú": "u", "à": "a"}.get(c, c) for c in n)
    n = re.sub(r"\bt/a\b", " ", re.sub(r"\bre-\s?ins", "reins", re.sub(r"\(\d{4}\)", " ", n)))
    n = re.sub(r"\((t|u|z|k|g|ea|e\.a\.?|tz|smc)\)", " ", n)
    n = re.sub(r"\b([a-z])\.\s?(?=[a-z]\b)", r"\1", n)
    return [w for w in re.split(r"[^a-z0-9']+", n.replace("'", "")) if w]


def core(n, stop=GENERIC):
    w = words(n)
    return "".join(x for x in w if x not in stop) or "".join(w)


def is_life(t, n):
    return t == "life" or (t in ("insurer", "takaful") and bool(re.search(r"\b(life|vie)\b", n, re.I)))


class Known:
    """The companies of the explorer, with the older names given in brackets."""

    def __init__(self, names):  # {(segment, display name)}
        self.k = {"life": {}, "non_life": {}}
        for seg, disp in names:
            main = re.sub(r"\s*\(.*\)", "", disp)
            old = [x for m in re.findall(r"\(([^)]*)\)", disp) for x in re.split(r",|;| and |/", re.sub(r"formerly|to \d{4}|from \d{4}|ex-?\b", "", m)) if len(x.strip()) > 2]
            for i, x in enumerate([main] + old):
                c = core(x)
                if len(c) > 1 and (i == 0 or c not in self.k[seg]):
                    self.k[seg][c] = disp

    def find(self, seg, name):
        d, c = self.k[seg], core(name)
        if c in d:
            return d[c]
        m = difflib.get_close_matches(c, d, 1, 0.88) if len(c) > 4 else []
        return d[m[0]] if m else None


FILL_LABEL = "Filled in: on the last list before this year and on the first list after it"


def fill_gaps(rows, longest):
    """For a year with no published list of a type of company, add the companies found on both the nearest earlier list and the nearest later
    list (basis "filled", shown with an asterisk). Only gaps of up to `longest` years in a row are filled. A company that already reported
    figures for the year is kept as it is. Insurers of all classes are treated together, so a change of class does not hide a company."""
    fam = lambda t: "insurers" if t in ("general", "life", "composite", "insurer") else t
    lists, there = {}, {}
    for r in rows:
        f, y = fam(r["type"]), r["year"]
        there.setdefault((f, y), set()).add(r["entity"])
        if r["basis"] in ("register", "filings"):
            lists.setdefault(f, {}).setdefault(y, {}).setdefault(r["entity"], r)
    every, added = range(min(r["year"] for r in rows), max(r["year"] for r in rows) + 1), []
    for f, by in lists.items():
        for y in every:
            if y in by:
                continue
            a, b = max((v for v in by if v < y), default=None), min((v for v in by if v > y), default=None)
            if a is None or b is None or b - a - 1 > longest:
                continue
            for e in sorted(set(by[a]) & set(by[b]) - there.get((f, y), set())):
                added.append(dict(by[a][e], year=y, as_at="", basis="filled", source=f"{FILL_LABEL} (lists for {a} and {b})", url=""))
    return added


def fill_reported(rows, returned, label, url):
    """An insurer that is missing from a year's published list, is in the data both before and after, and reported figures for that year
    (for example a life business the list shows only under its parent company) is added too, with the same mark."""
    years, one = {}, {}
    for r in rows:
        if r["explorer"] and GROUP[r["type"]] == "insurers":
            years.setdefault(r["explorer"], set()).add(r["year"])
            if r["explorer"] not in one or r["year"] < one[r["explorer"]]["year"]:
                one[r["explorer"]] = r
    return [dict(one[n], year=y, as_at="", basis="filled", source=f"Filled in: not on the published list, but it reported figures for the year and is in the data before and after ({label})", url=url)
            for y, lst in returned.items() for _, n in lst if n in years and y not in years[n] and min(years[n]) < y < max(years[n])]


def build(code, iso, rows, counts, aliases, profile, out, members=None, fill=0):
    extra = set((profile or {}).get("generic_words", []))   # words that do not tell this market's companies apart
    GENERIC.update(extra), WEAK.update(extra)
    aliases = [(re.compile(a["pattern"], re.I), a["segment"], a["entity"]) for a in aliases if a["iso3"] in ("", iso)]
    seg_of = {"life": "life"}
    names, returned = set(), {}
    for y, g in (profile or {}).get("years", {}).items():
        by = {}
        for s in g["segments"]:
            if s["key"] == "medical_aid" or profile.get("zone"):
                continue
            for i in s["insurers"]:
                if i[1] is None:
                    continue
                by.setdefault(re.sub(r" \((life|general) business\)", "", i[0]), set()).add(s["key"])
                names.add(("life" if s["key"] == "life" else "non_life", i[0]))
        for n, ks in by.items():
            t = "composite" if {"life", "non_life"} <= ks else {"life": "life", "non_life": "general", "all": "insurer", "hmo": "hmo", "micro": "microinsurer"}[sorted(ks)[0]]
            returned.setdefault(int(y), []).append((t, n))
    known = Known(names)
    src, rec = [], []

    def source(label, url):
        if (label, url) not in src:
            src.append((label, url))
        return src.index((label, url))

    kind = lambda t: "main" if t in ("general", "life", "composite", "insurer") else t
    have = {(int(r["year"]), kind(r["type"])) for r in rows}
    allrows = [dict(r, year=int(r["year"])) for r in rows]
    rs = f"Insurers with figures for the year in {profile['source']}" if profile else ""
    for y, lst in returned.items():
        for t, n in lst:
            if (y, kind(t)) not in have:
                allrows.append(dict(year=y, as_at="", type=t, name=n, basis="returns", source=rs, url=profile["regulator_url"]))
    # the same company under slightly different names gets one key; two companies that differ only in a common word keep the longer key
    for r in allrows:
        t, n, g = r["type"], r["name"], GROUP[r["type"]]
        r["seg"] = seg = "life" if g == "insurers" and is_life(t, n) else "non_life"
        ent = next((e for p, s, e in aliases if s in ("", seg, g) and p.search(n)), None)
        shown = None
        if g in ("insurers", "micro", "hmo") and names:
            shown = n if r["basis"] == "returns" and n in {d for _, d in names} else ent if ent and (seg, ent) in names else known.find(seg, ent or n) or (known.find("life", ent or n) if t in ("composite", "insurer") else None)
        shown = r.get("explorer_name") or shown
        r["explorer"], r["label"] = shown or "", ent or (None if t == "composite" and r.get("explorer_name") else shown) or n
        r["short"], r["long"] = core(r["label"]), core(r["label"], WEAK)
        r["book"] = g + ("|life" if seg == "life" else "")
    where = {}
    for r in allrows:
        where.setdefault((r["book"], r["year"], r["short"]), set()).add(r["long"])
    vague = {(b, c) for (b, _, c), v in where.items() if len(v) > 1 or len(c) < 2}
    books = {}
    for r in sorted(allrows, key=lambda r: (r["basis"] == "returns", -r["year"])):
        c = r["long"] if (r["book"], r["short"]) in vague else r["short"]
        book = books.setdefault(r["book"], {})
        if c not in book:
            m = [x for x in difflib.get_close_matches(c, book, 3, 0.88) if x[:3] == c[:3]] if len(c) > 6 and not re.search(r"\d", c) else []
            book[c] = book[m[0]] if m else c
        r["entity"] = ("L:" if r["seg"] == "life" else "") + book[c]
    if fill:
        allrows += fill_reported(allrows, returned, rs, profile["regulator_url"])
        allrows += fill_gaps(allrows, fill)
    seen, keep = set(), []
    for r in sorted(allrows, key=lambda r: (r["year"], ORDER[r["type"]], r["name"].lower())):
        k = (r["year"], r["type"], r["entity"])
        if k in seen:
            continue
        seen.add(k)
        keep.append(r)
        rec.append([r["year"], r["type"], r["name"], r["entity"], r["explorer"] or None, {"register": 0, "filings": 0, "returns": 1, "licence_date": 2, "filled": 3}[r["basis"]], source(r["source"], r["url"])] + ([r["classes"]] if r.get("classes") else []))
    cnt = [[int(c["year"]), c["type"], int(c["count"]), source(c["source"], c["url"])] for c in counts]
    used = {r[1] for r in rec} | {c[1] for c in cnt}
    J = dict(country=profile["country"] if profile else code, regulator=profile["regulator"] if profile else "", zone=bool(profile and profile.get("zone")), types=[[k, l, g] for k, l, g in TYPES if k in used], sources=src, rows=rec, counts=cnt)
    if members:
        J["members"] = members
    if profile and profile.get("classes_note"):
        J["classes"] = profile["classes_note"]
    with open(out, "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False, separators=(",", ":"))
    return [dict(iso3=iso, year=r["year"], as_at=r["as_at"], type=r["type"], name=r["name"], entity=r["entity"], explorer_name=r["explorer"], basis=r["basis"], source=r["source"], url=r["url"]) for r in keep]


def main():
    rows, counts, aliases = read("register.csv"), read("register_counts.csv"), read("register_aliases.csv")
    out, table = os.path.join(ROOT, "site", "data"), []
    options = {r["option"]: r["value"] for r in read("register_options.csv")}
    zone = os.path.join(out, "countries.json")
    if os.path.exists(zone):
        members = json.load(open(zone, encoding="utf-8"))
        names = {c.upper(): n for c, n in members}
        for code, _ in members:
            iso = code.upper()
            prof = json.load(open(os.path.join(out, f"profile_{code}.json"), encoding="utf-8"))
            table += build(code, iso, [r for r in rows if r["iso3"] == iso], [c for c in counts if c["iso3"] == iso], aliases, prof, os.path.join(out, f"register_{code}.json"),
                           [[names[c["iso3"]], int(c["year"]), c["type"], int(c["count"])] for c in counts if c["iso3"] != iso and c["type"] in ("general", "life", "reinsurer")] if code == "zone" else None)
    else:
        iso = rows[0]["iso3"] if rows else counts[0]["iso3"]
        own = os.path.join(ROOT, "reference", "register_profile.json")
        prof = json.load(open(own if os.path.exists(own) else os.path.join(out, "profile.json"), encoding="utf-8"))
        table = build("", iso, rows, counts, aliases, prof, os.path.join(out, "register.json"), fill=int(options.get("fill_gaps_up_to_years", 0)))
    with open(os.path.join(ROOT, "data", "processed", "register.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(table[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    print(f"register: {len(table)} rows, {len({(r['iso3'], r['year']) for r in table})} country years, {len(counts)} printed counts")


if __name__ == "__main__":
    main()
