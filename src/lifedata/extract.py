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

from .common import REF as REF_DIR, PROCESSED, RAW, ROOT, VALIDATION, country, load_refs, norm, read_csv, sha256, write_csv
from .grids import parse_grid
from . import pdf_layout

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


def layout_tables(manifest, cfg, inv):
    """Tables listed in reference/pdf_tables.csv, read from pdftotext -layout text (see pdf_layout.py)."""
    specs = read_csv(os.path.join(REF_DIR, "pdf_tables.csv")) if os.path.exists(os.path.join(REF_DIR, "pdf_tables.csv")) else []
    if not specs:
        return []
    names = pdf_layout.Names()
    files = {(m["kind"], int(m["year"])): os.path.join(RAW, m["path"]) for m in manifest if not m["quarter"]}
    out = []
    for spec in specs:
        path = files.get((spec["source_kind"], int(spec["year"])))
        if not path or not os.path.exists(path):
            inv.append(dict(source_file="", year=spec["year"], quarter="", where=spec["pages"], title=spec["notes"],
                            table_key=spec["table_key"], layout="source_missing", rows_read=0))
            continue
        src = os.path.relpath(path, ROOT).replace(os.sep, "/")
        n = 0
        rows, at = [], {}
        for r in pdf_layout.read_table(path, spec, names):
            k = (r["cid"], r["line"], r["measure"], r["label_year"])
            part = k in at and (rows[at[k]]["raw"] != r["raw"] and r["cid"] not in ("", "_MARKET")  # one company under two names
                                or spec["orient"] == "class_rows" and rows[at[k]]["label"] != r["label"]
                                and r["line"] not in pdf_layout.SEG_TOTAL.values())  # small classes on one standard line
            if part:
                rows[at[k]]["value"] += r["value"]
                rows[at[k]]["label"] += " + " + r["label"]
                continue
            at[k] = len(rows)
            rows.append(r)
        for r in rows:
            ly = int(r["label_year"])
            out.append(dict(country=cfg["iso3"], year=int(spec["year"]), quarter=4, period_type="annual",
                            source_kind=spec["source_kind"], source_file=src, source_sha256_12="", where=r["where"],
                            table_key=spec["table_key"], table_kind="flow", table_title=spec["notes"],
                            raw_name=("_MARKET" if r["cid"] == "_MARKET" else (r["cid"].upper().replace("_", " ") if r["cid"] else r["raw"])),
                            is_total=int(r["cid"] == "_MARKET"), label_raw=r["label"], line_std=r["line"], measure=r["measure"],
                            label_year=ly, comparative=int(ly != int(spec["year"])), unit_multiplier=1, value=r["value"],
                            source_ref=f"{spec['table_key']} {r['where']}"))
            n += 1
        inv.append(dict(source_file=src, year=spec["year"], quarter="", where=spec["pages"], title=spec["notes"],
                        table_key=spec["table_key"], layout=f"pdf_layout:{spec['orient']}", rows_read=n))
    return out


def market_items(cfg):
    """Single market figures typed in from the short 2019 and 2020 reports: reference/market_items.csv."""
    out = []
    for r in read_csv(os.path.join(REF_DIR, "market_items.csv")):
        y = int(r["year"])
        out.append(dict(country=cfg["iso3"], year=int(r["report"]), quarter=4, period_type="annual", source_kind="annual_report",
                        source_file=f"data/raw/annual_report/{r['report']}/TZA_{r['report']}_annual_report.pdf", source_sha256_12="",
                        where=f"p{r['page']}", table_key="tz_market_items", table_kind="flow", table_title=r["table"], raw_name="_MARKET",
                        is_total=1, label_raw=r["table"], line_std=r["line"], measure=r["measure"], label_year=y,
                        comparative=int(y != int(r["report"])), unit_multiplier=1, value=float(r["value"]) * 1e6, source_ref=f"p{r['page']} {r['table']}"))
    return out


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
        covered = {(r["source_kind"], r["year"]) for r in read_csv(os.path.join(REF_DIR, "pdf_tables.csv"))} if os.path.exists(os.path.join(REF_DIR, "pdf_tables.csv")) else set()
        if ext == "pdf" and cfg.get("skip_generic_pdf"):
            continue  # tables come only from reference/pdf_tables.csv and market_items.csv
        if ext == "pdf" and (kind, m["year"]) in covered:
            continue  # read from reference/pdf_tables.csv instead (layout text)
        try:
            grids = pdf_grids(path) if ext == "pdf" else workbook_grids(path)
            for where, title, rows in grids:
                recs, info = parse_grid(rows, title, dict(ctx, where=where), refs, cfg.get("decimal_comma", False))
                out += recs
                inv.append(dict(source_file=src, year=year, quarter=m["quarter"], where=where, **info))
        except Exception as e:  # report and carry on: one unreadable file must not stop the refresh
            inv.append(dict(source_file=src, year=year, quarter=m["quarter"], where="", title=f"ERROR {e}",
                            table_key="", layout="error", rows_read=0))
    out += layout_tables(manifest, cfg, inv) + market_items(cfg)
    write_csv(os.path.join(PROCESSED, "life_long.csv.gz"), out, FIELDS)
    write_csv(os.path.join(VALIDATION, "table_inventory.csv"), inv,
              ["source_file", "year", "quarter", "where", "title", "table_key", "layout", "rows_read"])
    read = sum(1 for i in inv if i["rows_read"])
    print(f"{len(manifest)} files, {len(inv)} tables seen, {read} read, {len(out)} values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
