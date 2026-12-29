# viz_page.py
#
# Shared by petroleum_seasonality_v2.py and inventory_dot_strip.py: turns the
# fetched EIA table into the charts' data, and fills the page templates in
# scripts/templates/. The pages are self-contained (no charting library, no CDN).

import json
import os

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

PRODUCTS = {
    "crude_oil":  ("Crude oil (incl. SPR)",   "WCRSTUS1", "1982"),
    "gasoline":   ("Total gasoline",          "WGTSTUS1", "1990"),
    "distillate": ("Distillate (diesel)",     "WDISTUS1", "1982"),
    "spr":        ("Strategic reserve (SPR)", "WCSSTUS1", "1982"),
}


def chart_data(stocks):
    """One record per year per product: week numbers, values (thousand barrels)
    and week-ending dates. Two reports in the same week are averaged."""
    current_year = int(stocks.index.year.max())
    products, decades = {}, set()
    for col, (label, series, since) in PRODUCTS.items():
        s = stocks[["year", "week", col]].dropna(subset=[col]).copy()
        s["date"] = s.index
        g = (s.groupby(["year", "week"], as_index=False)
             .agg(value=(col, "mean"), date=("date", "max")))
        years, gaps = [], []
        for yr, grp in g.groupby("year"):
            grp = grp.sort_values("week")
            w = grp["week"].astype(int).tolist()
            years.append({"year": int(yr), "decade": int(yr) // 10 * 10, "w": w,
                          "v": [int(round(x)) for x in grp["value"]],
                          "d": grp["date"].dt.strftime("%Y-%m-%d").tolist()})
            if yr < current_year:
                decades.add(int(yr) // 10 * 10)
                if len(w) < w[-1] - w[0] + 1:
                    gaps.append(str(yr))
        products[col] = {"label": label, "series": series, "since": since, "years": years,
                         "gaps": " and ".join([", ".join(gaps[:-1]), gaps[-1]] if len(gaps) > 1 else gaps)}
    return {"current_year": current_year, "decades": sorted(decades),
            "through": f"{stocks.index.max():%Y-%m-%d}", "products": products}


def _read(name):
    with open(os.path.join(TEMPLATES, name), encoding="utf-8") as f:
        return f.read()


def write_page(template, data, out, **flags):
    """Fill a template and write it. flags: __NAME__ placeholders, as JSON."""
    page = (_read(template)
            .replace("/*__D4CSS__*/", _read("d4tp_chart.css"))
            .replace("/*__SHARED_CSS__*/", _read("shared.css"))
            .replace("/*__SHARED_JS__*/", _read("shared.js")))
    for k, v in flags.items():
        page = page.replace(f"__{k}__", json.dumps(v))
    page = page.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Saved: {out}  ({os.path.getsize(out):,} bytes)")
