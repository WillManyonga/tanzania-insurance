"""Turn ruled tables that a report prints as pictures into data.

  python tools/ocr_tables.py reference/ocr_tables.csv <folder with the PDFs> <work folder>

For each table listed in reference/ocr_tables.csv:
  1. render the page, turn it upright and find the table's ruled lines (OpenCV morphology), which gives every cell;
  2. clean and enlarge each number cell and read it twice, with two unrelated engines (Tesseract, and RapidOCR's neural
     recogniser); a lone dash is recognised from its shape;
  3. write <work>/<year>_p<page>.csv with both readings per cell. tools/ocr_resolve.py then settles the disagreements with
     the table's own arithmetic and writes reference/ocr_pages/<year>/p<page>.txt.
Runs on a workstation, not in the scheduled refresh. Needs opencv, pytesseract and rapidocr.
"""
import csv
import os
import re
import subprocess
import sys

import cv2
import numpy as np
import pytesseract


def render(pdf, page, dpi, rot):
    subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-gray", pdf, "/tmp/ocrpg"], check=True)
    f = [x for x in os.listdir("/tmp") if x.startswith("ocrpg")][0]
    im = cv2.imread("/tmp/" + f, 0)
    os.remove("/tmp/" + f)
    return cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE) if rot else im


def runs(mask, gap=6):
    idx = np.flatnonzero(mask)
    if not len(idx):
        return []
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > gap) + 1)
    return [int((p[0] + p[-1]) // 2) for p in parts]


def grid(im, min_h, min_v, thr=205):
    """y of horizontal and x of vertical ruled lines, looked for only inside the table's outline."""
    dark = (im < thr).astype(np.uint8)
    H, W = dark.shape
    hl = cv2.morphologyEx(cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((1, 15), np.uint8)), cv2.MORPH_OPEN, np.ones((1, 220), np.uint8))
    cover = cv2.dilate(hl, np.ones((5, 1), np.uint8)).sum(1)
    ys = runs(cover > min_h * W)
    if len(ys) < 3:
        return ys, []
    ext = [np.flatnonzero(hl[max(y - 3, 0):y + 4].any(0)) for y in ys]
    x0, x1 = int(np.median([e[0] for e in ext if len(e)])), int(np.median([e[-1] for e in ext if len(e)]))
    top, bot = ys[0], ys[-1]
    box = dark[top:bot, max(x0 - 8, 0):x1 + 9]
    vl = cv2.morphologyEx(cv2.morphologyEx(box, cv2.MORPH_CLOSE, np.ones((15, 1), np.uint8)), cv2.MORPH_OPEN, np.ones((60, 1), np.uint8))
    cov = cv2.dilate(vl, np.ones((1, 5), np.uint8)).sum(0)
    xs = [x + max(x0 - 8, 0) for x in runs(cov > min_v * (bot - top), 12)]
    if not xs or xs[0] - x0 > 25:
        xs = [x0] + xs
    if x1 - xs[-1] > 25:
        xs.append(x1)
    return ys, xs


def fit_grid(im, need, min_h):
    """The settings differ by scan quality: use the first that gives the number of columns the table is known to have."""
    ys, xs = [], None
    for thr in (205, 150, 110):
        for mv in (0.55, 0.65, 0.75, 0.85, 0.92, 0.97):
            y, x = grid(im, min_h, mv, thr)
            if len(y) > len(ys):
                ys = y
            if xs is None and len(x) - 1 == need:
                xs = x
    return (ys, xs) if xs else grid(im, min_h, 0.85)


def clean(im, y0, y1, x0, x1):
    m = 7
    c = im[y0 + m:y1 - m, x0 + m:x1 - m]
    if c.size == 0 or c.shape[0] < 12:
        return None
    bg = np.percentile(c, 85)
    c = np.clip(c.astype(float) * 255 / max(bg, 1), 0, 255).astype(np.uint8)
    ink = c < 165
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    keep = np.zeros_like(ink)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        edge = (y == 0 or y + h == c.shape[0]) and h < 6 or (x == 0 or x + w == c.shape[1]) and w < 6
        if a >= 8 and not edge:
            keep |= lab == i
    if not keep.any():
        return None
    ys, xs = np.where(keep)
    box = (max(ys.min() - 4, 0), ys.max() + 5, max(xs.min() - 4, 0), xs.max() + 5)
    return c[box[0]:box[1], box[2]:box[3]]


def bands(c):
    """Split a cell with a wrapped number into its lines."""
    rows = (c < 165).any(1)
    idx = np.flatnonzero(rows)
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > 5) + 1)
    parts = [p for p in parts if len(p) > 12]
    return [c[max(p[0] - 4, 0):p[-1] + 5] for p in parts] or [c]


def tidy(t):
    t = re.sub(r"\s+", "", t)
    t = t.replace(" ", "").replace("—", "-").replace("–", "-").replace("|", "").replace("'", "").replace("O", "0").replace("o", "0")
    t = t.replace("l", "1").replace("{", "(").replace("}", ")").strip(";:_~")
    return t


def up(c, h=64):
    k = h / c.shape[0]
    c = cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    return cv2.copyMakeBorder(c, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)


_rapid = None


def rapid(c):
    global _rapid
    if _rapid is None:
        from rapidocr_onnxruntime import RapidOCR
        _rapid = RapidOCR()
    img = cv2.cvtColor(cv2.copyMakeBorder(cv2.resize(c, None, fx=48 / c.shape[0], fy=48 / c.shape[0], interpolation=cv2.INTER_CUBIC),
                                          6, 6, 10, 10, cv2.BORDER_CONSTANT, value=255), cv2.COLOR_GRAY2BGR)
    r = _rapid.text_recognizer([img])[0]
    return (str(r[0][0]), float(r[0][1])) if r else ("", 0.0)


def read_cell(im, y0, y1, x0, x1):
    c = clean(im, y0, y1, x0, x1)
    if c is None:
        return "", ""
    ink = c < 165
    h, w = np.where(ink.any(1))[0], np.where(ink.any(0))[0]
    ih, iw = h[-1] - h[0] + 1, w[-1] - w[0] + 1
    if ih <= 9 and iw <= 26:
        return "-", "-"
    a, b = "", ""
    for part in bands(c):
        a += tidy(pytesseract.image_to_string(up(part), config="--psm 7 -c tessedit_char_whitelist=0123456789,.()-%"))
        b += tidy(rapid(part)[0])
    return a, b


def main():
    spec, pdfs, work = sys.argv[1:4]
    only = set(sys.argv[4].split(",")) if len(sys.argv) > 4 else None
    os.makedirs(work, exist_ok=True)
    for s in csv.DictReader(open(spec, encoding="utf-8")):
        key = f"{s['year']}_p{int(s['page']):03d}{s['part']}"
        if only and key not in only:
            continue
        im = render(os.path.join(pdfs, s["file"]), s["page"], int(s["dpi"]), s["rotate"] == "1")
        H, W = im.shape
        im = im[int(float(s["top"]) * H):int(float(s["bottom"]) * H), int(float(s["left"]) * W):int(float(s["right"]) * W)]
        heads = s["heads"].split("|")
        skip = int(s["skip"])  # e.g. the S/N column
        ys, xs = fit_grid(im, skip + 1 + len(heads), float(s["min_h"]))
        ncol = len(xs) - 1
        if ncol != skip + 1 + len(heads):
            print(f"{key}: {ncol} columns found, {skip + 1 + len(heads)} expected; x={xs}; rows {len(ys) - 1}")
            continue
        rows = []
        for y0, y1 in zip(ys, ys[1:]):
            band = np.flatnonzero(im[y0:y1, xs[0] + 8:xs[-1] - 8].mean(1) < 170)  # a coloured header merged with the first data row
            band = band[band > 8] if len(band) else band
            if len(band) > 20 and y1 - y0 - band[-1] > 30:
                y0 = y0 + int(band[-1]) - 3
            if y1 - y0 < 25:
                continue
            c = clean(im, y0, y1, xs[skip], xs[skip + 1])
            lab = "" if c is None else re.sub(r"\s+", " ", pytesseract.image_to_string(cv2.copyMakeBorder(
                cv2.resize(c, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255),
                config="--psm 6")).strip()
            cells = [read_cell(im, y0, y1, xs[skip + 1 + k], xs[skip + 2 + k]) for k in range(len(heads))]
            rows.append([lab, y0, y1] + [f"{a}\t{b}" for a, b in cells])
        with open(os.path.join(work, key + ".csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["label", "y0", "y1"] + heads)
            w.writerows(rows)
        cv2.imwrite(os.path.join(work, key + ".png"), im)
        n = sum(1 for r in rows for c in r[3:])
        d = sum(1 for r in rows for c in r[3:] if len(set(c.split("\t"))) > 1)
        print(f"{key}: {len(rows)} rows x {len(heads)} columns; engines differ on {d} of {n} cells")


if __name__ == "__main__":
    main()
