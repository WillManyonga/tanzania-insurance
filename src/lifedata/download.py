"""Download the regulator's files listed in config/sources.csv, and discover newly published ones.

    python -m lifedata.download              # discover, then fetch anything missing
    python -m lifedata.download --no-discover

Each source row names a resolver:
  direct     the URL is the file
  wpdm       the URL is a WordPress Download Manager page (IRA Uganda); the file link is read from the page
  page_link  the URL is an HTML page (a news item); the first link matching link_pattern is the file

Discovery (config/country.json -> "discover") reads the regulator's listing pages, picks out links that
look like statistics files, works out their year and quarter, and appends any new ones to sources.csv.

Files are checked by their first bytes (workbook = PK or OLE, PDF = %PDF), so an error page is never
saved as data. data/raw/manifest.csv records the SHA-256 of every file used.
"""
import argparse
import datetime as dt
import html
import os
import re
import sys
import time
from urllib.parse import urljoin

import requests

from .common import CONFIG, RAW, country, read_csv, sha256, write_csv

SOURCES = os.path.join(CONFIG, "sources.csv")
MANIFEST = os.path.join(RAW, "manifest.csv")
UA = {"User-Agent": "Mozilla/5.0 (life-insurance data pipeline; +https://github.com/WillManyonga)"}
MAGIC = [(b"PK", "xlsx"), (b"\xd0\xcf\x11\xe0", "xls"), (b"%PDF", "pdf")]
SOURCE_FIELDS = ["kind", "year", "quarter", "resolver", "url", "link_pattern", "save_as", "note"]
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4}


def get(url, timeout=120):
    url = requests.utils.requote_uri(html.unescape(url))
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=timeout, allow_redirects=True)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 404, 410):
                return None
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    return None


def file_type(content):
    for magic, ext in MAGIC:
        if content and content.startswith(magic):
            return ext
    return None


def hrefs(page_html, base):
    for m in re.finditer(r"""(?:href|data-downloadurl)\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>|"""
                         r"""(?:href|data-downloadurl)\s*=\s*["']([^"']+)["']""", page_html, re.I | re.S):
        link = m.group(1) or m.group(3)
        text = re.sub(r"<[^>]+>", " ", m.group(2) or "")
        yield urljoin(base, html.unescape(link)), re.sub(r"\s+", " ", text).strip()


def resolve(s):
    """Return (content, ext, final_url) or (None, None, None)."""
    r = get(s["url"])
    if r is None:
        return None, None, None
    ext = file_type(r.content)
    if ext:
        return r.content, ext, r.url
    page = r.text
    if s["resolver"] == "wpdm":
        cands = [u for u, _ in hrefs(page, r.url) if "wpdmdl=" in u]
        ids = re.findall(r"wpdmdl=(\d+)", page)
        cands += [s["url"].split("?")[0] + f"?wpdmdl={i}" for i in ids]
    else:
        pat = re.compile(s.get("link_pattern") or r"\.(pdf|xlsx?)(\?|$)", re.I)
        cands = [u for u, _ in hrefs(page, r.url) if pat.search(u)]
    for u in dict.fromkeys(cands):
        rr = get(u)
        if rr is not None and file_type(rr.content):
            return rr.content, file_type(rr.content), rr.url
    return None, None, None


def save_path(s, ext, iso):
    if s.get("save_as"):
        base = s["save_as"].rsplit(".", 1)[0]
        return f"{base}.{ext}"
    q = f"_Q{s['quarter']}" if s["quarter"] else ""
    return f"{s['kind']}/{s['year']}/{iso}_{s['year']}{q}_{s['kind']}.{ext}"


def guess_period(text):
    t = text.upper().replace("-", " ").replace("_", " ")
    years = re.findall(r"(?<!\d)(20[0-4]\d|19[89]\d)(?!\d)", t)
    year = int(years[-1]) if years else None
    q = None
    m = re.search(r"\bQ(?:UARTER)?\s*([1-4])\b|\bQUARTER\s+([1-4])\b|\b([1-4])(?:ST|ND|RD|TH)\s+QUARTER\b", t)
    if m:
        q = int(next(g for g in m.groups() if g))
    m = re.search(r"\b(IV|III|II|I)\s*\.?\s*[ºO°]?\s*TRIMESTRE\b", t)
    if m:
        q = ROMAN[m.group(1)]
    if re.search(r"HALF\s*YEAR|\bH1\b|SEMESTRE", t) and q is None:
        q = 2
    return year, q


def discover(sources, cfg):
    have = {(s["kind"], str(s["year"]), str(s["quarter"])) for s in sources}
    added = []
    for d in cfg.get("discover", []):
        for listing in d["listing_urls"]:
            r = get(listing, timeout=60)
            if r is None:
                print("  listing not reachable:", listing)
                continue
            for url, text in hrefs(r.text, r.url):
                hay = f"{url} {text}"
                if not re.search(d["href_pattern"], url, re.I) or (d.get("must_match") and not re.search(d["must_match"], hay, re.I)):
                    continue
                if d.get("must_not_match") and re.search(d["must_not_match"], hay, re.I):
                    continue
                year, q = guess_period(text + " " + url)
                if not year or year < int(d.get("year_from", 2000)):
                    continue
                if d["kind"].startswith("quarterly") and not q:
                    continue
                qs = str(q) if d["kind"].startswith("quarterly") else ""
                key = (d["kind"], str(year), qs)
                if key in have:
                    continue
                have.add(key)
                added.append(dict(kind=d["kind"], year=year, quarter=qs, resolver=d["resolver"], url=url,
                                  link_pattern=d.get("link_pattern", ""), save_as="",
                                  note=f"discovered {dt.date.today()}: {text[:80]}"))
    return added


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-discover", action="store_true")
    a = ap.parse_args(argv)
    cfg = country()
    sources = read_csv(SOURCES)
    if not a.no_discover:
        new = discover(sources, cfg)
        if new:
            sources += new
            write_csv(SOURCES, sources, SOURCE_FIELDS)
        print(f"discovered {len(new)} new source(s)")
    old = {m["url"]: m for m in read_csv(MANIFEST)}
    rows, got, failed = [], 0, []
    for s in sources:
        prev = old.get(s["url"])
        path = prev and prev.get("path") and os.path.join(RAW, prev["path"])
        if not (path and os.path.exists(path)):
            content, ext, final = resolve(s)
            if not content:
                failed.append(f"{s['kind']} {s['year']} Q{s['quarter'] or '-'}: {s['url']}")
                rows.append(dict(kind=s["kind"], year=s["year"], quarter=s["quarter"], path="", status="missing",
                                 bytes="", sha256="", url=s["url"], file_url=""))
                continue
            rel = save_path(s, ext, cfg["iso3"])
            path = os.path.join(RAW, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content)
            got += 1
            prev = dict(path=rel, file_url=final)
        rows.append(dict(kind=s["kind"], year=s["year"], quarter=s["quarter"], path=prev["path"], status="ok",
                         bytes=os.path.getsize(path), sha256=sha256(path), url=s["url"], file_url=prev.get("file_url", "")))
    write_csv(MANIFEST, rows, ["kind", "year", "quarter", "path", "status", "bytes", "sha256", "url", "file_url"])
    print(f"downloaded {got}; {len(failed)} not available")
    for f in failed:
        print("  missing:", f)
    return 0  # missing files are reported, not fatal: regulators' links break and some periods were never published


if __name__ == "__main__":
    sys.exit(main())
