"""Read tables from regulator PDFs whose tables are printed as text, using `pdftotext -layout`.

Many annual reports (TIRA's among them) print their appendix tables as plain text laid out in columns,
sometimes on rotated pages, with insurers either down the rows or across the columns. pdfplumber's table
finder misses most of them, but `pdftotext -layout` keeps every character's column position, so a table can
be read from positions alone:

  1. a data row is a line whose text label is followed by two or more numbers (or "-" for nil);
  2. the right edges of those numbers, clustered over the page, give the columns;
  3. the header words above the first data row are attached to the column they sit over;
  4. every data row's numbers are placed in the column whose right edge they share.

Which pages to read, and which side holds the insurers, is set in reference/pdf_tables.csv:

  year, source_kind, pages ("150-152;155"), table_key, orient, segment, measure, unit_multiplier, options, notes

  orient = insurer_rows        insurers down the rows; column headers name the class (or "2015 Total")
           insurer_cols        insurers across the columns; row labels name the measure (income statements)
           class_rows          classes down the rows, insurers across the columns
  segment = life | non_life | reinsurance  (sets the total line and which insurer names apply)
  measure = the measure for premium tables (gross_premium, net_premium); income statements map row labels
           insurer_measures     insurers down the rows, income-statement items across; `cols` names the measures ("" = skip)
  drop_names = rows or columns to leave out (e.g. a public health fund)
  split   = regex: a page holding several stacked tables is cut at each matching line and read block by block
  negate  = measures printed as deductions (in brackets), e.g. claims|commission, whose sign is turned
  text    = ocr: read reference/ocr_pages/<year>/p<page>.txt, made from page images by tools/ocr_tables.py

Insurer names are resolved here, per segment, from reference/insurer_names.csv (scope, pattern, company_id),
because the same printed name (NIC, Alliance) is a different company in life and in general tables.
Each value is written with raw_name = the company id in capitals, which reference/name_patterns.csv maps back.
"""
import os
import re
import subprocess

from .common import REF, norm, norm_name, read_csv

NUM = re.compile(r"(?<![\w.,])(\(?-?\d[\d,]*(?:\.\d+)?\)?%?|[-–—])(?![\w.])")
SN = re.compile(r"^(\s*)(\d{1,3}\.?\s+)(?=[A-Za-z(])")
TOTAL = re.compile(r"^(GRAND )?TOTAL\b|^INDUSTRY TOTAL|^MARKET TOTAL", re.I)
SEG_TOTAL = {"life": "total", "non_life": "nl_total", "reinsurance": "re_total"}

CLASS_LINES = [  # header or row text -> standard line, first match wins
    (r"INDIVIDUAL", "individual_life"), (r"GROUP\W*LIFE|^GROUP$", "group_life"), (r"CREDIT", "credit_life"),
    (r"OTHER\s*LIFE", "other_life"), (r"PENSION", "pensions"), (r"RETIREMENT|ANNUIT", "annuities"), (r"FIRE|PROPERTY", "nl_property"), (r"ENGINEER|ENGIN", "nl_engineering"),
    (r"MOTOR", "nl_motor"), (r"ACCIDENT", "nl_accident"), (r"MARINE", "nl_marine"), (r"AVIATION|AVIA", "nl_aviation"),
    (r"HEALTH|MEDICAL", "nl_health"), (r"OIL|GAS|ENERGY", "nl_oil_gas"), (r"AGRIC", "nl_agriculture"),
    (r"BOND|GUARANT", "nl_bonds"), (r"LIABIL", "nl_liability"),
    (r"OTHER\s*GEN|MISC|THEFT|^THE.T?$|TRANSIT|TRAVEL|OTHER", "nl_other"),
]
MEASURES = [  # income-statement row labels -> measure, first match wins
    (r"^GROSS PREMIUMS? (WRITTEN|INCOME)|^GROSS WRITTEN PREMIUM|^TOTAL GROSS PREMIUM", "gross_premium"),
    (r"^NET PREMIUMS? WRITTEN|^NET WRITTEN PREMIUM", "net_premium"),
    (r"^NET PREMIUMS? EARNED|^NET EARNED PREMIUM", "net_earned_premium"),
    (r"^(NET )?INCURRED CLAIMS|^NET CLAIMS INCURRED|^CLAIMS INCURRED", "claims"),
    (r"^CLAIMS$", "claims"),
    (r"^(TOTAL )?POLICY ?HOLDERS?.? BENEFITS|^TOTAL BENEFITS|^BENEFITS PAID|^CLAIMS AND BENEFITS", "benefits"),
    (r"^NET CLAIMS INCURRED", "claims"), (r"^OUTWARD REINSURANCE|^REINSURANCE PREMIUM", "ceded_premium"), (r"^NET COMMISSION", "commission"),
    (r"^EXPENSES$", "management_expenses"), (r"^UNDERWRITING BALANCE", "underwriting_result"),
    (r"^COMMISSIONS?\b(?! RECEIVED| EARNED)", "commission"),
    (r"^MANAGEMENT EXPENSES", "management_expenses"),
    (r"^UNDERWRIT\w* INCOME|^UNDERWRIT\w* (PROFIT|RESULT)", "underwriting_result"),
    (r"^TOTAL INVESTMENT INCOME|^NET INVESTMENT INCOME", "investment_income"),
    (r"^TOTAL INSURANCE REVENUE", "insurance_revenue"),
    (r"^INSURANCE SERVICE EXPENSES", "insurance_service_expenses"),
    (r"^INSURANCE SERVICE RESULT$", "insurance_service_result"),
    (r"^PROFIT .?LOSS.? BEFORE TAX|^PROFIT BEFORE TAX|^NET INCOME BEFORE TAX", "profit_before_tax"),
    (r"^PROFIT .?LOSS.? AFTER TAX|^NET INCOME AFTER TAX|^PROFIT AFTER TAX", "profit_after_tax"),
]


def num(tok):
    t = tok.replace(",", "").replace("–", "-").replace("—", "-").strip()
    if t in ("-", ""):
        return 0.0
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()%")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def pages_text(path, first, last, ocr_year=""):
    if ocr_year:
        out = []
        for p in range(first, last + 1):
            f = os.path.join(REF, "ocr_pages", str(ocr_year), f"p{p:03d}.txt")
            out.append(open(f, encoding="utf-8").read() if os.path.exists(f) else "")
        return out
    out = subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), path, "-"],
                         capture_output=True, text=True, check=True).stdout
    return out.split("\f")[: last - first + 1]


def parse_rows(text):
    """Data rows of one page: [(line_no, label, [(right_edge, token), ...])] and all lines."""
    lines = text.split("\n")
    rows = []
    for i, raw in enumerate(lines):
        raw = re.sub(r"(?<=\s)- (?=\d)", " -", raw)  # "- 620" is a negative number printed with a space
        raw = re.sub(r"(?<=\d)[’'](?=\d{3}\b)", ",", raw)
        line = SN.sub(lambda m: m.group(1) + " " * len(m.group(2)), raw)
        toks = list(NUM.finditer(line))
        if len(toks) < 2:
            continue
        first = toks[0].start()
        label, rest = line[:first], line[first:]
        if re.search(r"[A-Za-z]{2,}", re.sub(r"\d", "", rest)):  # words after the numbers: not a data row
            continue
        if not re.search(r"\d", rest):  # dashes only, no digit at all: a rule line
            if len(toks) < 3:
                continue
        if all(re.fullmatch(r"\(?(19|20)\d\d\)?(/(19|20)?\d\d)?", m.group(0)) for m in toks):
            continue  # a header line of years, e.g. "(2024) (2023)"
        rows.append((i, norm(label), [(m.end(), m.group(0)) for m in toks]))
    return lines, rows


def cluster(pos, nrows):
    pos = sorted(pos)
    groups, cur = [], []
    for e in pos:
        if cur and e - cur[-1] > 3:
            groups.append(cur)
            cur = []
        cur.append(e)
    if cur:
        groups.append(cur)
    need = max(1, nrows // 4)  # a column must appear in at least a quarter of the rows
    return [sorted(g)[len(g) // 2] for g in groups if len(g) >= need], len(groups)


def columns(rows):
    """Column anchors and alignment: right edges for right-aligned numbers, left edges for left-aligned ones."""
    right, nr = cluster([e for _, _, toks in rows for e, _ in toks], len(rows))
    left, nl = cluster([e - len(t) for _, _, toks in rows for e, t in toks], len(rows))
    return (left, "left") if nl < nr else (right, "right")


HEAD_SKIP = re.compile(r"TABLE\s*\w*\s*[:.]|APPENDIX|ANNUAL INSURANCE MARKET|AIMP REPORT|MARKET PERFOR|\bCONT|"
                       r"\(TZS|TZS MILLION|IN TZS|31(ST)? DECEMBER|FOR THE (YEAR|PERIOD)|BY CLASS OF BUSINESS|"
                       r"INCOME STATEMENT|BALANCE SHEET|PREMIUMS? WRITTEN (BY|FOR)", re.I)


def headers(lines, first_row, cols, starts):
    """Header text over each column, read word by word from the lines above the first data row."""
    top = max(0, first_row - 9)
    pos = positional_heads(lines, top, first_row, cols, starts)
    # A header line that splits (on runs of 2+ spaces) into exactly one phrase per column is read in order.
    for line in reversed(lines[top:first_row]):
        if HEAD_SKIP.search(line):
            continue
        ph = [m for m in re.finditer(r"\S+(?: \S+)*", line) if (m.start() + m.end()) / 2 >= starts[0] - 10]
        if len(ph) == len(cols) and len(cols) >= 3 and all(re.search(r"[A-Za-z]", m.group(0)) for m in ph):
            out = []
            for k, m in enumerate(ph):
                h = norm(m.group(0))
                extra = [y for y in re.findall(r"(?:19|20)\d\d", pos[k]) if y not in h]
                out.append(norm(" ".join([h] + extra)))
            return out
    return pos


def positional_heads(lines, top, first_row, cols, starts):
    heads = [[] for _ in cols]
    for line in lines[top:first_row]:
        if HEAD_SKIP.search(line):
            continue
        for m in re.finditer(r"\S+", line):
            w = m.group(0)
            if re.fullmatch(r"[|\-–]+|\(in|short|form\)|\(In|S/N|Description|Name|of|Insurer|Business|Gross|Net|Premiums?|Written|by|Class|in|TZS|Millions?", w, re.I):
                continue
            c = (m.start() + m.end()) / 2
            if c < starts[0] - 10:  # over the row labels
                continue
            ks = [k for k in range(len(cols)) if c <= cols[k] + 2]
            if ks:
                k = ks[0]
            elif c - cols[-1] < 12:
                k = len(cols) - 1
            else:
                continue
            heads[k].append(w)
    return [norm(" ".join(h)) for h in heads]


def read_page(text, carry=None, stop=None):
    """Return (col_heads, records) where records = [(label, {col_index: token})]."""
    if stop:
        m = re.search(stop, text, re.I)
        if m:
            text = text[: m.start()]
    lines, rows = parse_rows(text)
    if len(rows) < 2:
        return carry, []
    anchors, align = columns(rows)
    if not anchors:
        return carry, []
    pos = (lambda e, t: e - len(t)) if align == "left" else (lambda e, t: e)
    # per column: leftmost start and rightmost end of its numbers (for placing header words)
    spans = [[c, c] for c in anchors]
    for _, _, toks in rows:
        for e, t in toks:
            k = min(range(len(anchors)), key=lambda j: abs(anchors[j] - pos(e, t)))
            if abs(anchors[k] - pos(e, t)) <= 4:
                spans[k][0] = min(spans[k][0], e - len(t))
                spans[k][1] = max(spans[k][1], e)
    starts, cols = [a for a, _ in spans], [b for _, b in spans]
    heads = headers(lines, rows[0][0], cols, starts)
    if carry and sum(1 for h in heads if h) < len(cols) / 2 and len(carry) == len(cols):
        heads = carry  # a continuation page without its own header
    recs = []
    for i, label, toks in rows:
        cells = {}
        if len(toks) > len(anchors):  # a dash that sits in no column is the minus sign of the number after it ("-    834")
            keep, sign = [], ""
            for e, t in toks:
                if t in "-–—" and min(abs(a - pos(e, t)) for a in anchors) > 4:
                    sign = "-"
                    continue
                keep.append((e, sign + t if re.match(r"\d", t) else t))
                sign = ""
            toks = keep
        for e, t in toks:
            k = min(range(len(anchors)), key=lambda j: abs(anchors[j] - pos(e, t)))
            if abs(anchors[k] - pos(e, t)) <= 4 and k not in cells:
                cells[k] = t
        if not label:  # values on their own line: the label is the nearest text line above (wrapped names)
            for j in range(i - 1, max(-1, i - 3), -1):
                prev = norm(lines[j])
                if prev and not NUM.search(prev.replace("-", "")) and re.search(r"[A-Za-z]{2,}", prev):
                    label = prev
                    break
        recs.append((label, cells))
    return heads, recs


def class_line(text, seg=None):
    t = re.sub(r"^\d+\.?\s*", "", norm(text)).upper()
    for rx, line in CLASS_LINES:
        if re.search(rx, t):
            if seg == "life" and line.startswith("nl_") or seg == "non_life" and not line.startswith("nl_"):
                return ""
            return line
    return ""


def measure_of(label):
    t = re.sub(r"^\d+\.?\s*", "", norm(label)).upper()
    for rx, m in MEASURES:
        if re.search(rx, t):
            return m
    return ""


class Names:
    def __init__(self):
        rows = read_csv(os.path.join(REF, "insurer_names.csv"))
        self.rules = [(r["scope"], re.compile(r["pattern"]), r["company_id"]) for r in sorted(rows, key=lambda r: int(r["order"]))]

    def __call__(self, raw, segment):
        n = norm_name(raw)
        for scope, rx, cid in self.rules:
            if scope in (segment, "any") and rx.search(n):
                return cid
        return ""


def year_of_head(h, year):
    ys = re.findall(r"(?:19|20)\d\d", h)
    return int(ys[-1]) if ys else year


def split_page(text, rx):
    if not rx:
        return [text]
    lines, cuts = text.split("\n"), []
    cuts = [i for i, x in enumerate(lines) if re.search(rx, x, re.I)]
    if not cuts:
        return [text]
    return ["\n".join(lines[a:b]) for a, b in zip(cuts, cuts[1:] + [len(lines)])]


def read_table(path, spec, names):
    """Yield dict records for one row of reference/pdf_tables.csv."""
    year, seg, orient = int(spec["year"]), spec["segment"], spec["orient"]
    tl = SEG_TOTAL[seg]
    drop = re.compile(spec["drop_names"], re.I) if spec.get("drop_names") else None
    unit = float(spec.get("unit_multiplier") or 1e6)
    total_rx = re.compile(spec["total_row"], re.I) if spec.get("total_row") else None
    seen_total = {}
    negate = set((spec.get("negate") or "").split("|"))
    blocks = []
    for part in spec["pages"].split(";"):
        a, _, b = part.partition("-")
        first, last = int(a), int(b or a)
        texts = pages_text(path, first, last, year if spec.get("text") == "ocr" else "")
        blocks.append([(p, t) for p, page in zip(range(first, last + 1), texts) for t in split_page(page, spec.get("split"))])
    for block in blocks:
        carry = None
        for p, text in block:
            heads, recs = read_page(text, carry, spec.get("stop") or None)
            if spec.get("cols"):
                fixed = spec["cols"].split("|")
                if heads is not None and len(heads) == len(fixed):
                    heads = fixed
                elif recs:
                    heads = fixed if recs and max(len(c) for _, c in recs) == len(fixed) else None
            carry = heads
            if not heads:
                continue
            for label, cells in recs:
                if orient == "insurer_measures":
                    if not label or (drop and drop.search(label)):
                        continue
                    cid = "_MARKET" if TOTAL.search(label) else names(label, seg)
                    agg = {}
                    for k, tok in cells.items():
                        m, v = heads[k] if k < len(heads) else "", num(tok)
                        if m and v is not None:
                            agg[m] = agg.get(m, 0.0) + v
                    for m, v in agg.items():
                        yield dict(raw=label, cid=cid, line=tl, measure=m, label_year=year, value=v * unit * (-1 if m in negate else 1),
                                   where=f"p{p}", label=f"{label} | {m}")
                elif orient == "insurer_rows":
                    name = label
                    if not name or (drop and drop.search(name)):
                        continue
                    total = bool(TOTAL.search(name))
                    cid = "_MARKET" if total else names(name, seg)
                    agg = {}
                    for k, tok in cells.items():
                        h = heads[k].upper() if k < len(heads) else ""
                        if re.search(r"%|SHARE|INCR|DECR|CHANGE|GROWTH", h) or tok.endswith("%"):
                            continue
                        if re.search(r"TOTAL", h):
                            line, ly = tl, year_of_head(h, year)
                        else:
                            line, ly = class_line(h, seg), year
                        if not line:
                            continue
                        v = num(tok)
                        if v is None:
                            continue
                        agg[(line, ly)] = agg.get((line, ly), 0.0) + v
                    for (line, ly), v in agg.items():
                        yield dict(raw=name, cid=cid, line=line, measure=spec["measure"], label_year=ly,
                                   value=v * unit, where=f"p{p}", label=f"{name} | {line}")
                else:
                    if orient == "insurer_cols":
                        m = measure_of(label)
                        line = tl
                    else:  # class_rows
                        m = spec["measure"]
                        lab = norm(label)
                        if total_rx and TOTAL.search(lab) and not total_rx.search(lab):
                            continue  # a subtotal (e.g. TOTAL before health is added)
                        line = tl if TOTAL.search(lab) else class_line(label, seg)
                        row_year = year
                        if line == tl and total_rx:
                            n = seen_total.get(p, 0)
                            seen_total[p] = n + 1
                            row_year = year - n  # GRAND TOTAL (this year), then GRAND TOTAL (prior year)
                    if not m or not line or (orient == "class_rows" and drop and drop.search(re.sub(r"^\d+\.?\s*", "", norm(label)))):
                        continue
                    for k, tok in cells.items():
                        h = heads[k] if k < len(heads) else ""
                        if not h or re.search(r"%|INCR|DECR|CHANGE", h, re.I) or tok.endswith("%"):
                            continue
                        if drop and drop.search(h):
                            continue
                        total = bool(TOTAL.search(h))
                        ly = year_of_head(h, year) if total else (row_year if orient == "class_rows" else year)
                        if orient == "class_rows" and row_year != year and total:
                            continue
                        cid = "_MARKET" if total else names(h, seg)
                        v = num(tok)
                        if v is None:
                            continue
                        if m in negate:
                            v = -v
                        yield dict(raw=h, cid=cid, line=line, measure=m, label_year=ly, value=v * unit,
                                   where=f"p{p}", label=f"{norm(label)} | {h}")
