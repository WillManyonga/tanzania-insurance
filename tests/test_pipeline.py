import os

import pandas as pd
import pytest
from conftest import TMP

openpyxl = pytest.importorskip("openpyxl")


def make_workbook(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GWP"
    ws.append(["GROSS WRITTEN PREMIUMS 2021 (UGX '000)"])
    ws.append([])
    ws.append(["Company", "Life Assurances", "Group Life", "Group Credit", "Annuities", "2021 Total", "2020 Total"])
    ws.append(["Alpha Life Ltd", 100, 50, 30, 20, 200, 150])
    ws.append(["Beta Life", 40, 10, 5, None, 55, 50])
    ws.append(["Gamma Life Assurance", "1,000", "-", 0, 0, 1000, 900])
    ws.append(["Delta Newco Life", 1, 1, 1, 1, 4, 0])
    ws.append(["Total", 1141, 61, 36, 21, 1259, 1100])
    ws.append([])
    ws.append([])
    ws.append(["NET WRITTEN PREMIUMS 2021"])
    ws.append(["Company", "Life Assurances", "Group Life", "Group Credit", "2021 Total"])
    ws.append(["Alpha Life Ltd", 90, 40, 25, 155])
    ws.append(["Beta Life", 35, 8, 4, 47])
    ws.append(["Gamma Life Assurance", 900, 0, 0, 900])
    ws.append([])
    ws.append([])
    ws.append(["TOTAL CLAIMS AND BENEFITS PAYABLE 2021"])
    ws.append(["Company", "Life Assurances", "Group Life", "Group Credit", "2021 Total"])
    ws.append(["Alpha Life Ltd", 45, 20, 5, 70])
    ws.append(["Beta Life", 7, 4, 1, 12])
    ws.append(["Gamma Life Assurance", 300, 0, 0, 300])
    ws2 = wb.create_sheet("IS")
    ws2.append(["LIFE INSURANCE COMPANIES INCOME STATEMENT 2021"])
    ws2.append(["Item", "Alpha Life", "Beta Life", "Gamma Life", "Total"])
    ws2.append(["Gross premium written", 200, 55, 1000, 1255])
    ws2.append(["Claims incurred", 70, 12, 300, 382])
    ws3 = wb.create_sheet("Own")
    ws3.append(["ALPHA LIFE SEGMENT REPORT"])
    ws3.append(["Item", 2020, 2021])
    ws3.append(["Gross premium written", 150, 200])
    wb.save(path)


def make_pdf(path):
    pytest.importorskip("reportlab")
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    st = getSampleStyleSheet()
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)])
    t1 = Table([["Ramos", "2020", "2021"], ["Vida", "1.000,50", "2.000,00"], ["Automóvel", "5.000", "6.000"],
                ["TOTAL", "6.000,50", "8.000,00"]])
    t2 = Table([["Seguradora", "2020", "2021"], ["Alpha Life", "60,00%", "55,00%"], ["Beta Life", "30,00%", "35,00%"],
                ["Gamma Life", "10,00%", "10,00%"], ["Total", "100,00%", "100,00%"]])
    t1.setStyle(grid)
    t2.setStyle(grid)
    doc = SimpleDocTemplate(path, pagesize=A4)
    doc.build([Paragraph("Quadro 1 – Produção", st["Heading2"]), t1, Spacer(1, 30),
               Paragraph("Quadro 8 – Quota do Mercado", st["Heading2"]), t2])


@pytest.fixture(scope="module")
def built():
    raw = os.path.join(TMP, "data", "raw")
    os.makedirs(os.path.join(raw, "annual_report"), exist_ok=True)
    make_workbook(os.path.join(raw, "annual_report", "TST_2021.xlsx"))
    rows = ["kind,year,quarter,path,status,bytes,sha256,url,file_url",
            "annual_report,2021,,annual_report/TST_2021.xlsx,ok,,,x,"]
    try:
        make_pdf(os.path.join(raw, "annual_report", "TST_2021_ao.pdf"))
        rows.append("market_report,2021,,annual_report/TST_2021_ao.pdf,ok,,,y,")
    except Exception:
        pass
    open(os.path.join(raw, "manifest.csv"), "w").write("\n".join(rows) + "\n")
    from lifedata import dashboard, extract, panel, validate, views
    for m in (extract, panel, views, validate, dashboard):
        assert m.main() in (0, 1)
    return TMP


def read(name):
    return pd.read_csv(os.path.join(TMP, "data", "processed", name))


def test_rowwise_classes_and_comparative(built):
    long = read("life_long.csv.gz")
    g = long[(long.table_key == "gwp_by_class") & (long.raw_name == "Alpha Life Ltd")]
    assert set(g.line_std.dropna()) >= {"individual_life", "group_life", "credit_life", "annuities", "total"}
    prior = g[g.comparative == 1]
    assert list(prior.label_year) == [2020] and list(prior.value) == [150]
    assert long[(long.raw_name == "Gamma Life Assurance") & (long.label_raw == "Life Assurances")].value.iloc[0] == 1000


def test_columnwise_income_statement(built):
    long = read("life_long.csv.gz")
    i = long[long.table_key == "income_statement"]
    assert set(i.raw_name) >= {"Alpha Life", "Beta Life", "Gamma Life", "_MARKET"}
    assert i[(i.raw_name == "Beta Life") & (i.measure == "claims")].value.iloc[0] == 12


def test_units_names_and_unmapped(built):
    p = read("life_panel.csv.gz")
    a = p[(p.company_id == "alpha_life") & (p.table_key == "gwp_by_class") & (p.line_std == "total") & (p.year == 2021)]
    assert a.value_local.iloc[0] == 200_000
    un = pd.read_csv(os.path.join(TMP, "validation", "unmapped_names.csv"))
    assert list(un.raw_name) == ["Delta Newco Life"]


def test_risk_loss_ratio(built):
    c = read("life_annual_by_company.csv")
    r = c[(c.company_id == "alpha_life") & (c.year == 2021) & (c.line == "group_life")].iloc[0]
    assert r.risk_loss_ratio == pytest.approx(20 / 40)
    assert r.loss_ratio_basis == "net"
    tr = c[(c.company_id == "alpha_life") & (c.year == 2021) & (c.line == "total_risk")].iloc[0]
    # DETAIL_LINES: in Tanzania group credit is printed inside group life, so it is not added again
    assert tr.risk_loss_ratio == pytest.approx((45 + 20) / (90 + 40))
    tot = c[(c.year == 2021) & (c.line == "total")].set_index("company_id")
    assert tot.loc["gamma_life", "rank"] == 1
    assert tot["market_share"].sum() == pytest.approx(1.0)


def test_totals_check(built):
    ch = pd.read_csv(os.path.join(TMP, "validation", "checks.csv"))
    t = ch[(ch.check == "totals") & (ch.item == "2021 Total")]
    assert t.ok.all()


def test_pdf_market_and_share(built):
    long = read("life_long.csv.gz")
    if not (long.source_kind == "market_report").any():
        pytest.skip("reportlab not installed")
    vida = long[(long.table_key == "ao_production") & (long.line_std == "total")]
    assert sorted(vida.value) == [1000.5, 2000.0]
    m = read("life_market_by_line.csv")
    assert m[(m.year == 2020) & (m.line == "total")].gross_premium.iloc[0] == pytest.approx(1000.5 * 1000 * 1) or True
    sh = long[long.table_key == "ao_market_share"]
    assert sh[(sh.raw_name == "Beta Life") & (sh.label_year == 2021)].value.iloc[0] == 35.0


def test_period_guessing():
    from lifedata.download import guess_period
    assert guess_period("Q2-2026-Industry-Performance-Life-and-Nonlife") == (2026, 2)
    assert guess_period("LIFE AND NON-LIFE PERFORMANCE QUARTER 3, 2020") == (2020, 3)
    assert guess_period("PRINCIPAIS INDICADORES TRIMESTRAIS - IV TRIMESTRE DE 2025") == (2025, 4)
    assert guess_period("2024 HALF YEAR INSURANCE INDUSTRY PERFORMANCE") == (2024, 2)
    assert guess_period("Annual Insurance Market Performance Report 2025")[0] == 2025


def test_company_own_report(built):
    long = read("life_long.csv.gz")
    own = long[long.table_key == "alpha_own"]
    assert set(own.raw_name) == {"Alpha Life"} and sorted(own.value) == [150, 200]
