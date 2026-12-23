"""Settle the two OCR readings of each cell with the table's own arithmetic, and write layout text.

  python tools/ocr_resolve.py reference/ocr_tables.csv <work folder>

A cell is accepted when both engines read the same number. Where they differ, the reading that makes the row or column
add up is taken. reference/ocr_corrections.csv holds the cells settled by eye against the page image (year, page, part,
row label, column, value, why). Every remaining imbalance is listed in validation/ocr_checks.csv.
"""
import csv
import itertools
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
CLASSES = {"Fire", "Engineering", "Motor", "Accident", "Marine", "Miscel", "Aviation", "Health", "Oil & Gas", "Other Gen.",
           "Individual Life", "Group Life", "Other life", "Other Life", "Pension Fund Admin.", "Retirement Annuity Fund"}


def value(t, decimals):
    t = t.strip().replace("\n", "")
    if not t or "%" in t:
        return None
    if re.fullmatch(r"-+", t):
        return 0.0
    neg = t.startswith(("(", "-")) or t.endswith(")")
    d = re.sub(r"[^\d.,]", "", t)
    if not re.search(r"\d", d) or len(re.sub(r"\D", "", d)) < len(re.sub(r"[\s().,\-]", "", t)):
        return None
    m = re.fullmatch(r"([\d.,]*?)[.,](\d)", d) if decimals else None
    v = float(re.sub(r"\D", "", m.group(1)) or 0) + int(m.group(2)) / 10 if m else float(re.sub(r"\D", "", d))
    return -v if neg else v


def main():
    spec, work = sys.argv[1:3]
    cp = os.path.join(ROOT, "reference", "ocr_corrections.csv")
    corr = {}
    if os.path.exists(cp):
        for r in csv.DictReader(open(cp, encoding="utf-8")):
            corr[(r["year"], r["page"], r["part"], r["row"], r["column"])] = r["value"]
    log, stats = [], dict(cells=0, agree=0, arithmetic=0, eye=0, open=0)
    tables = {}
    for s in csv.DictReader(open(spec, encoding="utf-8")):
        key = f"{s['year']}_p{int(s['page']):03d}{s['part']}"
        if s["year"] == "2007" or not os.path.exists(os.path.join(work, key + ".csv")):
            continue
        rows = list(csv.reader(open(os.path.join(work, key + ".csv"), encoding="utf-8")))
        heads = s["heads"].split("|")
        body = []
        for r in rows[1:]:
            lab = re.sub(r"^.*?\(?in short form\)?|^.*?\b\d{1,2}[.,]? *(?=[A-Z][a-z])", "", r[0])
            lab = re.sub(r"^\W*(?:(?:[a-z]{1,3}|PC)\W+)*(?=[A-Z])", "", lab).strip(" |_.")
            c = [[value(x, False) for x in (cell + "\t").split("\t")[:2]] for cell in r[3:]]
            nums = sum(1 for x in c if any(v is not None for v in x))
            if not re.search(r"[A-Za-z]{2}", lab) or nums < 0.6 * sum(h != "%" for h in heads) or re.search(r"TABLE|TZS|Business", lab):
                if nums >= 5:
                    log.append((key, "row skipped", r[0], nums))
                continue
            lab = corr.get((s["year"], s["page"], s["part"], lab, "label"), lab)
            body.append([lab, c])
        tables[key] = (s, heads, body)
    for key, (s, heads, body) in tables.items():
        for lab, c in body:
            for k, h in enumerate(heads):
                if h == "%":
                    continue
                stats["cells"] += 1
                fix = corr.get((s["year"], s["page"], s["part"], lab, h))
                if fix is not None:
                    c[k] = [float(fix)] * 2
                    stats["eye"] += 1
                elif c[k][0] is not None and c[k][0] == c[k][1]:
                    stats["agree"] += 1
                else:
                    c[k] = sorted({v for v in c[k] if v is not None}, key=abs) or [None]
                    c[k].append("?")
    # settle by row sums (classes = total) and the identities of the income statement
    for key, (s, heads, body) in tables.items():
        cls = [k for k, h in enumerate(heads) if h in CLASSES]
        tot = next((k for k, h in enumerate(heads) if h == f"{s['year']} Total"), None)
        for lab, c in body:
            if not cls or tot is None:
                continue
            opts = [[v for v in c[k] if v != "?"] for k in cls + [tot]]
            if any(None in o for o in opts):
                continue
            best = min(itertools.product(*opts), key=lambda t: abs(sum(t[:-1]) - t[-1]))
            if abs(sum(best[:-1]) - best[-1]) <= 3:
                for k, v in zip(cls + [tot], best):
                    if c[k][-1] == "?":
                        stats["arithmetic"] += 1
                    c[k] = [v, v]
    for key, (s, heads, body) in tables.items():
        for lab, c in body:
            for k, h in enumerate(heads):
                if h != "%" and c[k][-1] == "?":
                    stats["open"] += 1
                    log.append((key, "open", lab, f"{h}: {c[k][:-1]}"))
    checks = verify(tables)
    out = os.path.join(ROOT, "validation", "ocr_checks.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["table", "check", "item", "expected", "got", "diff", "ok"], lineterminator="\n")
        w.writeheader()
        w.writerows(checks)
    for key, (s, heads, body) in tables.items():
        write_text(key, s, heads, body)
    for x in log:
        print(x)
    for c in checks:
        if not c["ok"]:
            print("  off:", c["table"], c["check"], c["item"], c["expected"], c["got"], c["diff"])
    print(stats, "| checks", sum(c["ok"] for c in checks), "of", len(checks))
    return tables


GROUPS = {"general premium 2021": ["2021_p090"], "net premium 2021": ["2021_p094", "2021_p095"], "life premium 2021": ["2021_p102"],
          "general premium 2022": ["2022_p134", "2022_p135"], "net premium 2022": ["2022_p140", "2022_p141"], "life premium 2022": ["2022_p152"]}
STATEMENTS = {"general statements 2021": ["2021_p098", "2021_p099", "2021_p100", "2021_p101"], "life statements 2021": ["2021_p092", "2021_p093"],
              "life statements 2022": ["2022_p137", "2022_p138", "2022_p139"],
              "general statements 2022": [f"2022_p{p}" for p in range(144, 152)]}
IDENTITIES = [  # result row, then the rows that make it up (+ or -)
    ("Net Premiums Written", [("Gross Premiums Written", 1), ("Reinsurance Assumed", 1), ("Reinsurance Ceded to Tan Re", 1),
                              ("Reinsurance Ceded to other local companies", 1), ("Reinsurance Ceded to foreign companies", 1), ("Reinsurance Premium", -1)]),
    ("Net Premiums Earned", [("Net Premiums Written", 1), ("Change in unearned premiums", 1)]),
    ("Total Underwriting Expenses", [("Incurred Claims", 1), ("Commissions", 1), ("Management Expenses", 1)]),
    ("Underwritng Income (Loss)", [("Net Premiums Earned", 1), ("Total Underwriting Expenses", -1)])]


def verify(tables):
    out = []

    def add(t, chk, item, exp, got, tol):
        out.append(dict(table=t, check=chk, item=item, expected=exp, got=got, diff=round(got - exp, 1), ok=int(abs(got - exp) <= tol)))
    first = lambda c: c[0] if c[0] is not None else 0.0  # noqa: E731
    for g, keys in GROUPS.items():
        rows = [r for k in keys if k in tables for r in tables[k][2]]
        if not rows:
            continue
        heads, year = tables[keys[0]][1], keys[0][:4]
        cls, tot = [k for k, h in enumerate(heads) if h in CLASSES], heads.index(f"{year} Total")
        for lab, c in rows:
            add(g, "classes = total", lab, first(c[tot]), sum(first(c[k]) for k in cls), 3)
        total = [c for lab, c in rows if lab.upper() == "TOTAL"]
        for k, h in enumerate(heads):
            if total and h != "%":
                add(g, "insurers = total", h, first(total[0][k]), sum(first(c[k]) for lab, c in rows if lab.upper() != "TOTAL"), 8)
    for g, keys in STATEMENTS.items():
        val, order = {}, []
        for key in keys:
            if key not in tables:
                continue
            s, heads, body = tables[key]
            seen = {}
            for lab, c in body:
                lab = lab.replace("loca!", "local")
                seen[lab] = seen.get(lab, 0) + 1
                name = lab if seen[lab] == 1 else f"{lab} ({seen[lab]})"
                for k, h in enumerate(heads):
                    if h != "%":
                        val[(name, h)] = first(c[k])
                        order += [h] if h not in order else []
        labels = {a for a, _ in val}
        year = g[-4:]
        if g.startswith("general"):
            for res, parts in IDENTITIES:
                for h in order:
                    if (res, h) in val:
                        add(g, "identity", f"{res} | {h}", val[(res, h)], sum(val.get((p, h), 0) * sg for p, sg in parts), 3)
        ins = [h for h in order if not h.startswith("TOTAL")]
        for lab in sorted(labels):
            if (lab, f"TOTAL {year}") in val:
                add(g, "insurers = total", lab, val[(lab, f"TOTAL {year}")], sum(val.get((lab, h), 0) for h in ins), 12)
    return out


def write_text(key, s, heads, body):
    d = os.path.join(ROOT, "reference", "ocr_pages", s["year"])
    os.makedirs(d, exist_ok=True)
    use = [k for k, h in enumerate(heads) if h != "%"]
    w = 18
    lines = ["[Read from the page image by two OCR engines and settled by arithmetic; see tools/ocr_resolve.py]",
             " " * 56 + "".join(heads[k].rjust(w) for k in use)]
    for lab, c in body:
        cells = []
        for k in use:
            v = c[k][0]
            cells.append(("-" if not v else f"({-v:,.0f})" if v < 0 else f"{v:,.0f}").rjust(w))
        lines.append(lab[:54].ljust(56) + "".join(cells))
    with open(os.path.join(d, f"p{int(s['page']):03d}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
