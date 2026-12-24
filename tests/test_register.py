"""The registered-companies files load, hold no duplicates and hold no contact details."""
import csv, glob, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_register_files():
    files = glob.glob(os.path.join(ROOT, "site", "data", "register*.json"))
    assert files
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        keys = [(r[0], r[1], r[3]) for r in d["rows"]]
        assert len(keys) == len(set(keys)), f
        assert all(r[6] < len(d["sources"]) for r in d["rows"]), f
        assert all(r[1] in {t[0] for t in d["types"]} for r in d["rows"]), f
        assert all(c[2] >= 0 and c[3] < len(d["sources"]) for c in d["counts"]), f


def test_no_contact_details():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "reference", "register.csv"), encoding="utf-8")))
    assert rows
    for r in rows:
        assert r["source"], r
        assert not re.search(r"@|\+\d{6,}|\d{7,}", r["name"]), r["name"]
