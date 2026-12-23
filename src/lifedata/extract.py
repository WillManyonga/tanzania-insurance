"""Extract every table the reference maps recognise from the downloaded workbooks and PDFs.

Writes:
  data/processed/life_long.csv.gz       one row per source, table, company (or market total), label and value, as printed
  validation/table_inventory.csv        every table seen (read or not), its title, type and layout - the place to
                                        look when adding a new table to reference/table_map.csv
"""
import glob
import os
import re
import sys
import warnings

from .common import PROCESSED, RAW, ROOT, VALIDATION, country, load_refs, norm, read_csv, sha256, write_csv
from .grids import parse_grid

warnings.filterwarnings("ignore")
TITLE_HINT = re.compile(r"^(TABLE|APPENDIX|ANNEX|QUADRO|TABELA|ANEXO|CHART|FIGURE|SCHEDULE)\b|PERFORMANCE|PREMIUM|CLAIMS|"
                        r"PRÉMIO|PREMIO|SINISTR|INDEMNIZ|INDEMINIZ|QUOTA|LIFE|VIDA|LONG TERM", re.I)
FIELDS = ["country", "year", "quarter", "period_type", "source_kind", "source_file", "source_sha256_12", "where",
          "table_key", "table_kind", "table_title", "raw_name", "is_total", "label_raw", "line_std", "measure",
          "label_year", "comparative", "unit_multiplier", "value", "source_ref"]


def blocks_from_rows(rows, sheet):
    """Split a sheet into tables separated by two or more blank rows; title each from its first long text."""
    blocks, cur, blank = [], [], 0
    for r in rows:
        empty = not any(c not in (None, "") for c in r)
        if empty:
            blank += 1
            if blank >= 2 and cur:
                blocks.append(cur)
                cur = []
            continue
        blank = 0
        cur.append(r)
    if cur:
        blocks.append(cur)
    out, last_title = [], sheet
    for b in blocks:
        title = ""
        for r in b[:6]:
            texts = [norm(c) for c in r if isinstance(c, str) and len(norm(c)) > 12]
            if len(texts) == 1 or (texts and len(texts[0]) > 30):
                title = texts[0]
                break
        title = title or last_title
        last_title = title
        out.append((f"{title} [{sheet}]", b))
    return out


def workbook_grids(path):
    if path.lower().endswith(".xls"):
        import xlrd
        wb = xlrd.open_workbook(path)
        for sh in wb.sheets():
            rows = [sh.row_values(i) for i in range(sh.nrows)]
            for title, b in blocks_from_rows(rows, sh.name):
                yield sh.name, title, b
        return
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for name in wb.sheetnames:
        rows = [list(r) for r in wb[name].iter_rows(values_only=True)]
        for title, b in blocks_from_rows(rows, name):
            yield name, title, b
    wb.close()


def page_title(page, top):
    above = page.within_bbox((0, max(0, top - 90), page.width, max(1, top))).extract_text() or ""
    lines = [norm(x) for x in above.splitlines() if norm(x)]
    for line in reversed(lines):
        if TITLE_HINT.search(line):
            return line
    return lines[-1] if lines else ""


def pdf_grids(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        for p, page in enumerate(pdf.pages, start=1):
            try:
                found = page.find_tables()
                if not found:
                    found = page.find_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
            except Exception:  # a malformed page should not stop the whole report
                continue
            for k, t in enumerate(found):
                rows = t.extract()
                if not rows or len(rows) < 3:
                    continue
                title = page_title(page, t.bbox[1])
                # Titles inside the first rows (merged header cells) are also common in these reports.
                inner = next((norm(c) for r in rows[:2] for c in r if isinstance(c, str) and len(norm(c)) > 25 and TITLE_HINT.search(c)), "")
                yield f"p{p}.t{k + 1}", title or inner, rows


def main():
    cfg = country()
    refs = load_refs()
    manifest = [m for m in read_csv(os.path.join(RAW, "manifest.csv")) if m.get("status") == "ok"]
    out, inv = [], []
    for m in manifest:
        path = os.path.join(RAW, m["path"])
        if not os.path.exists(path):
            continue
        kind = m["kind"]
        year, q = int(m["year"]), int(m["quarter"] or 4)
        ptype = "annual" if not m["quarter"] else "ytd"
        src = os.path.relpath(path, ROOT).replace(os.sep, "/")
        ctx = dict(country=cfg["iso3"], year=year, quarter=q, period_type=ptype, source_kind=kind,
                   source_file=src, source_sha256_12=sha256(path)[:12])
        ext = path.rsplit(".", 1)[-1].lower()
        try:
            grids = pdf_grids(path) if ext == "pdf" else workbook_grids(path)
            for where, title, rows in grids:
                recs, info = parse_grid(rows, title, dict(ctx, where=where), refs, cfg.get("decimal_comma", False))
                out += recs
                inv.append(dict(source_file=src, year=year, quarter=m["quarter"], where=where, **info))
        except Exception as e:  # report and carry on: one unreadable file must not stop the refresh
            inv.append(dict(source_file=src, year=year, quarter=m["quarter"], where="", title=f"ERROR {e}",
                            table_key="", layout="error", rows_read=0))
    write_csv(os.path.join(PROCESSED, "life_long.csv.gz"), out, FIELDS)
    write_csv(os.path.join(VALIDATION, "table_inventory.csv"), inv,
              ["source_file", "year", "quarter", "where", "title", "table_key", "layout", "rows_read"])
    read = sum(1 for i in inv if i["rows_read"])
    print(f"{len(manifest)} files, {len(inv)} tables seen, {read} read, {len(out)} values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
