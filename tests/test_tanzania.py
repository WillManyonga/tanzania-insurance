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
