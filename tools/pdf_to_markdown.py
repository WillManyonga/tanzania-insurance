#!/usr/bin/env python3
"""Turn the regulator's PDF reports into searchable markdown, page by page, with the tables as markdown tables.

    python tools/pdf_to_markdown.py                      # convert reports whose PDF is new or changed
    python tools/pdf_to_markdown.py --force [name ...]   # convert again (all, or the named reports)

Reads   every PDF in data/raw
Writes  reports/<name>.md      one file a report, same name as the PDF; '## Page n' is the page of the PDF
        reports/tables.csv     every table: report, page, title, size, how it was read
        reports/checks.csv     every page: how it was read, and numbers in the PDF's text that are missing from the markdown
        reports/README.md      index of the reports

How a page is read
  text     the words come from the PDF itself
  ocr      the page is a picture: Tesseract reads the words, RapidOCR checks every figure
           (also pages whose text is garbled by a broken font)
  mixed    a page of text with a picture: the picture is read as above, the words are kept from the PDF
  checked  the tables come from reference/ocr_pages, which were read twice or by eye and proved by arithmetic
Tables with ruled lines are cut along the lines; tables without are rebuilt from the position of the words.
On read pages a figure followed by [?] is one the two engines read differently. Pictures inside a text page (charts) are read too.
Phone numbers and e-mail addresses are left out of the markdown (they are in the PDF).
Needs: pymupdf, opencv-python-headless, numpy, rapidocr-onnxruntime, and tesseract.
"""
import argparse, collections, csv, glob, hashlib, multiprocessing as mp, os, re, subprocess, sys, tempfile, unicodedata

import cv2
import numpy as np
import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW, OUT, REVIEWED = (os.path.join(ROOT, *p) for p in (("data", "raw"), ("reports",), ("reference", "ocr_pages")))
VERSION = "3"
TABLE_HEAD = ["report", "page", "printed_page", "title", "rows", "columns", "read", "shape"]
DPI = 300
NUM = re.compile(r"^(?:.*\d.*\[\?\]$)|^\[\?\]$|^[\(\[<\-–—+~]?\s*(?:TZS|TShs?\.?|USD|US\$|\$)?\s*[\-–]?\d[\d,.\s]*\s*%?[\)\]]?\*?$|^[\-–—]+%?$|^(?:n/?a|nil)$", re.I)
HEAD = re.compile(r"^(?:table|chart|exhibit|figure|graph|appendix|annex|form|jedwali|kielelezo|schedule)\b\s*[\dA-Z]", re.I)
SECTION = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2}){1,3}\.?|\d{1,2}\.0|chapter\s+\w+)\s*[:.]?\s+\S", re.I)
EMAIL = re.compile(r"\S*@\S+|\b\S+\.(?:co\.tz|com|or\.tz|go\.tz)/?\S*mail\S*", re.I)
PHONE = re.compile(r"(?<![\d,.])(?:\+|00)?255[\s\-]*\(?\d[\d\s\-/()]{6,}\d|(?<![\d,.])0[67]\d{2}[\s\-]?\d{3}[\s\-]?\d{3}(?!\d)")

W = collections.namedtuple("W", "x0 y0 x1 y1 t")


# ---------- words of a page ----------
def bad(ch):
    o = ord(ch)
    return (o < 32 and ch not in "\n\t\r") or 0x7f <= o <= 0xa0 and o != 0xa0 or 0x250 <= o < 0x400 or o in (0xad, 0xfffd) or 0xe000 <= o < 0xf000


ODD = re.compile(r"[!#$+<=>?@^`{|}~\\]|(?<=[A-Za-z])[&%\"(;:](?=[A-Za-z0-9])|[a-z][A-Z]{2,}[a-z]|^[^AEIOUYaeiouy\W\d_]{5,}$")


def odd(t):
    """A word that a garbled font has turned into other keyboard characters."""
    return len(t) > 2 and bool(ODD.search(t)) and "@" not in t[1:-1] and not re.fullmatch(r"[<>=+~$#]+[\d,.%]+[!?]?|\w+[!?]|(?:US|TZS)?\$[\d,.]*|[#+_=|]+", t)


def upright(doc, i):
    """The page on its own, turned so that most of its text reads left to right, with its clean words and garbled boxes."""
    p = doc[i]
    turn = 0
    dirs = collections.Counter()
    for b in p.get_text("dict", flags=0)["blocks"]:
        for l in b.get("lines", []):
            n = sum(len(s["text"].strip()) for s in l["spans"])
            m = p.rotation_matrix   # a page can carry its own rotation: judge the text as it is shown
            dx, dy = l["dir"][0] * m.a + l["dir"][1] * m.c, l["dir"][0] * m.b + l["dir"][1] * m.d
            dirs["up" if dy < -.7 else "down" if dy > .7 else "flat"] += n
    if dirs and (dirs["up"] + dirs["down"]) > dirs["flat"]:
        turn = 90 if dirs["up"] > dirs["down"] else -90
    return Sheet(p, turn), turn


class Sheet:
    """A page as it is shown, turned upright: its size, words and pictures in the turned coordinates."""

    def __init__(self, page, turn):
        self.page, self.turn = page, turn % 360
        w, h = page.rect.width, page.rect.height
        self.w, self.h = w, h
        self.rect = pymupdf.Rect(0, 0, h, w) if self.turn % 180 else pymupdf.Rect(0, 0, w, h)

    def box(self, b):
        r = pymupdf.Rect(b[:4]) * self.page.rotation_matrix
        r.normalize()
        w, h = self.w, self.h
        return {0: (r.x0, r.y0, r.x1, r.y1), 90: (h - r.y1, r.x0, h - r.y0, r.x1), 180: (w - r.x1, h - r.y1, w - r.x0, h - r.y0), 270: (r.y0, w - r.x1, r.y1, w - r.x0)}[self.turn]

    def words(self):
        return [self.box(w) + (w[4],) for w in self.page.get_text("words")]

    def images(self):
        return [(self.box(m["bbox"]), m["xref"]) for m in self.page.get_image_info(xrefs=True)]


def text_words(page):
    good, spoiled = [], []
    for x0, y0, x1, y1, t in page.words():
        w = W(x0, y0, x1, y1, t.replace("\xa0", " ").strip())
        if not w.t:
            continue
        if any(bad(c) for c in t):
            spoiled.append(w)
        elif y1 - y0 < 3 * (x1 - x0) + 14:   # leaves out stray vertical text, such as printers' slugs
            good.append(w)
    # two copies of the same word on top of each other (a shadow effect)
    seen, out = set(), []
    for w in good:
        k = (round(w.x0 / 2), round(w.y0 / 2), w.t)
        if k not in seen:
            seen.add(k)
            out.append(w)
    return out, spoiled


COARSE = {"TZA_2007_annual_report"}
COARSE_NOTE = "*Read by OCR, but this report was scanned too coarsely: in a test only 1 figure in 8 came out right. Use this page to find things, and take every figure from the PDF.*"
NOW = {}   # the page in hand: its file, number and turn


def raster(page, dpi):
    """Picture of the page as Poppler draws it (MuPDF swaps the glyphs of some broken fonts), turned upright."""
    if dpi not in NOW["pics"]:
        r = subprocess.run(["pdftoppm", "-gray", "-r", str(dpi), "-f", str(NOW["i"] + 1), "-l", str(NOW["i"] + 1), "-cropbox", NOW["path"]], capture_output=True)
        NOW["pics"][dpi] = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_GRAYSCALE)
    g = np.rot90(NOW["pics"][dpi], -(NOW["turn"] // 90) % 4)
    if NOW.get("tilt"):   # a page scanned at a slant
        H, B = g.shape
        g = cv2.warpAffine(g.copy(), cv2.getRotationMatrix2D((B / 2, H / 2), NOW["tilt"], 1), (B, H), flags=cv2.INTER_LINEAR, borderValue=255)
    h, w = int(round(page.rect.height * dpi / 72)), int(round(page.rect.width * dpi / 72))
    return (cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA) if g.shape != (h, w) else g).copy()


def tilt(page):
    """The slant of a scan in degrees: the turn that makes its lines of text sharpest."""
    g = raster(page, 100)
    ink = (g < 140).astype(np.uint8) * 255
    H, B = ink.shape
    ink[:, :int(.04 * B)] = ink[:, int(.96 * B):] = 0   # the edge of the paper

    def sharp(a):
        t = cv2.warpAffine(ink, cv2.getRotationMatrix2D((B / 2, H / 2), a, 1), (B, H))
        return float((np.diff((t > 0).sum(axis=1).astype(float)) ** 2).sum())

    best = max(np.arange(-3, 3.01, .25), key=sharp)
    best = max(np.arange(best - .2, best + .21, .1), key=sharp)
    return float(best) if abs(best) >= .15 and sharp(best) > 1.08 * sharp(0) else 0.


def rules(gray, dpi):
    """Masks of the horizontal and vertical ruled lines, including the edges between shaded cells."""
    b = cv2.adaptiveThreshold(255 - gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -6)
    n = int(dpi * .3)
    h = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, n), np.uint8))
    v = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((int(dpi * .13), 1), np.uint8))
    v = cv2.morphologyEx(cv2.morphologyEx(v, cv2.MORPH_CLOSE, np.ones((int(dpi * .05), 1), np.uint8)), cv2.MORPH_OPEN, np.ones((int(dpi * .22), 1), np.uint8))
    return h, v


def tess(img, psm):
    with tempfile.TemporaryDirectory() as d:
        cv2.imwrite(f"{d}/p.png", img)
        r = subprocess.run(["tesseract", f"{d}/p.png", "-", "--psm", str(psm), "--dpi", str(DPI), "-l", "eng", "tsv"], capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    out = []
    for l in r.stdout.splitlines()[1:]:
        c = l.split("\t")
        if len(c) == 12 and c[0] == "5" and c[11].strip() and float(c[10]) > (25 if len(c[11].strip()) > 3 else 45):
            x, y, w, h = map(int, c[6:10])
            s = 72 / DPI
            if re.search(r"\w|[\-–%&]", c[11]) and h < DPI and not (len(c[11].strip()) > 1 and h > 1.6 * w):   # a stack of digits is not a word
                out.append(W(x * s, y * s, (x + w) * s, (y + h) * s, c[11].strip()))
    return out


def overlap(a, b):
    w, h = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
    return max(0, w) * max(0, h) / max(1e-6, min((a.x1 - a.x0) * (a.y1 - a.y0), (b.x1 - b.x0) * (b.y1 - b.y0)))


RAPID = None
FIG = re.compile(r"^[(\[\-–]{0,2}\d{1,3}(?:,\d{3})*(?:\.\d+)?\s?%?[)\]]?$|^[(\-–]?\d+(?:\.\d+)?%?\)?$")


def second_look(g, words, box=None):
    """RapidOCR reads the same picture; every figure is compared."""
    global RAPID
    if RAPID is None:
        from rapidocr_onnxruntime import RapidOCR
        RAPID = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)
    k = 200 / DPI
    res, _ = RAPID(cv2.cvtColor(cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR))
    s = 72 / 200
    dig = lambda t: re.sub(r"\D", "", t)
    for b, t, c in res or []:
        t = t.strip().replace(" ", "") if re.fullmatch(r"[\d\s,.()%\-–]+", t.strip()) else t.strip()
        if not re.search(r"\d", t) or len(dig(t)) < .6 * len(re.sub(r"[\s,.()%\-–]", "", t)) or float(c) < .6:
            continue
        xs, ys = [q[0] * s for q in b], [q[1] * s for q in b]
        w = W(min(xs), min(ys), max(xs), max(ys), t)
        if w.y1 - w.y0 > 2 * (w.x1 - w.x0) + 10:
            continue
        hit = [q for q in words if overlap(q, w) > .5]
        if not hit:
            if FIG.match(t):
                words.append(w)
            continue
        one = join(sorted(hit, key=lambda q: q.x0))
        if dig(one) == dig(t) or not FIG.match(t) or len(dig(t)) < 2 and re.search(r"[A-Za-z]", one):
            continue
        wide = max(q.x1 for q in hit) - min(q.x0 for q in hit)
        if wide > 1.5 * (w.x1 - w.x0) or re.search(r"[A-Za-z]{3}", one) and len(one) > len(t) + 2:
            continue
        sure = not FIG.match(one.replace(" ", ""))   # the first reading is not a proper figure: take the second
        for q in hit:
            words.remove(q)
        if not sure and re.search(r"\d,\d{3}", t) and re.search(r"\d{4}", one):   # 1497 against 164,497: the one with its commas
            one = t
        words.append(w if sure else W(w.x0, w.y0, w.x1, w.y1, one.replace(" ", "") + "[?]"))
    return words


SMALL = set("a i of to in by on at is as an or no we it be up vs co re so do go if my us he am pm dr mr ms ltd na wa ya za la no. co. st nd rd th (t) (z) tz".split())


def alone(crop, narrow):
    """One digit alone is hard to read: show it three times in a row and accept it only if it comes back that way."""
    gap = np.full((crop.shape[0], 7), 255, np.uint8)
    for k in (1, 1.6, .75):
        img = cv2.resize(np.hstack([crop, gap] * 3), None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        res = RAPID.text_recognizer([cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)])[0]
        t = unicodedata.normalize("NFKC", res[0][0]) if res else ""
        t = t.replace(" ", "").translate(str.maketrans("OoQlI|i", "0001111"))
        if t and len(t) % 3 == 0 and t == t[:len(t) // 3] * 3 and (not narrow or len(t) == 3):
            return t[:len(t) // 3]
        if narrow and len(t) in (2, 4) and len(set(t)) == 1:
            return t[0]
    return ""


def leftovers(clean, words):
    """Lone digits are easily skipped, or read as letters: read every small mark that no word covers."""
    k = DPI / 72
    ink = (clean < 150).astype(np.uint8)
    doubt = [w for w in words if len(w.t) == 1 and w.t.isdigit() or len(w.t) <= 2 and not re.search(r"\d", w.t) and re.search(r"\w", w.t) and w.t.lower() not in SMALL]
    sure = [w for w in words if w not in doubt]
    for w in sure:
        ink[max(0, int(w.y0 * k) - 4):int(w.y1 * k) + 4, max(0, int(w.x0 * k) - 4):int(w.x1 * k) + 4] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(ink, np.ones((3, 13), np.uint8)))
    got, unread = [], []
    boxes = [(x, y, w, h) for x, y, w, h, area in st[1:].tolist() if 16 <= h <= 60 and 8 <= w <= 260 and area > 60]
    if len(boxes) <= 250:
        for x, y, w, h in boxes:
            t = alone(clean[max(0, y - 10):y + h + 10, x:x + w], w < .8 * h)
            if FIG.match(t):
                got.append(W(x / k, y / k, (x + w) / k, (y + h) / k, t))
            elif h >= 18 and h <= 42 and w <= 45:
                unread.append(W(x / k, y / k, (x + w) / k, (y + h) / k, "[?]"))
    # a single digit the second reading could not confirm keeps a question mark
    keep = [w._replace(t=w.t + "[?]") if w.t.isdigit() else w for w in doubt if not any(overlap(w, q) > .3 for q in got)]
    unread = [u for u in unread if not any(overlap(u, q) > .2 for q in keep + got)]
    return sure + keep + got + (unread if len(unread) <= 40 else [])


def ocr_words(page, clip=None):
    g = raster(page, DPI)
    if clip:
        k = DPI / 72
        keep = np.full_like(g, 255)
        a, b, c, d = (max(0, int(q * k)) for q in clip)
        keep[b:d, a:c] = g[b:d, a:c]
        g = keep
    h, v = rules(g, DPI)
    clean = g.copy()
    v = cv2.morphologyEx(v, cv2.MORPH_OPEN, np.ones((int(DPI * .42), 1), np.uint8))   # the uprights of large letters are not rules
    clean[cv2.dilate(h | v, np.ones((3, 3), np.uint8)) > 0] = 255
    a = tess(clean, 3)
    for w in tess(clean, 11):   # sparse mode finds single table cells that the first pass skips
        if not any(overlap(w, x) > .3 for x in a if abs(x.y0 - w.y0) < 30):
            a.append(w)
    # white text on dark header cells
    dark = (g < 140).astype(np.uint8) * 255
    dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((45, 90), np.uint8))
    if dark.mean() > .8:
        inv = np.where(cv2.dilate(dark, np.ones((15, 15), np.uint8)) > 0, 255 - g, 255).astype(np.uint8)
        a = [w for w in a if dark[min(dark.shape[0] - 1, int((w.y0 + w.y1) / 2 * DPI / 72)), min(dark.shape[1] - 1, int((w.x0 + w.x1) / 2 * DPI / 72))] == 0] + tess(inv, 11)
    a = leftovers(clean, second_look(g, a))
    return [w for w in a if not (w.y1 - w.y0 > 4 * (w.x1 - w.x0) + 6)]


def orientation(page):
    g = raster(page, 150)
    with tempfile.TemporaryDirectory() as d:
        cv2.imwrite(f"{d}/p.png", g)
        r = subprocess.run(["tesseract", f"{d}/p.png", "-", "--psm", "0", "--dpi", "150"], capture_output=True, text=True)
    m = re.search(r"Rotate: (\d+)", r.stdout)
    c = re.search(r"Orientation confidence: ([\d.]+)", r.stdout)
    return int(m.group(1)) if m and c and float(c.group(1)) > 1.5 else 0


# ---------- lines and cells ----------
def to_lines(words):
    """Words grouped into printed lines, top to bottom, each left to right."""
    lines = []
    for w in sorted(words, key=lambda w: ((w.y0 + w.y1) / 2, w.x0)):
        m, h = (w.y0 + w.y1) / 2, w.y1 - w.y0
        for l in reversed(lines[-6:]):
            if abs(l["m"] - m) < .45 * min(max(h, 4), l["h"]):
                l["w"].append(w)
                n = len(l["w"])
                l["m"] += (m - l["m"]) / n
                l["h"] += (max(h, 4) - l["h"]) / n
                break
        else:
            lines.append(dict(m=m, h=max(h, 4), w=[w]))
    for l in lines:
        l["w"].sort(key=lambda w: w.x0)
    return sorted(lines, key=lambda l: l["m"])


def join(ws):
    """Text of words that share a cell or a line; words that touch are one word."""
    out = ""
    last = None
    for w in ws:
        gap = last is not None and w.x0 - last.x1 > .12 * (last.y1 - last.y0)
        out += (" " if gap or last is not None and not (out[-1:].isdigit() or w.t[0] in ",.)%") else "") + w.t
        last = w
    return re.sub(r"\s+", " ", out).strip()


def cells(line, k=.95):
    """A line cut where the gap between words is wide."""
    seg = [[line["w"][0]]]
    for w in line["w"][1:]:
        a = seg[-1][-1]
        both = NUM.match(a.t) and NUM.match(w.t) and len(w.t) > 1
        if w.x0 - a.x1 > (.45 if both else k) * line["h"]:
            seg.append([w])
        else:
            seg[-1].append(w)
    if len(seg) >= 3:   # a justified line of prose has wide but even gaps
        gaps = [b[0].x0 - a[-1].x1 for a, b in zip(seg, seg[1:])]
        words = sum(not NUM.match(join(q)) for q in seg)
        if max(gaps) < 2.2 * line["h"] and words >= .6 * len(seg) and sum(len(q) for q in seg) < 2.6 * len(seg):
            seg = [line["w"]]
    return [(s[0].x0, s[-1].x1, join(s)) for s in seg]


def tidy(rows):
    rows = [[re.sub(r"(?<=\d), (?=\d{3}\b)", ",", c.strip()) if NUM.match(c.strip()) else c.strip() for c in r] for r in rows]
    rows = [r for r in rows if any(c and c != "[?]" for c in r)]
    if not rows:
        return []
    keep = [j for j in range(len(rows[0])) if any(r[j] for r in rows)]
    return [[r[j] for j in keep] for r in rows]


# ---------- ruled tables ----------
def positions(mask, axis, lo, tol):
    s = (mask > 0).sum(axis=axis)
    idx = np.where(s > lo)[0]
    out = []
    for i in idx:
        if out and i - out[-1][-1] <= tol:
            out[-1].append(i)
        else:
            out.append([i])
    return [int(np.average(g, weights=s[g])) for g in out]


def ruled(page, words):
    """[(bbox, rows)] for every table drawn with lines."""
    dpi = 150
    g = raster(page, dpi)
    h, v = rules(g, dpi)
    s = 72 / dpi
    net = cv2.dilate(h | v, np.ones((5, 5), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(net)
    found = []
    for x, y, w, hh, area in sorted(st[1:].tolist(), key=lambda q: -q[2] * q[3]):
        if w < dpi * 1.2 or hh < dpi * .3 or w * hh > .97 * g.size:
            continue
        if any(x >= a and y >= b and x + w <= a + c and y + hh <= b + d for a, b, c, d in [f[2] for f in found]):
            continue
        hm, vm = h[y:y + hh, x:x + w], v[y:y + hh, x:x + w]
        ys, xs = positions(hm, 1, .25 * w, 5), positions(vm, 0, min(.25 * hh, dpi * .5), 6)
        if len(ys) < 3 or len(xs) < 3:
            continue
        inside = [q for q in words if x * s - 2 < (q.x0 + q.x1) / 2 < (x + w) * s + 2 and y * s - 2 < (q.y0 + q.y1) / 2 < (y + hh) * s + 2]
        if xs[0] > .04 * w and any(q.x1 < (x + xs[0]) * s for q in inside):
            xs = [0] + xs
        if xs[-1] < .96 * w and any(q.x0 > (x + xs[-1]) * s for q in inside):
            xs = xs + [w]
        ys = ([0] if ys[0] > .15 * dpi else []) + ys + ([hh] if hh - ys[-1] > .15 * dpi else [])
        R, C = len(ys) - 1, len(xs) - 1
        used = {id(q) for f in found for q in f[3]}
        if sum(id(q) in used for q in inside) > .3 * len(inside):
            continue
        if C < 2 or R * C > 6000 or not inside:
            continue
        # neighbouring cells are one cell where no line is drawn between them
        par = list(range(R * C))

        def root(a):
            while par[a] != a:
                a = par[a]
            return a

        vd, hd = cv2.dilate(vm, np.ones((1, 9), np.uint8)), cv2.dilate(hm, np.ones((9, 1), np.uint8))
        for i in range(R):
            for j in range(C):
                if j + 1 < C:
                    q = vd[ys[i] + 3:max(ys[i] + 4, ys[i + 1] - 3), xs[j + 1]]
                    if (q > 0).mean() < .5:
                        par[root(i * C + j + 1)] = root(i * C + j)
                if i + 1 < R:
                    q = hd[ys[i + 1], xs[j] + 3:max(xs[j] + 4, xs[j + 1] - 3)]
                    if (q > 0).mean() < .5:
                        par[root((i + 1) * C + j)] = root(i * C + j)
        box = collections.defaultdict(list)
        for q in inside:
            cx, cy = ((q.x0 + q.x1) / 2 / s - x, (q.y0 + q.y1) / 2 / s - y)
            i, j = int(np.clip(np.searchsorted(ys, cy) - 1, 0, R - 1)), int(np.clip(np.searchsorted(xs, cx) - 1, 0, C - 1))
            box[root(i * C + j)].append((i, j, q))
        # a cell that swallowed several columns means the lines do not carry the table
        wide = sum(1 for m in box.values() if len({j for _, j, _ in m}) > 1 and sum(bool(NUM.match(q.t)) for *_, q in m) > 2)
        if wide > .3 * len(box):
            continue
        grid = [[[] for _ in range(C)] for _ in range(R)]
        for m in box.values():
            top, left = min(i for i, _, _ in m), min(j for _, j, _ in m)
            grid[top][left] += [q for *_, q in m]
        rows = []
        for r in grid:
            rows += split_band(r)
        rows = tidy(rows)
        if len(rows) >= 2 and len(rows[0]) >= 2:
            found.append(((x * s, y * s, (x + w) * s, (y + hh) * s), rows, (x, y, w, hh), inside))
    return [(b, r, i) for b, r, _, i in found]


def split_band(r):
    """One ruled band can hold several printed rows (no line between them): cut it where a column has a number on each."""
    all_w = [q for c in r for q in c]
    if not all_w:
        return []
    L = to_lines(all_w)
    col = {id(q): j for j, c in enumerate(r) for q in c}
    per = [[[q for q in l["w"] if col[id(q)] == j] for j in range(len(r))] for l in L]
    stack = [sum(bool(p[j]) and bool(NUM.match(join(p[j]))) for p in per) for j in range(len(r))]
    if len(L) < 2 or max(stack[1:] or [0]) < 2 or sum(1 for n in stack if n >= 2) < min(2, sum(bool(c) for c in r) - 1):
        return [[" ".join(filter(None, (join(p[j]) for p in per))) for j in range(len(r))]]
    out = []
    for p in per:
        t = [join(c) for c in p]
        if out and sum(map(bool, t)) == 1 and t[0] and not any(NUM.match(c) for c in t) and t[0][:1].islower():
            out[-1][0] += " " + t[0]
        else:
            out.append(t)
    return out


# ---------- tables without lines ----------
def unruled(lines):
    """Cut the lines of a page into runs of table rows and runs of text: [('table', rows, lines) | ('text', lines)]."""
    info = []
    for l in lines:
        c = cells(l)
        n = sum(bool(NUM.match(t)) for *_, t in c)
        info.append((c, n, len(c) >= 2 and n >= max(1, .34 * (len(c) - 1)) or len(c) >= 4))
    runs, i = [], 0
    while i < len(lines):
        if not info[i][2]:
            runs.append(["text", [i]])
            i += 1
            continue
        j = i
        while j + 1 < len(lines):
            nxt = next((k for k in range(j + 1, min(j + 4, len(lines))) if info[k][2]), None)
            if nxt is None or lines[nxt]["m"] - lines[j]["m"] > 5.5 * lines[j]["h"] or any(len(join(lines[k]["w"])) > 90 for k in range(j + 1, nxt)):
                break
            j = nxt
        runs.append(["table", list(range(i, j + 1))])
        i = j + 1
    out = []
    for kind, ix in runs:
        good = [k for k in ix if info[k][2]]
        if kind == "table" and (sum(info[k][1] > 0 for k in good) < .5 * len(good) or len(good) < 2 or max(len(info[k][0]) for k in good) < 2 or sum(info[k][1] for k in good) < 2):
            kind = "text"
        if kind == "text":
            if out and out[-1][0] == "text":
                out[-1][1].extend(lines[k] for k in ix)
            else:
                out.append(("text", [lines[k] for k in ix]))
            continue
        # header lines just above: short pieces lying over the columns
        body = [info[k][0] for k in good]
        width = (min(c[0][0] for c in body), max(c[-1][1] for c in body))
        head = []
        while out and out[-1][0] == "text" and out[-1][1] and len(head) < 4:
            l = out[-1][1][-1]
            c = cells(l)
            near = lines[ix[0]]["m"] - (head[0]["m"] if head else 0) if False else (head[0] if head else lines[ix[0]])["m"] - l["m"]
            if near > 3 * l["h"] or HEAD.match(join(l["w"])) or len(c) < 2 or any(len(t) > 45 for *_, t in c) or c[0][0] < width[0] - 60:
                break
            head.insert(0, out[-1][1].pop())
        rows = grid_from_cells([cells(l) for l in head] + [info[k][0] for k in ix], len(head))
        out.append(("table", rows, head + [lines[k] for k in ix]))
    return [r for r in out if r[1]]


def grid_from_cells(rows, nhead):
    """Columns are the clusters of cells that overlap from side to side; numbers decide, as they sit under each other."""
    spans = []
    data = sorted(((x0, x1) for r in rows[nhead:] for x0, x1, t in r if NUM.match(t)), key=lambda q: q[1])
    for x0, x1 in data:
        for s in spans:
            lo, hi = min(s[1], x1) - max(s[0], x0), min(s[1] - s[0], x1 - x0)
            if lo > .35 * max(hi, 1) or lo >= 0 and abs(s[1] - x1) < 3:
                s[2].append((x0, x1))
                s[0], s[1] = float(np.median([a for a, _ in s[2]])), float(np.median([b for _, b in s[2]]))
                break
        else:
            spans.append([x0, x1, [(x0, x1)]])
    for r in rows[nhead:]:   # columns of words (names, classes)
        for x0, x1, t in r:
            if not NUM.match(t) and not any(min(s[1], x1) - max(s[0], x0) > 0 for s in spans):
                spans.append([x0, x1, [(x0, x1)]])
    spans.sort()
    merged = []
    for s in spans:
        if merged and min(merged[-1][1], s[1]) - max(merged[-1][0], s[0]) > .5 * min(merged[-1][1] - merged[-1][0], s[1] - s[0]):
            merged[-1][0], merged[-1][1] = min(merged[-1][0], s[0]), max(merged[-1][1], s[1])
        else:
            merged.append([s[0], s[1]])
    out = []
    for r in rows:
        line = [""] * len(merged)
        for x0, x1, t in r:
            ov = [min(b, x1) - max(a, x0) for a, b in merged]
            j = int(np.argmax(ov)) if max(ov) > 0 else int(np.argmin([min(abs(a - x1), abs(x0 - b)) for a, b in merged]))
            if not NUM.match(t):   # a wide label starts where its left edge is
                j = next((q for q, o in enumerate(ov) if o > 0), j)
            line[j] = (line[j] + " " + t).strip()
        out.append(line)
    # lines of a header that share columns become one header row
    return tidy(out)


# ---------- markdown ----------
def clean(t):
    t = t.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("\x00", "")
    t = re.sub(r"(?:^|\s)\[\?\](?=\s|$)", " ", t) if len(t) > 3 else t   # an unread speck in a line of text
    t = PHONE.sub("[phone in PDF]", EMAIL.sub("[e-mail in PDF]", t))
    return re.sub(r"\s+", " ", t).strip()


def mask(t):
    return PHONE.sub("[phone in PDF]", EMAIL.sub("[e-mail in PDF]", t)).replace("\ufb01", "fi").replace("\ufb02", "fl")


def md_table(rows):
    rows = [[clean(c).replace("|", "\\|") for c in r] for r in rows]
    n = 0
    while n < min(4, len(rows) - 1) and not any(re.search(r"\d{1,3},\d{3}|\d\.\d|^\(?\d+\)?%?$|^-$", c) and not re.fullmatch(r"(?:19|20)\d\d", c) for c in rows[n][1:]):
        n += 1
        if n >= 1 and rows[n][0] and sum(map(bool, rows[n])) > .6 * len(rows[n]) and sum(map(bool, rows[n - 1])) > .6 * len(rows[n]):
            break
    n = max(n, 1)
    head = [" ".join(filter(None, (rows[i][j] for i in range(n)))) for j in range(len(rows[0]))]
    out = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    return "\n".join(out + ["| " + " | ".join(r) + " |" for r in rows[n:]])


def paragraphs(lines, size, wide=1.9):
    """Lines of text joined into headings and paragraphs; side-by-side columns are kept apart."""
    segs = []
    for l in lines:
        for ws in split_wide(l, wide):
            segs.append((l["m"], l["h"], ws[0].x0, ws[-1].x1, join(ws)))
    blocks = []
    for m, h, x0, x1, t in segs:
        for b in reversed(blocks[-8:]):
            if 0 < m - b["m"] < 1.9 * max(h, b["h"]) and min(b["x1"], x1) - max(b["x0"], x0) > .5 * min(b["x1"] - b["x0"], x1 - x0) and abs(h - b["h"]) < .3 * max(h, b["h"]):
                if re.match(r"^(?:[•·●▪○✓–-]|\(?[ivx]{1,4}[.)]|\(?[a-z][.)]|\d{1,2}[.)])\s", t) or HEAD.match(t) or SECTION.match(t) or HEAD.match(b["t"][-1]) and t[:1].isupper() and len(b["t"][-1]) < 60 and not t.isupper():
                    continue
                b["t"].append(t)
                b.update(m=m, x0=min(b["x0"], x0), x1=max(b["x1"], x1))
                break
        else:
            blocks.append(dict(m=m, top=m, h=h, x0=x0, x1=x1, t=[t]))
    out = []
    for b in blocks:
        t = ""
        for s in b["t"]:
            t = t[:-1] + s if re.search(r"[a-z]-$", t) and s[:1].islower() else (t + " " + s).strip()
        t = clean(t)
        if not re.search(r"\w", t):
            continue
        short = len(t) < 160 and not t.endswith((".", ";", ","))
        if HEAD.match(t) and len(t) < 260 and not re.search(r"\b(?:below|above|shows?|presents?|provides?|indicates?|highlights?|summari[sz]es?|gives?|depicts?|illustrates?)\b", t):
            out.append((b["top"], b["x0"], "cap", t))
        elif short and (SECTION.match(t) or b["h"] > 1.3 * size and re.search(r"[A-Za-z]{3}", t)):
            out.append((b["top"], b["x0"], "head", t))
        else:
            out.append((b["top"], b["x0"], "p", t))
    return out


def split_wide(l, wide=1.9):
    out = [[l["w"][0]]]
    for w in l["w"][1:]:
        if w.x0 - out[-1][-1].x1 > wide * l["h"]:
            out.append([w])
        else:
            out[-1].append(w)
    return out


def gutter(lines, width):
    """Text set in two columns: [(top, bottom, x)] where the right-hand column starts."""
    starts = []
    for l in lines:
        for x0, x1, t in cells(l):
            if x0 > .28 * width and len(t) > 22 and not NUM.match(t) and " " in t:
                starts.append((x0, l["m"], l["h"]))
    out = []
    for x in sorted({round(s[0]) for s in starts}):
        near = sorted((m, h) for x0, m, h in starts if abs(x0 - x) < 4)
        run = []
        for m, h in near + [(1e9, 1)]:
            if run and m - run[-1][0] > 6 * h:
                if len(run) >= 6:
                    a, b = run[0][0] - run[0][1], run[-1][0] + run[-1][1]
                    inside = [l for l in lines if a < l["m"] < b]
                    cross = sum(any(w.x0 < x - 5 and w.x1 > x + 2 for w in l["w"]) for l in inside)
                    both = sum(l["w"][0].x0 < x - 20 for l in inside)
                    if cross <= .1 * len(inside) and both >= 3 and not any(p < b and q > a for p, q, _ in out):
                        out.append((a, b, x - 4))
                run = []
            run.append((m, h))
    return out


def sides(l, cols):
    for a, b, x in cols:
        if a < l["m"] < b:
            return [w for w in l["w"] if w.x0 < x], [w for w in l["w"] if w.x0 >= x]
    return l["w"], []


def wordy(rows):
    c = [x for r in rows for x in r if x]
    return sum(bool(NUM.match(x)) for x in c) < .3 * len(c)


def as_laid_out(lines):
    """Labels and figures of a chart: no columns to speak of, so they are kept where they stand on the page."""
    x0 = min(l["w"][0].x0 for l in lines)
    wide = float(np.median([(w.x1 - w.x0) / len(w.t) for l in lines for w in l["w"]])) or 5
    out = []
    for l in lines:
        t = ""
        for a, b, c in cells(l):
            t = t.ljust(int((a - x0) / wide)) + (" " if t and len(t) >= int((a - x0) / wide) else "") + c
        out.append(t.rstrip())
    return "\n".join(out)


def reviewed(year, page):
    """The tables already read twice or by eye, kept in reference/ocr_pages as aligned text."""
    f = os.path.join(REVIEWED, str(year), f"p{page:03d}.txt")
    if not os.path.exists(f):
        return None
    L = open(f, encoding="utf-8").read().rstrip().split("\n")
    note, parts, block = L[0].strip("[] "), [], []

    def flush():
        if len(block) >= 2:
            rows = []
            for i, s in enumerate(block):
                rows.append([(m.start() * 5., m.end() * 5., m.group()) for m in re.finditer(r"\S+(?: \S+)*", s)])
            if max(map(len, rows)) >= 2:
                parts.append(("table", grid_from_cells(rows, 1)))
                block.clear()
                return
        parts.extend(("p", s.strip()) for s in block)
        block.clear()

    for s in L[1:]:
        if len(re.findall(r"\S+(?: \S+)*", s)) < 2:
            if s.strip() and block and len(block) > 1 and re.match(r"\S", s):   # a row label without figures
                block.append(s)
                continue
            flush()
            if s.strip():
                parts.append(("p", s.strip()))
        else:
            block.append(s)
    flush()
    return note, parts


TAB = ("table", "pictable")
_COMMON = {}


def common(doc):
    """Pictures that come back page after page: logos and frames."""
    if doc.name not in _COMMON:
        n = collections.Counter(x for p in doc for x in {q[0] for q in p.get_images()})
        _COMMON[doc.name] = {x for x, k in n.items() if k > 4}
    return _COMMON[doc.name]


def numbers(t):
    return collections.Counter(re.sub(r"\D", "", x) for x in re.findall(r"\d[\d,.]*", t) if len(re.sub(r"\D", "", x)) >= 3)


def settle(w, good):
    a = re.sub(r"\D", "", w.t)
    if len(a) < 2 or re.search(r"[A-Za-z]", w.t):
        return w
    for q in good:
        if abs(q.y0 - w.y0) < 12 and overlap(w, q) > .5 and FIG.match(q.t):
            b = re.sub(r"\D", "", q.t)
            if len(b) == len(a) and sum(x == y for x, y in zip(a, b)) >= .5 * len(a):
                return W(*w[:4], q.t)
    return w


def one_page(arg):
    path, i, year = arg
    doc = pymupdf.open(path)
    page, turn = upright(doc, i)
    NOW.clear()
    NOW.update(path=path, i=i, turn=turn, pics={})
    good, spoiled = text_words(page)
    solid = sum(len(w.t) for w in good)
    lost = sum(len(w.t) for w in spoiled)
    strange = sum(odd(w.t) for w in good)
    plain = [w.t for w in good if not re.fullmatch(r"[\d\W]*\d[\d\W]*|[-–—•·●▪➢✓/&|._…]+|[aAIi]", w.t)]
    specks = sum(len(t) == 1 or not re.search(r"[A-Za-z]", t) for t in plain)
    garbled = len(plain) > 25 and specks > .2 * len(plain) or lost > .02 * (solid + lost) and lost > 4 or strange > max(5, .06 * len(good))
    images = sum(abs(pymupdf.Rect(b) & page.rect) for b, _ in page.images()) / abs(page.rect)
    how, words = "text", good
    if garbled or solid < 150 or images > .3 and solid < 700:
        g = raster(page, 60)
        if solid < 150 and g.std() < 3 and solid == 0:
            return dict(page=i + 1, how="blank", parts=[], words=[], h=page.rect.height, missing=[], size=10)
        keep = turn
        if solid < 150:
            r = orientation(page)
            if r:
                page = Sheet(page.page, turn + r)
                NOW["turn"] = turn + r
                good, _ = text_words(page)
            if images > .5 and not good:
                NOW["tilt"] = tilt(page)
                good, _ = text_words(page)
                keep = turn + r
        found = ocr_words(page)
        if garbled:   # read it all; the PDF's own figures settle the ones that are close
            words = [settle(w, good) for w in found]
            how = "ocr"
            good = []
        else:
            words = good + [w for w in found if not any(overlap(w, q) > .35 for q in good if abs(q.y0 - w.y0) < 40)]
            how = "ocr" if solid < 150 else "mixed" if len(words) > len(good) + 3 else "text"
    pics = []
    if how == "text":   # charts and other pictures inside a page of text
        for b, xref in page.images():
            b = pymupdf.Rect(b) & page.rect
            if b.is_empty or not .04 < abs(b) / abs(page.rect) < .9 or xref in common(doc) or b.width < 100 or b.height < 60:
                continue
            if sum(b.x0 < (w.x0 + w.x1) / 2 < b.x1 and b.y0 < (w.y0 + w.y1) / 2 < b.y1 for w in good) > 4 or any(abs(b & q) > .5 * abs(b) for q, _ in pics):
                continue
            ws = [w for w in ocr_words(page, b) if len(re.sub(r"\W", "", w.t)) > 1 or w.t.isdigit()]
            if sum(len(re.sub(r"\W", "", w.t)) >= 3 for w in ws) >= 4:
                pics.append((b, ws))
    before = numbers("\n".join(w.t for w in good))
    rev = reviewed(year, i + 1) if "annual_report" in path else None
    size = float(np.median([w.y1 - w.y0 for w in words])) if words else 10
    items = []
    left = words
    for box, rows, inside in ruled(page, words) if words else []:
        ids = {id(w) for w in inside}
        left = [w for w in left if id(w) not in ids]
        num = sum(bool(NUM.match(c)) for r in rows for c in r)
        if len(rows) * len(rows[0]) <= 4 and not num:   # a boxed heading, not a table
            items.append((box[1], box[0], "p", clean(" ".join(c for r in rows for c in r if c))))
        elif doubtful(rows) and sum(not c for r in rows for c in r) > .68 * len(rows) * len(rows[0]):   # a chart in a frame
            items.append((box[1], box[0], "layout", as_laid_out(to_lines(inside))))
        else:
            items.append((box[1], box[0], "table", rows))
    tops = sorted(t[0] for t in items if t[2] == "table")
    # text between ruled tables is read on its own, so that rows are not joined across a table
    groups = collections.defaultdict(list)
    lines = to_lines(left)
    cols = gutter(lines, page.rect.width)
    for l in lines:
        n = sum(t < l["m"] for t in tops)
        for side, ws in enumerate(sides(l, cols)):
            if ws:
                groups[(n, side)].append(dict(m=l["m"], h=l["h"], w=ws))
    for _, ls in sorted(groups.items()):
        for run in unruled(ls):
            if run[0] == "table" and doubtful(run[1]) and wordy(run[1]):   # justified prose, spaced out like columns
                items += paragraphs([dict(l, w=l["w"]) for l in run[2]], size, 4)
            elif run[0] == "table":
                kind, val = ("layout", as_laid_out(run[2])) if doubtful(run[1]) else ("table", run[1])
                items.append((run[2][0]["m"], run[2][0]["w"][0].x0, kind, val))
            else:
                items += paragraphs(run[1], size)
    for b, ws in pics:
        tab, L = [], to_lines(ws)
        for run in unruled(L):
            if run[0] == "table":
                kind, val = ("layout", as_laid_out(run[2])) if doubtful(run[1]) else ("pictable", run[1])
                items.append((b.y0 + run[2][0]["m"] / 1000, b.x0, kind, val))
            else:
                items.append((b.y0 + run[1][0]["m"] / 1000, b.x0, "pic", " / ".join(filter(None, (clean(join(l["w"])) for l in run[1])))))
    def place(t):
        for a, b, x in cols:
            if a < t[0] < b:
                return (a, t[1] >= x, round(t[0] / 3), t[0] if t[2][:3] == "pic" else 0, t[1])
        return (t[0], False, round(t[0] / 3), t[0] if t[2][:3] == "pic" else 0, t[1])

    items.sort(key=lambda t: (round(place(t)[0] / 3),) + place(t)[1:])
    if how in ("ocr", "mixed"):   # specks and frames read as letters
        items = [t for t in items if t[2] == "table" or t[2] == "layout" and 2 * t[3].count("[?]") < len(t[3].split()) or t[2] != "layout" and len(re.sub(r"[\W_]", "", t[3])) > 2 or t[3].strip().isdigit()]
    if rev:
        how = "checked"
        items = [t for t in items if t[2] not in ("table", "layout") and not (t[2] == "p" and sum(c.isdigit() for c in t[3]) > .3 * len(t[3]))]
        items += [(1e6 + n, 0, k, v) for n, (k, v) in enumerate(rev[1])]
    after = numbers("\n".join(t[3] if t[2] not in TAB else "\n".join(" ".join(r) for r in t[3]) for t in items))
    # numbers split over cells or joined are found by their digits
    blob = re.sub(r"\D", "", " ".join(t[3] if t[2] not in TAB else " ".join(" ".join(r) for r in t[3]) for t in items))
    miss = [] if rev else [n for n, k in (before - after).items() if n not in blob]
    return dict(page=i + 1, how=how, parts=[t[2:] + (t[0],) for t in items], h=page.rect.height, missing=miss, size=size, numbers=sum(before.values()), note=rev[0] if rev else "")


def running(pages):
    """Headers and footers: short text at the top or bottom that comes back page after page."""
    seen = collections.Counter()
    key = lambda t: re.sub(r"[\d\W_]+", "", (t if isinstance(t, str) else " ".join(c for r in t for c in r)).lower())[:60]
    size = lambda t: len(t if isinstance(t, str) else " ".join(c for r in t for c in r))
    for p in pages:
        seen.update({key(v) for k, v, y in p["parts"] if (y < .13 * p["h"] or y > .87 * p["h"]) and size(v) < 220})
    many = max(4, .08 * len(pages))
    for p in pages:
        out = []
        for k, v, y in p["parts"]:
            edge = y < .13 * p["h"] or .87 * p["h"] < y < 1e5
            if edge and size(v) < 220 and k != "pic" and (seen[key(v)] >= many and key(v) or k in ("p", "head") and re.fullmatch(r"[\W_]*(?:page)?\s*(\d{1,3}|[ivxl]+)[\W_]*", v, re.I) or k == "p" and re.search(r"\.indd", v)):
                v = v if isinstance(v, str) else " ".join(c for r in v for c in r)
                m = re.search(r"(?<![\d./])(\d{1,3}|\b[ivxl]{1,6}\b)(?![\d./])", re.sub(r"(?:31|30)\s?(?:st|th)?\s+\w+\s+20\d\d|20\d\d|\S*\.indd.*", "", v))
                if m and not p.get("printed"):
                    p["printed"] = m.group(1)
                continue
            out.append((k, v))
        p["parts"] = out


def convert(path, pool):
    name = os.path.splitext(os.path.basename(path))[0]
    year = re.search(r"TZA_(\d{4})", name).group(1)
    n = pymupdf.open(path).page_count
    pages = pool.map(one_page, [(path, i, year) for i in range(n)], chunksize=2)
    running(pages)
    glued = lambda t: re.sub(r"((?:\b|[A-Za-z])f[il]) (?=[a-z])", r"\1", t)   # "fi nance": the printer's joined letters, split by the PDF
    split = len(re.findall(r"\bfi [a-z]", " ".join(v for p in pages for k, v in p["parts"] if k not in TAB))) > 8
    if split:
        for p in pages:
            p["parts"] = [(k, [[glued(c) for c in r] for r in v] if k in TAB else glued(v)) for k, v in p["parts"]]
    meta = META(path, name)
    cap, tables, body = "", [], []
    for p in pages:
        body.append(f"\n## Page {p['page']}" + (f" (printed {p['printed']})" if p.get("printed") else "") + "\n")
        if p["how"] in ("ocr", "mixed", "checked"):
            body.append({"ocr": "*Read by OCR (the page is a picture, or its text is garbled): check figures against the PDF, above all those marked [?].*", "mixed": "*Partly read by OCR (a picture on the page): check figures against the PDF, above all those marked [?].*",
                         "checked": f"*Tables from the checked copy. {p['note']}.*"}[p["how"]] + "\n")
            if p["how"] == "ocr" and name in COARSE:
                body[-1] = COARSE_NOTE + "\n"
        if not p["parts"]:
            body.append("*(no text)*\n")
        near = ""
        for k, v in p["parts"]:
            if k in TAB:
                if k == "pictable":
                    body.append("*Table in a picture, read by OCR:*\n")
                title = near or cap and f"{cap} (continued)" or ""
                tables.append([name, p["page"], p.get("printed", ""), title[:250], len(v) - 1, len(v[0]), "ocr" if k == "pictable" else p["how"], doubtful(v)])
                body.append(md_table(v) + "\n")
                near = ""
            elif k == "layout":
                body.append("*Kept as it stands on the page (a chart, or text set in columns):*\n\n```text\n" + mask(v) + "\n```\n")
            elif k == "pic":
                body.append(f"> *Text in a picture, read by OCR:* {clean(v)}\n")
            elif k == "cap":
                near = cap = clean(v)
                body.append(f"**{clean(v)}**\n")
            elif k == "head":
                body.append(f"### {clean(v)}\n")
                near = clean(v)
                cap = ""
            else:
                v = clean(v)
                if v.isupper() and 12 < len(v) < 200:
                    near = v
                body.append(re.sub(r"^([#>+*-]|\d+\.)(?=\s)", r"\\\1", v) + "\n")
    how = collections.Counter(p["how"] for p in pages)
    front = ["---"] + [f"{k}: {json_str(v)}" for k, v in meta.items()] + [f"pages: {n}", f"tables: {len(tables)}", "read: " + json_str(", ".join(f"{v} {k}" for k, v in how.most_common())), f"pdf_sha256: {sha(path)}", f"converter: {json_str(VERSION)}", "---", ""]
    front += [f"# {meta['title']}", "", f"Markdown copy of [{os.path.basename(path)}](../{os.path.relpath(path, ROOT)}). Page numbers are those of the PDF; the number printed on the page is in brackets.", ""]
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, name + ".md"), "w", encoding="utf-8").write("\n".join(front + body).rstrip() + "\n")
    checks = [[name, p["page"], p["how"], p.get("numbers", 0), len(p["missing"]), " ".join(p["missing"][:12])] for p in pages]
    print(f"{name}: {n} pages, {len(tables)} tables, {dict(how)}, numbers missing {sum(c[4] for c in checks)} of {sum(c[3] for c in checks)}", flush=True)
    return tables, checks


def doubtful(rows):
    """A table that came out mostly empty was probably cut into the wrong columns."""
    c = [x for r in rows for x in r]
    return "check" if len(c) >= 16 and sum(not x for x in c) > .55 * len(c) else ""


def json_str(v):
    return '"' + str(v).replace('"', "'") + '"'


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


KIND = {"annual_report": "Annual Insurance Market Performance Report", "quarterly_report": "Quarterly insurance market report", "regulator_accounts": "TIRA audited financial statements"}


def META(path, name):
    src = {}
    f = os.path.join(ROOT, "config", "sources.csv")
    for r in csv.DictReader(open(f, encoding="utf-8")):
        src[(r["kind"], r["year"], r["quarter"])] = r
    m = re.match(r"TZA_(\d{4})(?:_Q(\d))?_(\w+)$", name)
    y, q, kind = m.group(1), m.group(2) or "", m.group(3)
    s = src.get((kind, y, q), {})
    period = f"year ended 30 June {y}" if kind == "regulator_accounts" else f"{y} Q{q}" if q else y
    return dict(title=f"{KIND.get(kind, kind)}, {period}", regulator="Tanzania Insurance Regulatory Authority (TIRA)", country="Tanzania", kind=kind, year=y, quarter=q, period_note=s.get("note", ""), pdf=os.path.relpath(path, ROOT), source_url=s.get("url", ""))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("names", nargs="*")
    a.add_argument("--force", action="store_true")
    o = a.parse_args()
    paths = sorted(glob.glob(os.path.join(RAW, "**", "*.pdf"), recursive=True), key=os.path.basename)
    T, C = [read(os.path.join(OUT, f)) for f in ("tables.csv", "checks.csv")]
    with mp.Pool(os.cpu_count()) as pool:
        for p in paths:
            name = os.path.splitext(os.path.basename(p))[0]
            if o.names and not any(x in name for x in o.names):
                continue
            md = os.path.join(OUT, name + ".md")
            if not o.force and os.path.exists(md) and f"pdf_sha256: {sha(p)}" in open(md, encoding="utf-8").read(3000):
                continue
            t, c = convert(p, pool)
            T = [r for r in T if r[0] != name] + t
            C = [r for r in C if r[0] != name] + c
            write("tables.csv", TABLE_HEAD, sorted(T, key=lambda r: (r[0], int(r[1]))))
            write("checks.csv", ["report", "page", "read", "numbers_in_pdf_text", "missing_from_markdown", "missing"], sorted(C, key=lambda r: (r[0], int(r[1]))))
    index(paths, T, C)


def read(f):
    return list(csv.reader(open(f, encoding="utf-8")))[1:] if os.path.exists(f) else []


def write(f, head, rows):
    os.makedirs(OUT, exist_ok=True)
    w = csv.writer(open(os.path.join(OUT, f), "w", encoding="utf-8", newline=""), lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)


def name_tables(T):
    """A table without a caption is listed under the short text just above it, or its column headings."""
    want = collections.defaultdict(list)
    for r in T:
        want[r[0]].append(r)
    for name, rows in want.items():
        if all(r[3] for r in rows):
            continue
        page, above, found = 0, "", collections.defaultdict(list)
        L = open(os.path.join(OUT, name + ".md"), encoding="utf-8").read().split("\n")
        for i, l in enumerate(L):
            m = re.match(r"## Page (\d+)", l)
            if m:
                page, above = int(m.group(1)), ""
            elif l.startswith("|") and not L[i - 1].startswith("|"):
                heads = [c.strip() for c in l.strip("|").split("|") if re.search(r"[A-Za-z]{3}", c)]
                found[page].append(above or ("columns: " + "; ".join(heads) if heads else ""))
                above = ""
            elif l.strip() and l[0] not in "|*>`":
                t = l.strip("# ").strip()
                above = t if len(t) < 180 and re.search(r"[A-Za-z]{4}", t) else ""
        seen = collections.Counter()
        for r in rows:
            k = int(r[1])
            if not r[3] and seen[k] < len(found[k]):
                r[3] = found[k][seen[k]][:250]
            seen[k] += 1


def index(paths, T, C):
    name_tables(T)
    write("tables.csv", TABLE_HEAD, sorted(T, key=lambda r: (r[0], int(r[1]))))
    nt = collections.Counter(r[0] for r in T)
    L = ["# TIRA reports in markdown", "", "Searchable copies of every report of the Tanzania Insurance Regulatory Authority held in `data/raw`, with their tables as markdown tables. Made by `tools/pdf_to_markdown.py`; the PDF is always the reference.", "",
         "- **Names:** `TZA_<year>[_Q<quarter>]_<kind>`; the PDF and the markdown share the name.", "- **Pages:** `## Page n` is the page of the PDF, with the printed page number in brackets.",
         "- **Find a table:** `tables.csv` lists every table with its report, page and title. `check` in the last column marks tables that came out mostly empty, where columns may be cut wrongly.", "- **Search everything:** `grep -n -i \"motor\" reports/*.md`, or GitHub's search box with `path:reports`.",
         "- **How far to trust a figure:** each page says when it was read by OCR. `text` pages are the PDF's own characters; `checked` tables were read twice or by eye and proved by arithmetic; on `ocr` and `mixed` pages, confirm a figure in the PDF before using it. `[?]` after a figure means two OCR engines read it differently; `[?]` alone means something is printed there that could not be read.",
         "- **OCR accuracy, measured** on 26 pages whose tables were proved earlier: 99.0% of figures right in the 2022 report and 92.5% in 2021, where most misses are columns that were skipped. **2007 is too coarse to read (13%)**: apart from its four checked pages, take every 2007 appendix figure from the PDF.",
         "- **Left out:** phone numbers and e-mail addresses in the lists of registrants.", "", "| Report | PDF | Pages | Tables | How the pages were read | Source |", "|---|---|---:|---:|---|---|"]
    for p in paths:
        name = os.path.splitext(os.path.basename(p))[0]
        how = collections.Counter(r[2] for r in C if r[0] == name)
        m = META(p, name)
        L.append(f"| [{m['title']}]({name}.md) | [{name}.pdf](../{m['pdf']}) | {sum(how.values())} | {nt[name]} | {', '.join(f'{v} {k}' for k, v in how.most_common())} | {'[TIRA](' + m['source_url'].replace(' ', '%20') + ')' if m['source_url'] else ''} |")
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
