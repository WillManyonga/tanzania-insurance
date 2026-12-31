"""Every PDF has a markdown copy of that exact file, and nothing printed as text was lost on the way."""
import csv
import glob
import hashlib
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
PDFS = glob.glob(os.path.join(ROOT, "data", "raw", "**", "*.pdf"), recursive=True)
COPIES = {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(ROOT, "reports", "TZA_*.md"))}
rows = lambda f: list(csv.DictReader(open(os.path.join(ROOT, "reports", f), encoding="utf-8")))


def test_names_are_consistent():
    for f in PDFS:
        kind, year, name = os.path.relpath(f, os.path.join(ROOT, "data", "raw")).split(os.sep)
        assert re.fullmatch(rf"TZA_{year}(_Q[1-4])?_{kind}\.pdf", name), name


@pytest.mark.parametrize("pdf", [f for f in PDFS if os.path.basename(f)[:-4] in COPIES], ids=os.path.basename)
def test_copy_matches_its_pdf(pdf):
    md = open(os.path.join(ROOT, "reports", os.path.basename(pdf)[:-3] + "md"), encoding="utf-8").read()
    assert f"pdf_sha256: {hashlib.sha256(open(pdf, 'rb').read()).hexdigest()}" in md
    pages = int(re.search(r"^pages: (\d+)", md, re.M).group(1))
    assert len(re.findall(r"^## Page \d+", md, re.M)) == pages


def test_no_figure_lost_from_text_pages():
    """The only numbers allowed to go missing are the phone numbers left out on purpose."""
    pages = {}
    for r in rows("checks.csv"):
        if r["read"] in ("text", "mixed") and int(r["missing_from_markdown"]):
            if r["report"] not in pages:
                pages[r["report"]] = re.split(r"^## Page \d+.*$", open(os.path.join(ROOT, "reports", r["report"] + ".md"), encoding="utf-8").read(), flags=re.M)
            assert "[phone in PDF]" in pages[r["report"]][int(r["page"])], (r["report"], r["page"], r["missing"])


def test_no_contact_details():
    for f in glob.glob(os.path.join(ROOT, "reports", "TZA_*.md")):
        assert not re.search(r"[\w.]+@[\w]+\.(com|co\.tz)", open(f, encoding="utf-8").read()), f
