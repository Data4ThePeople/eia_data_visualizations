# petroleum_seasonality_v2.py
#
# Generates an interactive HTML chart of U.S. weekly petroleum inventory
# data sourced from the EIA (U.S. Energy Information Administration).
#
# Each product is shown as one line per year, colored by decade. This script
# fetches the data; the page itself is scripts/templates/seasonality.html.
#
# To run:  python scripts/petroleum_seasonality_v2.py   (from the repo root)
# Output:  petroleum_seasonality_v2_viz.html and petroleum_seasonality_animation.html
#          (the same chart with a replay)
#
# Requirements: pandas, requests, python-dotenv
#   Install with:  pip install pandas requests python-dotenv

import os
import time

import pandas as pd
import requests
from dotenv import load_dotenv

from viz_page import chart_data, write_page

load_dotenv()
EIA_API_KEY = os.environ["EIA_API_KEY"]

_EIA_API_URL = "https://api.eia.gov/v2/petroleum/stoc/wstk/data/"

# The EIA API intermittently stalls (especially around weekly report releases),
# so retry timeouts / connection drops / 5xx with a short growing pause.
_MAX_TRIES = 4
_RETRY_WAIT = 10  # seconds, multiplied by the attempt number


def _get_with_retries(params, series_id):
    for attempt in range(1, _MAX_TRIES + 1):
        try:
            resp = requests.get(_EIA_API_URL, params=params, timeout=60)
            resp.raise_for_status()
            return resp
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
            retryable = not isinstance(e, requests.HTTPError) or (
                e.response is not None and e.response.status_code >= 500
            )
            if not retryable or attempt == _MAX_TRIES:
                raise
            wait = _RETRY_WAIT * attempt
            print(
                f"{series_id}: {type(e).__name__}, retrying in {wait}s "
                f"(attempt {attempt}/{_MAX_TRIES})"
            )
            time.sleep(wait)


def fetch_eia(series_id, col_name):
    params = {
        "api_key": EIA_API_KEY,
        "frequency": "weekly",
        "data[0]": "value",
        "facets[series][]": series_id,
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "length": 5000,
    }
    resp = _get_with_retries(params, series_id)
    records = resp.json()["response"]["data"]
    df = (
        pd.DataFrame(records)[["period", "value"]]
        .rename(columns={"period": "date", "value": col_name})
    )
    df["date"] = pd.to_datetime(df["date"])
    df[col_name] = pd.to_numeric(df[col_name])
    return df.set_index("date").sort_index()


# ── Fetch each EIA series via API ──────────────────────────────────────────────
crude      = fetch_eia("WCRSTUS1", "crude_oil")
spr        = fetch_eia("WCSSTUS1", "spr")
distillate = fetch_eia("WDISTUS1", "distillate")
gasoline   = fetch_eia("WGTSTUS1", "gasoline")

stocks = crude.join([spr, distillate, gasoline], how="outer")
stocks.index = pd.to_datetime(stocks.index)
stocks = stocks.sort_index()

# Sanity check that the API is returning the most recent data
print(f"Last available week of data: {stocks.index.max():%Y-%m-%d}")


# ── Compute week-of-year and calendar year columns ─────────────────────────────
doy = stocks.index.day_of_year.to_series(index=stocks.index)
stocks["year"] = stocks.index.year
stocks["week"] = ((doy - 1) // 7 + 1).clip(upper=52).astype(int)


# ── Write both HTML files ──────────────────────────────────────────────────────
# The same page with and without the replay. Look and behavior: scripts/templates/
data = chart_data(stocks)
write_page("seasonality.html", data, "petroleum_seasonality_v2_viz.html", REPLAY=False)
write_page("seasonality.html", data, "petroleum_seasonality_animation.html", REPLAY=True)
