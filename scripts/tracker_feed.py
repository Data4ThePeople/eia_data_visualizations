"""Save the EIA weekly stocks and write latest.json for the Data 4 The People tracker card.

Pulls the five weekly stock series from the EIA API (the same endpoint and retry approach as
the visualization scripts), then writes:

  data/weekly_stocks.csv  every week since 1982, one column per series, thousand barrels
  data/release_dates.csv  the day each week's data was first seen here (see below)
  latest.json             the headline number and dates the website's tracker card reads
                          (D4-346). It sits in the repo root next to the charts, so it is
                          published at https://data4thepeople.github.io/eia_data_visualizations/latest.json

Release dates: the EIA API gives no release date, so `release_date` is the day this script
first saw each week's data (data/release_dates.csv, seeded from the "data up to" commits).
It is when the data was out by, not the EIA's publish time: the update runs Wednesday and
Thursday only, so a missed run makes it later. `next_release` is still an estimate.

Headline: U.S. commercial crude oil stocks (excludes the Strategic Petroleum Reserve).
Run from the repo root:  .venv/bin/python scripts/tracker_feed.py

Writes nothing when the EIA request fails, so the last good files stay in place.
"""
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[1]
load_dotenv(REPO / ".env")

URL = "https://api.eia.gov/v2/petroleum/stoc/wstk/data/"
# EIA series id -> column in data/weekly_stocks.csv (all thousand barrels)
SERIES = {
    "WCRSTUS1": "crude_total",       # crude oil including the SPR
    "WCESTUS1": "crude_commercial",  # crude oil excluding the SPR (the headline)
    "WCSSTUS1": "spr",               # Strategic Petroleum Reserve
    "WDISTUS1": "distillate",        # distillate fuel oil (diesel)
    "WGTSTUS1": "gasoline",          # total gasoline
}
POST_URL = "https://www.data4thepeople.com/p/methodology-the-petroleum-inventory-seasonality-ch"
CSV_PATH = REPO / "data" / "weekly_stocks.csv"
JSON_PATH = REPO / "latest.json"
SEEN_PATH = REPO / "data" / "release_dates.csv"
TRIES, WAIT = 4, 10  # the EIA API stalls around release time; retry with a growing pause


def get(params, series_id):
    for attempt in range(1, TRIES + 1):
        try:
            resp = requests.get(URL, params=params, timeout=90)
            resp.raise_for_status()
            return resp.json()["response"]
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError, KeyError, ValueError) as e:
            status = getattr(getattr(e, "response", None), "status_code", 500)
            if (isinstance(e, requests.HTTPError) and status < 500) or attempt == TRIES:
                raise
            print(f"{series_id}: {type(e).__name__}, retrying in {WAIT * attempt}s (attempt {attempt}/{TRIES})")
            time.sleep(WAIT * attempt)


def fetch(series_id):
    """One series per request, paged by offset (a sort on period alone is not stable across
    pages when several series share a period)."""
    params = {
        "api_key": os.environ["EIA_API_KEY"], "frequency": "weekly", "data[0]": "value",
        "facets[series][]": series_id, "start": "1982-01-01", "length": 5000,
        "sort[0][column]": "period", "sort[0][direction]": "asc",
    }
    rows, offset = [], 0
    while True:
        params["offset"] = offset
        r = get(params, series_id)
        rows += r["data"]
        offset += 5000
        if offset >= int(r["total"]):
            break
    s = pd.DataFrame(rows).set_index("period")["value"].astype(float)
    if s.index.duplicated().any():
        raise SystemExit(f"{series_id}: duplicate weeks from the EIA")
    return s.rename(SERIES[series_id])


def point(df, col, label, unit_div=1.0, unit="thousand bbl"):
    cur, prev = df[col].iloc[-1], df[col].iloc[-2]
    return {"name": label, "value": round(cur / unit_div, 1), "unit": unit, "change": round((cur - prev) / unit_div, 1)}


def first_seen(latest):
    """Day this script first saw `latest`; records today if it is new."""
    seen = {}
    if SEEN_PATH.exists():
        for line in SEEN_PATH.read_text().splitlines()[1:]:
            k, v = line.split(",")
            seen[k] = v
    if latest not in seen:
        seen[latest] = date.today().isoformat()
        SEEN_PATH.write_text("data_date,first_seen\n" + "".join(f"{k},{seen[k]}\n" for k in sorted(seen)))
    return date.fromisoformat(seen[latest])


def main():
    df = pd.concat([fetch(sid) for sid in SERIES], axis=1).sort_index()
    df.index.name = "period"
    latest = df.dropna(subset=["crude_commercial"]).index[-1]
    df = df.loc[:latest]
    if df.loc[latest].isna().any():
        # EIA can post one series before the others; wait for the full week
        print(f"partial week {latest}: {df.loc[latest][df.loc[latest].isna()].index.tolist()} missing; nothing written")
        return 0

    # Observed: the day this week's data was first seen. Next release: the usual Wednesday a week
    # later (a holiday can push it a day); not the EIA's published calendar.
    release = first_seen(latest)
    head = point(df, "crude_commercial", "U.S. commercial crude oil stocks", 1000, "million bbl")
    feed = {
        **head,
        "data_date": latest,
        "release_date": release.isoformat(),
        "release_date_is_observed": True,
        "next_release": (date.fromisoformat(latest) + timedelta(days=12)).isoformat(),
        "next_release_is_estimate": True,
        "post_url": POST_URL,
        "details": [
            point(df, "crude_total", "Crude oil including the SPR", 1000, "million bbl"),
            point(df, "spr", "Strategic Petroleum Reserve", 1000, "million bbl"),
            point(df, "distillate", "Distillate fuel oil (diesel)", 1000, "million bbl"),
            point(df, "gasoline", "Total gasoline", 1000, "million bbl"),
        ],
        "source": "EIA Weekly Petroleum Status Report, weekly ending stocks (API v2 petroleum/stoc/wstk)",
    }

    CSV_PATH.parent.mkdir(exist_ok=True)
    df.to_csv(CSV_PATH, float_format="%.0f")
    JSON_PATH.write_text(json.dumps(feed, indent=2) + "\n")
    print(f"week ending {latest}: commercial crude {feed['value']} {feed['unit']} ({feed['change']:+})")
    print(f"wrote {CSV_PATH.relative_to(REPO)} ({len(df)} weeks) and {JSON_PATH.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
