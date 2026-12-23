"""Build every test in a scratch folder with its own small config and reference tables.

The fixtures imitate the layouts seen in the regulators' publications: an IRA-style workbook with
insurers down the rows and classes of business across (with a prior-year column), a sheet printed
with insurers across the columns, and an ARSEG-style PDF with a market-level table by line and a
market-share table by insurer.
"""
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="lifedata_")
for d in ("config", "reference"):
    os.makedirs(os.path.join(TMP, d), exist_ok=True)
os.environ["LIFEDATA_ROOT"] = TMP
os.environ["LIFEDATA_REF"] = os.path.join(TMP, "reference")
os.environ["LIFEDATA_CONFIG"] = os.path.join(TMP, "config")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def w(path, text):
    with open(os.path.join(TMP, path), "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")


json.dump({"name": "Testland", "iso3": "TST", "regulator": "Test Regulator", "currency": "TSX",
           "unit_multiplier": 1000, "decimal_comma": True, "annual_source_preference": ["annual", "ytd"],
           "discover": []}, open(os.path.join(TMP, "config", "country.json"), "w"))
w("config/fx_usd.csv", "year,lcu_per_usd,source\n2021,2000,test\n")
w("config/sources.csv", "kind,year,quarter,resolver,url,link_pattern,save_as,note")
w("reference/companies.csv", """
company_id,display_name,stream_id,segment,status,notes
alpha_life,Alpha Life,alpha_life,insurer,active,
beta_life,Beta Life,beta_life,insurer,active,
gamma_life,Gamma Life,gamma_life,insurer,active,
""")
w("reference/name_patterns.csv", """
order,pattern,company_id,valid_from,valid_to,notes
10,^ALPHA,alpha_life,,,
20,^BETA,beta_life,,,
30,^GAMMA,gamma_life,,,
""")
w("reference/table_map.csv", """
order,title_pattern,source_kind,table_key,kind,layout,measure,line,unit_multiplier,notes,company
10,GROSS WRITTEN PREMIUM,*,gwp_by_class,flow,auto,gross_premium,,,
20,NET WRITTEN PREMIUM,*,nwp_by_class,flow,auto,net_premium,,,
30,CLAIMS AND BENEFITS,*,claims_by_class,flow,auto,claims,,,
40,INCOME STATEMENT,*,income_statement,flow,auto,,total,,
50,QUADRO 1|PRODUCAO,*,ao_production,flow,market_lines_by_year,gross_premium,,,
60,QUOTA D[OE] MERCADO,*,ao_market_share,pct,auto,market_share_pct,total,,
70,ALPHA LIFE SEGMENT,*,alpha_own,flow,company_lines_by_year,,total,,,Alpha Life
""")
w("reference/label_map.csv", """
order,table_key,label_pattern,line_std,measure,notes
10,*,^LIFE ASSURANCES?$,individual_life,,
11,*,^GROUP LIFE$,group_life,,
12,*,^GROUP CREDIT$,credit_life,,
13,*,^ANNUITIES$,annuities,,
14,*,(\\d{4} )?TOTAL$,total,,
20,*,^GROSS PREMIUM,,gross_premium,
21,income_statement,^CLAIMS INCURRED,,claims,
30,ao_production,^VIDA$,total,,Angola prints Vida as one line
5,ao_production,^TOTAL$,skip,,all classes incl. non-life
""")
w("reference/corporate_events.csv", "effective_date,event_type,from_company_id,to_company_id,stream_id,description,source_url")
