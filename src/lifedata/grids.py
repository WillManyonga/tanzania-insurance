"""Read one printed table (a grid of cells from a workbook sheet or a PDF page) into long records.

Nothing depends on cell positions. For each grid:
  * the table type comes from reference/table_map.csv, matched on the title;
  * the company axis is found as the row or column where at least three cells are known insurer
    names (reference/name_patterns.csv) - so a table is read whichever way round it is printed;
  * every other label (a class of business, a line item, a year) is matched in
    reference/label_map.csv to a standard line and/or measure; the table supplies the defaults.
  * market-level tables (business lines or line items down the rows, years across) use layout
    market_lines_by_year; the same shape from one company's own report uses company_lines_by_year,
    with the company named in the table_map row's `company` column.
Values are kept as printed; units are applied later (panel.py).
"""
import re

from .common import norm, norm_label, norm_name, num

TOTAL_ROW = re.compile(r"^(GRAND )?TOTA(L|IS)\b|^MARKET TOTAL|^INDUSTRY( TOTAL)?$|^SUB.?TOTAL|^TOTAL DO MERCADO|^MERCADO$", re.I)
COMPANY_HDR = re.compile(r"^(NAME OF (THE )?)?(COMPANY|INSURER|INSURANCE COMPANY|COMPANY NAME|LIFE INSURER|"
                         r"SEGURADORAS?|EMPRESAS?( DE SEGUROS)?|COMPANHIA|REGISTRANT|NAME OF REGISTRANT)S?$", re.I)
YEAR = re.compile(r"(?<!\d)(19[89]\d|20[0-4]\d)(?!\d)")


def cell_text(c):
    return norm(c) if isinstance(c, str) and c.strip() else ""


def is_name(c, names):
    t = cell_text(c)
    return bool(t) and len(t) > 2 and names.match(norm_name(t)) is not None


def find_company_column(rows, names):
    best = None
    width = max((len(r) for r in rows), default=0)
    for j in range(min(width, 4)):
        hits = [i for i, r in enumerate(rows) if j < len(r) and is_name(r[j], names)]
        if len(hits) >= 3 and (best is None or len(hits) > len(best[1])):
            best = (j, hits)
    if best:
        return best
    for i, r in enumerate(rows[:40]):  # a header cell reading Company / Seguradora
        for j, c in enumerate(r[:4]):
            if COMPANY_HDR.match(cell_text(c)):
                return j, [k for k in range(i + 1, len(rows)) if j < len(rows[k]) and cell_text(rows[k][j])]
    return None


def find_company_row(rows, names):
    best = None
    for i, r in enumerate(rows[:40]):
        hits = [j for j, c in enumerate(r) if is_name(c, names)]
        if len(hits) >= 3 and (best is None or len(hits) > len(best[1])):
            best = (i, hits)
    return best


def header_labels(rows, h, start, end):
    """Column labels from row h, prefixed by a merged parent row above when there is one."""
    top = rows[h - 1] if h > 0 else ()
    texts_above = sum(1 for c in top[start:end] if cell_text(c))
    parents, carry = [], ""
    for j in range(start, end):
        c = top[j] if j < len(top) else None
        if texts_above >= 2 and cell_text(c):
            carry = cell_text(c)
        parents.append(carry if texts_above >= 2 else "")
    labels = []
    for k, j in enumerate(range(start, end)):
        c = rows[h][j] if j < len(rows[h]) else None
        lab = cell_text(c) if not isinstance(c, (int, float)) else str(int(c)) if float(c).is_integer() else str(c)
        p = parents[k]
        labels.append(f"{p} | {lab}" if p and lab and p != lab else (lab or p))
    seen = {}
    for k, lab in enumerate(labels):
        if lab:
            seen[lab] = seen.get(lab, 0) + 1
            if seen[lab] > 1:
                labels[k] = f"{lab} #{seen[lab]}"
    return labels


def header_row_above(rows, first, ci):
    """The nearest row above the first company row with at least two text labels right of the name column."""
    for i in range(first - 1, -1, -1):
        r = rows[i]
        if sum(1 for c in r[ci + 1:] if cell_text(c) or (isinstance(c, (int, float)) and YEAR.fullmatch(str(int(c))))) >= 2:
            return i
    return max(first - 1, 0)


def read_rows_layout(rows, ci, company_rows):
    end = max(len(r) for r in rows)
    h = header_row_above(rows, company_rows[0], ci)
    labels = header_labels(rows, h, ci + 1, end)
    out = []
    for i in range(h + 1, len(rows)):
        r = rows[i]
        name = cell_text(r[ci]) if ci < len(r) else ""
        if not name:
            continue
        vals = [(labels[k], r[ci + 1 + k] if ci + 1 + k < len(r) else None) for k in range(len(labels))]
        vals = [(lab, v) for lab, v in vals if lab]
        out.append((name, vals, f"row {i + 1}"))
    return out


def read_cols_layout(rows, hi, company_cols):
    hdr = rows[hi]
    label_col = min(j for j, c in enumerate(hdr) if cell_text(c) or j < company_cols[0]) if company_cols else 0
    label_col = min(label_col, company_cols[0] - 1) if company_cols[0] > 0 else 0
    out = []
    for j, c in enumerate(hdr):
        if j <= label_col or not cell_text(c):
            continue
        vals = []
        for k in range(hi + 1, len(rows)):
            r = rows[k]
            lab = cell_text(r[label_col]) if label_col < len(r) else ""
            if lab:
                vals.append((lab, r[j] if j < len(r) else None))
        out.append((cell_text(c), vals, f"col {j + 1}"))
    return out


def heading(c):
    """A header cell as text: 2013, 2013.0, a date, '2013/14' or 'Dec-2013' all keep their year."""
    if c is None:
        return ""
    if isinstance(c, float) and c.is_integer():
        return str(int(c))
    if hasattr(c, "year") and not isinstance(c, str):
        return str(c.year)
    return norm(c)


def read_market_layout(rows):
    """Business lines (or line items) down the first text column, years across."""
    for hi, r in enumerate(rows[:12]):
        if sum(1 for c in r if YEAR.search(heading(c)) and num(c) is None or (isinstance(c, (int, float)) and YEAR.fullmatch(heading(c)))) >= 2:
            break
    else:
        hi = 0
    labels = [heading(c) for c in rows[hi]]
    out = []
    for i in range(hi + 1, len(rows)):
        r = rows[i]
        lab = next((cell_text(c) for c in r if cell_text(c) and num(c) is None), "")
        if not lab:
            continue
        # Only year columns: a printed share or growth column beside them is not a value for any year.
        vals = [(labels[j], r[j]) for j in range(len(r)) if j < len(labels) and labels[j] and labels[j] != lab
                and YEAR.search(labels[j]) and not re.search(r"%|SHARE|QUOTA|VAR|CHANGE|GROWTH|PESO", labels[j], re.I)]
        out.append(("_MARKET", [(f"{lab} || {h}", v) for h, v in vals], f"row {i + 1}"))
    return out


def label_year(label, default):
    ys = YEAR.findall(label)
    return int(ys[-1]) if ys else default


def parse_grid(rows, title, ctx, refs, decimal_comma=False):
    """Return (records, info). ctx holds year, quarter, source_kind, source_file, where (sheet/page)."""
    _, names, tables, labels, _ = refs
    info = dict(title=title, table_key="", layout="", rows_read=0)
    t = tables.match(norm_label(title), source_kind=ctx["source_kind"])
    if not t or t["kind"] == "skip":
        info["table_key"] = "skip" if t else ""
        return [], info
    rows = [list(r) for r in rows if r and any(c not in (None, "") for c in r)]
    if not rows:
        return [], info
    tk = t["table_key"]
    layout = t.get("layout") or "auto"
    if layout in ("market_lines_by_year", "company_lines_by_year"):
        blocks = read_market_layout(rows)
        if layout == "company_lines_by_year":  # one named company's own report (e.g. a listed insurer's accounts)
            blocks = [(t.get("company") or "_MARKET", vals, where) for _, vals, where in blocks]
    else:
        cw, rw = find_company_row(rows, names), find_company_column(rows, names)
        if layout == "companies_in_columns" or (layout == "auto" and cw and (not rw or len(cw[1]) > len(rw[1]))):
            if not cw:
                info.update(table_key=tk, layout="not_understood")
                return [], info
            blocks, layout = read_cols_layout(rows, cw[0], cw[1]), "companies_in_columns"
        elif rw:
            blocks, layout = read_rows_layout(rows, rw[0], rw[1]), "companies_in_rows"
        else:
            info.update(table_key=tk, layout="not_understood")
            return [], info
    if layout not in ("market_lines_by_year", "company_lines_by_year") and not any(names.match(norm_name(n)) for n, _, _ in blocks):
        # A table of insurers none of which is a known life insurer (e.g. a non-life table that slipped past the title filter).
        info.update(table_key=tk, layout="no_known_insurers", rows_read=0)
        return [], info
    out = []
    for name, vals, where in blocks:
        is_total = name == "_MARKET" or bool(TOTAL_ROW.search(norm_label(name)))
        used = {}
        for lab, v in vals:
            x = num(v, decimal_comma)
            if x is None:
                continue
            nl = norm_label(lab)
            m = labels.match(nl.split(" || ")[0], table_key=tk) if " || " in nl else None
            leaf = nl.split(" | ")[-1]
            m = m or labels.match(leaf, table_key=tk) or labels.match(nl, table_key=tk)
            line = (m or {}).get("line_std") or t.get("line") or ""
            measure = (m or {}).get("measure") or t.get("measure") or ""
            if m and m.get("line_std") == "skip":
                continue
            year = label_year(nl.split(" || ")[-1] if " || " in nl else leaf, int(ctx["year"]))
            mapped = bool(m or t.get("line"))
            key = (line, measure, year)
            rec = dict(ctx, table_key=tk, table_kind=t["kind"], table_title=title,
                       raw_name="_MARKET" if is_total else name, is_total=int(is_total),
                       label_raw=lab, line_std=line if mapped else "", measure=measure, label_year=year,
                       comparative=int(year != int(ctx["year"])), unit_multiplier=t.get("unit_multiplier") or "",
                       value=x, source_ref=where)
            if mapped and line and key in used:
                # Two printed classes on one standard line (personal pensions + deposit administration,
                # linked + non-linked investments): the standard line is their sum; the printed
                # values stay in the output under their own labels.
                if not re.search(r"#\d+$", lab):
                    used[key]["value"] += x
                    used[key]["label_raw"] += f" + {lab}"
                rec["line_std"] = ""
            elif mapped and line:
                used[key] = rec
            out.append(rec)
    info.update(table_key=tk, layout=layout, rows_read=len(blocks))
    return out, info
