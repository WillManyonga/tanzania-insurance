import csv
import os

import pandas as pd
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def std():
    return pd.read_csv(os.path.join(ROOT, "data", "processed", "life_standard.csv.gz"))


def test_every_insurers_classes_add_up():
    bad = [r for r in csv.DictReader(open(os.path.join(ROOT, "validation", "checks.csv"))) if r["check"] == "splits" and r["ok"] == "0"]
    assert not bad


def test_known_figures():
    d = std().set_index(["company_id", "year", "line", "measure"]).value_local
    assert d["_market", 2007, "nl_total", "gross_premium"] == pytest.approx(135890.7e6)
    assert d["_market", 2021, "nl_total", "gross_premium"] == pytest.approx(746446e6)
    assert d["_market", 2022, "total", "gross_premium"] == pytest.approx(242163e6)
    assert d["sanlam_life_tz", 2018, "group_life", "gross_premium"] == pytest.approx(62084e6)


def test_no_year_missing():
    d = std()
    for line in ("total", "nl_total"):
        assert set(range(2003, 2026)) <= set(d[(d.line == line) & (d.measure == "gross_premium")].year)


def test_income_statements_sit_under_the_right_name():
    n = pd.read_csv(os.path.join(ROOT, "validation", "names_check.csv"))
    assert (n.status == "ok").mean() > 0.97


def test_life_classes_as_printed():
    d = std()
    lines = d[(d.year == 2008) & (d.company_id == "_market") & (d.measure == "gross_premium")].line
    assert "pensions" in set(lines) and "group_life" not in set(lines)


def test_insurer_class_split_present_in_every_printed_year():
    d = std()
    d = d[(d.measure == "gross_premium") & (d.company_id != "_market") & (d.value_local != 0)]
    years = set(range(2004, 2014)) | set(range(2015, 2019)) | set(range(2021, 2026))
    for total, lines in (("total", ["individual_life", "group_life", "other_life", "pensions", "annuities"]),
                         ("nl_total", [x for x in d.line.unique() if x.startswith("nl_") and x != "nl_total"])):
        for y in years:
            x = d[d.year == y]
            ratio = x[x.line.isin(lines)].value_local.sum() / x[x.line == total].value_local.sum()
            assert ratio == pytest.approx(1, abs=0.005), (y, total, ratio)
