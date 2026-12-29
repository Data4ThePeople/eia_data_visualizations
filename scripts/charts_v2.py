"""Charts and cover for oil-draw-update, redrawn in the new site design (December 28, 2026).

Follows ~/.claude/d4tp-process/CHARTS.md, "Rebuilding an older chart": only the look changes.
Nothing is pulled from EIA here. The bars come from data/weekly_draws.csv. The two animations
use the weekly history saved inside petroleum_seasonality_v2_viz.html, cut at the week ending
October 9, 2026, and every week that is also in data/weekly_draws.csv has to match it.

    .venv/bin/python scripts/charts_v2.py [draws|diesel|gasoline|cover ...]     (from the repo root)
"""
import csv
import json
import subprocess
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb
from PIL import Image

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_chart_style as d4  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SLUG = "oil-draw-update"
OUT = ROOT / "posts" / SLUG / "images" / "v2"
LAST_WEEK = 41                       # week of the year for October 9, 2026
METHOD = "https://github.com/Data4ThePeople/eia_data_visualizations/blob/main/DATASETS.md"
AP = {3: "March", 4: "April", 5: "May", 6: "June", 7: "July", 8: "Aug.", 9: "Sept.", 10: "Oct."}
BOLD = {"fontweight": "semibold"}
d4.use()


def must(name, got, want):
    if got != want:
        raise SystemExit(f"{name}: read {got}, published {want}")


def finish(fig, stem, rows, png=None, **meta):
    d4.save(fig, OUT / f"{png or stem}.png")
    plt.close(fig)
    with open(OUT / f"{stem}.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["date", "value", "series"])
        w.writerows(rows)
    d4.write_meta(OUT / stem, source="EIA Weekly Petroleum Status Report", data_through="2026-10-09",
                  cadence="weekly", method_link=METHOD, **meta)


def words(fig, x, y, items, size, gap=0.03):
    """A row of colored words. items = [(text, color)]."""
    r = fig.canvas.get_renderer()
    for text, c in items:
        t = fig.text(x, y, text, color=c, fontsize=size, va="center", **BOLD)
        x += t.get_window_extent(r).width / fig.bbox.width + gap


def war_weeks():
    w = pd.read_csv(ROOT / "data" / "weekly_draws.csv", parse_dates=["period"], index_col="period")
    d = w.loc["2026-03-06":"2026-10-09", ["commercial_chg", "spr_chg", "total_chg"]]
    d.columns = ["commercial", "spr", "total"]
    must("weeks", len(d), 32)
    must("total", bool((d.commercial + d.spr == d.total).all()), True)
    must("last week", int(d.total.iloc[-1]), -8557)
    must("largest", (str(d.total.idxmin().date()), int(d.total.min())), ("2026-05-15", -17783))
    return d / 1000


def bars(ax, d, tick=130):
    """Commercial and reserve stacked away from zero, with a black tick for the total."""
    neg, pos = pd.Series(0.0, d.index), pd.Series(0.0, d.index)
    for slot, col in enumerate(["commercial", "spr"]):
        v = d[col]
        ax.bar(d.index, v, width=5.4, bottom=neg.where(v < 0, pos), color=d4.SERIES[slot], linewidth=0.8, zorder=3)
        neg += v.clip(upper=0)
        pos += v.clip(lower=0)
    ax.scatter(d.index, d.total, marker="_", s=tick, color=d4.SERIES[2], linewidths=2.2, zorder=4)
    d4.zero_line(ax)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: AP.get(mdates.num2date(v).month, "")))
    ax.set_xlim(d.index[0] - pd.Timedelta(days=6), d.index[-1] + pd.Timedelta(days=6))
    ax.set_ylim(-21.8, 20.5)
    ax.set_yticks(range(-20, 21, 10))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}".replace("-", "−")))


def draws():
    d = war_weeks()
    fig = plt.figure(figsize=d4.SIZE_IN, dpi=d4.DPI)
    ax = fig.add_axes([0.075, 0.11, 0.905, 0.70])
    bars(ax, d)
    big, last = d.total.idxmin(), d.index[-1]
    ax.annotate(f"Largest: {-d.total[big]:.1f} million\nweek ending May 15", (big, d.total[big]), xytext=(-14, 7),
                textcoords="offset points", ha="right", va="center", fontsize=d4.NOTE_PT, color=d4.TEXT_MUTED,
                linespacing=1.25)
    t = d.total[last]
    ax.add_patch(plt.Rectangle((last - pd.Timedelta(days=4.4), t - 0.9), pd.Timedelta(days=8.8), -t + 1.8, fill=False,
                               edgecolor=d4.TEXT, lw=1.6, joinstyle="round", zorder=5))
    ax.annotate(f"Oct. 9: {-t:.1f} million,\nall commercial", (last, t), xytext=(12, -14), textcoords="offset points",
                ha="right", va="top", fontsize=d4.NOTE_PT, linespacing=1.25, **BOLD)
    words(fig, 0.015, 0.94, [("Commercial", d4.SERIES_TEXT[0]), ("Strategic Petroleum Reserve", d4.SERIES_TEXT[1]),
                             ("Total (black tick)", d4.SERIES_TEXT[2])], d4.LABEL_PT)
    fig.text(0.015, 0.865, "Million barrels, change from prior week", fontsize=d4.NOTE_PT, color=d4.TEXT_MUTED, va="center")
    finish(fig, "01-weekly-crude-draws",
           [(i.date(), round(v, 3), c) for c in d for i, v in d[c].items()],
           title="Weekly change in U.S. crude oil stocks since the war began",
           caption="Million barrels, change from prior week, weeks ending March 6 to October 9, 2026.", alt=ALT["draws"])


def history(product):
    """{year: (weeks, million barrels)} as saved in the published tool, checked against the CSV."""
    s = subprocess.run(["git", "-C", str(ROOT), "show", "52ec1b1:petroleum_seasonality_v2_viz.html"],
                       capture_output=True, text=True, check=True).stdout     # the page before its December 2026 redesign
    data, _ = json.JSONDecoder().raw_decode(s[s.index("{", s.index("const CHART_DATA")):])
    ys = {r["year"]: (np.array(r["x"]), np.array(r["y"]) / 1000) for r in data[product]}
    wk, v = ys[2026]
    ys = {y: x for y, x in ys.items() if y <= 2026}
    ys[2026] = (wk[wk <= LAST_WEEK], v[wk <= LAST_WEEK])
    c = pd.read_csv(ROOT / "data" / "weekly_draws.csv", parse_dates=["period"], index_col="period")[product] / 1000
    must(f"{product} 2026", ys[2026][1].tolist(), c.loc["2026"].tolist())
    must(f"{product} December 2025", ys[2025][1][-4:].tolist(), c.loc["2025"].tolist())
    return ys


def avg_band(ys):
    """Mean and 25th to 75th percentile of the years before 2026, by week. Same steps as
    avg_band() in animate_seasonality.py, repeated here because that file reads its arguments on import."""
    per = {}
    for y, (wk, v) in ys.items():
        if y < 2026:
            s = pd.Series(v).groupby(wk).mean()
            for w, x in s.reindex(range(s.index.min(), s.index.max() + 1)).interpolate().items():
                per.setdefault(w, []).append(x)
    w = sorted(per)
    return np.array(w), *(np.array([f(per[k]) for k in w]) for f in
                          (np.mean, lambda a: np.quantile(a, .25), lambda a: np.quantile(a, .75)))


def mix(a, b, t):
    return tuple((1 - t) * p + t * q for p, q in zip(to_rgb(a), to_rgb(b)))


def seasonality(product, stem, ylim, yticks, dy=-2, **meta):
    ys = history(product)
    prior = [y for y in sorted(ys) if y < 2026]
    decades = sorted({y // 10 * 10 for y in prior})
    # older decades light, newer decades dark: one gray ramp, so blue is only ever 2026
    shade = {k: mix(d4.GRID, d4.TEXT_MUTED, (k - 1980) / 40) for k in range(1980, 2030, 10)}
    aw, am, lo, hi = avg_band(ys)
    cw, cv = ys[2026]

    def frame(done, part=None, frac=1, n=0, avg=True):
        fig = plt.figure(figsize=d4.SIZE_IN, dpi=d4.DPI)
        ax = fig.add_axes([0.075, 0.14, 0.905, 0.60])
        ax.set_xlim(0.5, 52.5)
        ax.set_ylim(*ylim)
        ax.set_yticks(yticks)
        ax.set_xticks([1, 10, 20, 30, 40, 50])
        ax.set_xlabel("Week of year")
        if avg:
            ax.fill_between(aw, lo, hi, color=d4.CONTEXT, alpha=0.22, lw=0, zorder=1)
            ax.plot(aw, am, color=d4.TEXT, lw=2.4, ls=(0, (3, 2)), zorder=5, dash_capstyle="butt")
        for y in prior[:done]:
            ax.plot(*ys[y], color=shade[y // 10 * 10], lw=1, zorder=2 + (y - 1980) / 100)
        year, c = None, d4.TEXT_MUTED
        if part:
            wk, v = ys[part]
            m = max(2, round(len(wk) * frac))
            ax.plot(wk[:m], v[:m], color=d4.TEXT_MUTED, lw=1.8, zorder=4)
            year = part
        if n:
            ax.plot(cw[:n], cv[:n], color=d4.SERIES[0], lw=4, zorder=6)
            ax.plot(cw[n - 1], cv[n - 1], "o", ms=9, color=d4.SERIES[0], mec=d4.BG, mew=1.5, zorder=7)
            ax.annotate(f"{cv[n - 1]:.1f}", (cw[n - 1], cv[n - 1]), xytext=(10, dy), textcoords="offset points",
                        color=d4.SERIES_TEXT[0], fontsize=18, fontweight="bold", va="center", zorder=8,
                        bbox=dict(facecolor=d4.BG, edgecolor="none", pad=1.5, alpha=0.9))
            year, c = 2026, d4.SERIES_TEXT[0]
        if year:
            fig.text(0.98, 0.915, str(year), ha="right", va="center", color=c, fontsize=34, fontweight="bold")
        words(fig, 0.015, 0.945, [("2026", d4.SERIES_TEXT[0]), ("Past average (dashed)", d4.TEXT),
                                  ("Middle half of past years (band)", d4.TEXT_MUTED)], d4.NOTE_PT, 0.025)
        for i, k in enumerate(decades):
            x = 0.015 + i * 0.105
            fig.text(x, 0.875, f"{k}s", fontsize=d4.NOTE_PT, color=d4.TEXT_MUTED, va="center")
            fig.add_artist(plt.Line2D([x, x + 0.078], [0.842] * 2, color=shade[k], lw=4, solid_capstyle="butt"))
        fig.text(0.015, 0.785, "Million barrels", fontsize=d4.NOTE_PT, color=d4.TEXT_MUTED, va="center")
        return fig

    # same schedule as the old animation: past years rush by, then 2026 one week at a time
    plan = []
    for i, y in enumerate(prior):
        steps = 1 if y < 2000 else 2 if y < 2020 else 4
        plan += [(dict(done=i, part=y, frac=k / steps, avg=False), 80) for k in range(1, steps + 1)]
    plan.append((dict(done=len(prior)), 1200))
    plan += [(dict(done=len(prior), n=n), 240 if n < len(cw) - 4 else 400) for n in range(1, len(cw) + 1)]
    plan[-1] = (plan[-1][0], 5000)
    final = frame(**plan[-1][0])
    finish(final, stem, [(f"{y}-W{w:02d}", round(float(x), 3), str(y)) for y in sorted(ys) for w, x in zip(*ys[y])]
           + [(f"W{w:02d}", round(float(x), 3), name) for name, a in
              (("average of prior years", am), ("25th percentile", lo), ("75th percentile", hi)) for w, x in zip(aw, a)],
           png=stem + "-final", **meta)
    if "--still" in sys.argv:
        return
    imgs = []
    for kw, _ in plan:
        fig = frame(**kw)
        fig.canvas.draw()
        imgs.append(Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba()).convert("RGB"))
        plt.close(fig)
    pal = imgs[-1].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    p = pal.getpalette()
    for i in range(0, len(p), 3):     # the reduced palette turns white into a faint gray; put it back
        if min(p[i:i + 3]) >= 248:
            p[i:i + 3] = [255, 255, 255]
    pal.putpalette(p)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
    gif = OUT / f"{stem}.gif"
    q[0].save(gif, save_all=True, append_images=q[1:], duration=[t for _, t in plan], loop=0, optimize=True, disposal=1)
    print(f"{gif.name}: {len(imgs)} frames, {sum(t for _, t in plan) / 1000:.1f} s, {gif.stat().st_size / 1e6:.2f} MB")


def cover():
    """1680x1080: words on the left, the weekly bars on the right."""
    d = war_weeks()
    fig = plt.figure(figsize=(8.4, 5.4), dpi=200)
    ax = fig.add_axes([765 / 1680, 0.24, 785 / 1680, 0.60])
    bars(ax, d, tick=38)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(3, 5, 7, 9)))
    t = lambda y, s, size, font, c, w: fig.text(140 / 1680, 1 - y / 1080, s, fontsize=size * 0.36,  # noqa: E731
                                               family=font, color=c, fontweight=w, va="top")
    fig.add_artist(plt.Rectangle((140 / 1680, 1 - 338 / 1080), 64 / 1680, 8 / 1080, color=d4.ACCENT,
                                 transform=fig.transFigure))
    t(370, "DATA STORY", 30, "Inter", d4.ACCENT, "semibold")
    for i, s in enumerate(["U.S. crude oil", "stocks, week", "by week"]):
        t(432 + 76 * i, s, 64, "Schibsted Grotesk", d4.TEXT, "bold")
    for i, s in enumerate(["Weekly change since", "the war began in 2026"]):
        t(686 + 48 * i, s, 36, "Inter", d4.TEXT_MUTED, "normal")
    t(942, "Data 4 The People", 28, "Inter", d4.TEXT, "semibold")
    words(fig, 700 / 1680, 0.10, [("Commercial", d4.SERIES_TEXT[0]), ("Strategic Petroleum Reserve", d4.SERIES_TEXT[1]),
                                 ("Total", d4.SERIES_TEXT[2])], 12, 0.017)
    fig.text(700 / 1680, 0.89, "Million barrels", fontsize=13, color=d4.TEXT_MUTED, va="center")
    d4.save(fig, OUT / f"{SLUG}-hero-1680x1080.png")
    plt.close(fig)


ALT = {
    "draws": "Bar chart of the weekly change in U.S. crude oil stocks for the 32 weeks ending March 6 to October 9, 2026, "
             "in million barrels. Each bar is split into commercial stocks in blue and the Strategic Petroleum Reserve in "
             "orange, with a black tick for the total. Large orange draws fill May and June. The largest total draw is 17.8 "
             "million barrels in the week ending May 15. The last bar, October 9, is outlined: a blue-only draw of 8.6 "
             "million barrels.",
    "diesel": "Animated line chart of U.S. diesel and heating oil stocks in million barrels by week of the year. Each year "
              "from 1982 to 2025 is a gray line, darker for newer decades, with a dashed average and a gray band for the "
              "middle half of past years. The 2026 line is drawn last in bold blue, one week at a time. It drops below the "
              "band in late May, stays below it, and ends at 102.6 million barrels in week 41, below every past year at "
              "that point.",
    "gasoline": "Animated line chart of U.S. gasoline stocks in million barrels by week of the year. Each year from 1990 to "
                "2025 is a gray line, darker for newer decades, with a dashed average and a gray band for the middle half "
                "of past years. The 2026 line is drawn last in bold blue, one week at a time. It starts above the band, "
                "falls into it by late April, and ends at 208.3 million barrels in week 41, just below the average.",
}
JOBS = {
    "draws": draws,
    "diesel": lambda: seasonality("distillate", "02-diesel-seasonality", (75, 195), range(80, 181, 20), dy=-14,
                                  title="Diesel stocks by week of the year, 1982 to 2026", alt=ALT["diesel"],
                                  caption="Million barrels, weekly, through the week ending October 9, 2026."),
    "gasoline": lambda: seasonality("gasoline", "03-gasoline-seasonality", (165, 275), range(180, 261, 20),
                                    title="Gasoline stocks by week of the year, 1990 to 2026", alt=ALT["gasoline"],
                                    caption="Million barrels, weekly, through the week ending October 9, 2026."),
    "cover": cover,
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for job in [a for a in sys.argv[1:] if not a.startswith("--")] or JOBS:
        JOBS[job]()
