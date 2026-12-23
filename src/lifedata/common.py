"""Shared paths, reference tables and helpers.

Everything country-specific lives in config/country.json and reference/*.csv; the code is the
same in every country repository, so the processed outputs share one schema and can later be
stacked into a pan-African dataset.
"""
import csv
import fnmatch
import gzip
import hashlib
import json
import os
import re
import unicodedata

CODE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# LIFEDATA_ROOT lets the tests build into a scratch folder; reference tables come from LIFEDATA_REF or the repo.
ROOT = os.environ.get("LIFEDATA_ROOT", CODE_ROOT)
REF = os.environ.get("LIFEDATA_REF", os.path.join(CODE_ROOT, "reference"))
CONFIG = os.environ.get("LIFEDATA_CONFIG", os.path.join(CODE_ROOT, "config"))
RAW = os.path.join(ROOT, "data", "raw")
PROCESSED = os.path.join(ROOT, "data", "processed")
VALIDATION = os.path.join(ROOT, "validation")
SITE = os.path.join(ROOT, "site")
for _d in (RAW, PROCESSED, VALIDATION, os.path.join(SITE, "data")):
    os.makedirs(_d, exist_ok=True)

QUARTER_END = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}

# The standard business lines every country is mapped onto. `risk` marks the protection lines
# used for the risk loss ratio (claims / net premium), as in the Kenya repository.
STANDARD_LINES = {
    "individual_life": ("Individual life", 1),
    "group_life": ("Group life", 1),
    "credit_life": ("of which group credit life", 1),
    "annuities": ("Annuities", 0),
    "pensions": ("Pensions and deposit administration", 0),
    "investments": ("Investment and savings", 0),
    "health": ("Health (written by life insurers)", 0),
    "other_life": ("Other life", 0),
    "life_risk": ("Life: death benefits (risk)", 0), "life_survival": ("Life: survival benefits", 0),
    "total": ("Total life", 0),
    "all_classes": ("All classes, life and non-life (composite markets)", 0),
    # non-life (general / short-term) business and reinsurers
    "nl_motor": ("Motor", 0), "nl_property": ("Fire and property", 0), "nl_engineering": ("Engineering", 0),
    "nl_marine_aviation": ("Marine and aviation", 0), "nl_marine": ("Marine", 0), "nl_aviation": ("Aviation", 0),
    "nl_liability": ("Liability", 0), "nl_health": ("Health (general and health insurers)", 0),
    "nl_accident": ("Personal accident", 0), "nl_workers_comp": ("of which workers' compensation", 0),
    "nl_personal_accident": ("of which personal accident", 0), "nl_travel": ("Travel", 0),
    "nl_other_damage": ("Other damage to property", 0),
    "nl_accident_health": ("Personal accident and health", 0), "nl_agriculture": ("Agriculture", 0),
    "nl_bonds": ("Bonds, guarantees and credit", 0), "nl_oil_gas": ("Oil and gas", 0), "nl_other": ("Other non-life", 0),
    "nl_total": ("Total non-life (general)", 0),
    "re_total": ("Total reinsurance (reinsurers)", 0),
    "medical_aid": ("Medical aid funds", 0),
}
DETAIL_LINES = ["credit_life"]  # already counted inside another line: TIRA prints group credit within group life (2025)
SEGMENT_OF_LINE = {k: ("non_life" if k.startswith("nl_") else "reinsurance" if k.startswith("re_")
                       else "medical_aid" if k == "medical_aid" else "all" if k == "all_classes" else "life")
                   for k in STANDARD_LINES}
STANDARD_MEASURES = {
    "gross_premium": "Gross written premium",
    "ceded_premium": "Reinsurance premium ceded",
    "net_premium": "Net written premium",
    "claims": "Net claims incurred",
    "benefits": "All benefits paid or payable (claims, maturities, surrenders, annuities)",
    "commission": "Commission",
    "management_expenses": "Management expenses",
    "policies": "Number of policies",
    "market_share_pct": "Market share as printed (%)",
    "loss_ratio_pct": "Loss / claims ratio as printed (%)",
    "net_earned_premium": "Net earned premium",
    "gross_claims": "Gross incurred claims",
    "claims_paid": "Claims paid", "claims_provision_change": "Change in claims provision",
    "acquisition_costs": "Net acquisition costs",
    "underwriting_result": "Underwriting result",
    "investment_income": "Investment income",
    "profit_before_tax": "Profit before tax",
    "profit_after_tax": "Profit after tax",
    "insurance_revenue": "Insurance revenue (IFRS 17)",
    "insurance_service_expenses": "Insurance service expenses (IFRS 17)",
    "insurance_service_result": "Insurance service result (IFRS 17)",
    "total_assets": "Total assets",
    "entities": "Number of licensed entities",
}


def country():
    with open(os.path.join(CONFIG, "country.json"), encoding="utf-8") as f:
        return json.load(f)


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s):
    """Collapse whitespace and Excel line-break artefacts."""
    return re.sub(r"\s+", " ", str(s).replace("_x000D_", " ")).strip()


def norm_name(s):
    """Upper-case, accent-free company name with punctuation and legal suffixes removed."""
    s = strip_accents(norm(s)).upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 .\-]", " ", s)
    s = re.sub(r"\b(LIMITED|LTD|PLC|S\.?A\.?|SARL|CO\.?)\b\.?", " ", s)
    return re.sub(r"\s+", " ", s).strip(" .-")


def norm_label(s):
    return strip_accents(norm(s)).upper()


def slug(s, n=60):
    return re.sub(r"[^a-z0-9]+", "_", strip_accents(norm(s)).lower()).strip("_")[:n]


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_frame(path, **kw):
    """pandas.read_csv that returns an empty frame for a missing or empty file (the first build has none)."""
    import pandas as pd
    try:
        return pd.read_csv(path, **kw)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def write_csv(path, rows, fields=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = fields or (list(rows[0].keys()) if rows else [])
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def num(v, decimal_comma=False):
    """Parse a printed cell into a float. Blank or dash -> None; '(123)' -> -123; '12,5%' -> 12.5.

    Separators are read from the number itself where it is unambiguous (1.234,56 / 1,234.56 / 60,00);
    decimal_comma (Portuguese and French reports) decides the ambiguous case 5.000 = five thousand.
    """
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", " ").replace("%", "").strip()
    if s in ("", "-", "--", "—", "–", "n/a", "N/A", "NIL", "nil", "*"):
        return None
    neg = (s.startswith("(") and s.endswith(")")) or s.startswith("-") or s.startswith("–")
    s = s.strip("()-– ").replace(" ", "")
    if "," in s and "." in s:  # whichever separator comes last is the decimal point
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:  # 12,5 or 60,00 -> decimal comma; 1,000 or 12,345,678 -> thousands
        s = s.replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", s) or (decimal_comma and not re.fullmatch(r"\d{1,3}(,\d{3})+", s)) else s.replace(",", "")
    elif "." in s and decimal_comma and re.fullmatch(r"\d{1,3}(\.\d{3})+", s):  # 5.000 in a decimal-comma country
        s = s.replace(".", "")
    s = s.rstrip("*")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None
    x = float(s)
    return -x if neg else x


class Ordered:
    """A list of (compiled regex, row) tried in `order`; first match wins. Filters are fnmatch globs."""

    def __init__(self, rows, field):
        rows = sorted(rows, key=lambda r: int(r["order"]))
        self.items = [(re.compile(r[field], re.I), r) for r in rows]

    def match(self, text, **filters):
        for rx, row in self.items:
            if any(not fnmatch.fnmatch(v or "", row.get(k) or "*") for k, v in filters.items()):
                continue
            if rx.search(text):
                return row
        return None


def load_refs():
    companies = {r["company_id"]: r for r in read_csv(os.path.join(REF, "companies.csv"))}
    names = Ordered(read_csv(os.path.join(REF, "name_patterns.csv")), "pattern")
    tables = Ordered(read_csv(os.path.join(REF, "table_map.csv")), "title_pattern")
    labels = Ordered(read_csv(os.path.join(REF, "label_map.csv")), "label_pattern")
    events = read_csv(os.path.join(REF, "corporate_events.csv"))
    return companies, names, tables, labels, events


def period_end(year, q):
    return f"{int(year)}-{QUARTER_END[int(q)]}"
