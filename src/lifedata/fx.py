"""Fill config/fx_usd.csv with annual average exchange rates (local currency per US$).

Source: World Bank indicator PA.NUS.FCRF (official exchange rate, period average), from IMF IFS.
Rates already in the file are kept; a year the World Bank has not published yet stays blank and its
US$ figures are left empty rather than guessed. A rate typed in by hand (source column not 'World Bank')
is never overwritten.
"""
import os
import sys

import requests

from .common import CONFIG, country, read_csv, write_csv

PATH = os.path.join(CONFIG, "fx_usd.csv")


def main():
    cfg = country()
    rows = {int(r["year"]): r for r in read_csv(PATH)}
    url = f"https://api.worldbank.org/v2/country/{cfg['iso3']}/indicator/PA.NUS.FCRF?format=json&per_page=100&date=2010:2030"
    try:
        data = requests.get(url, timeout=60).json()[1] or []
    except Exception as e:  # offline or API change: keep what we have
        print("World Bank rates not reachable:", e)
        data = []
    got = 0
    for d in data:
        y, v = int(d["date"]), d["value"]
        if v is None or (y in rows and rows[y].get("source") not in ("", "World Bank PA.NUS.FCRF")):
            continue
        rows[y] = dict(year=y, lcu_per_usd=round(float(v), 4), source="World Bank PA.NUS.FCRF")
        got += 1
    write_csv(PATH, [rows[y] for y in sorted(rows)], ["year", "lcu_per_usd", "source"])
    print(f"{got} exchange rates from the World Bank; {len(rows)} years on file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
