# U.S. Petroleum Inventories — Weekly Seasonality

Exploratory analysis of weekly U.S. petroleum stock data from the Energy Information Administration (EIA), with interactive seasonality charts published via [Data 4 The People](https://www.data4thepeople.com).

## Project layout

| Location | Contents |
|----------|----------|
| `*.html` (repo root) | The live visualizations — they stay in the root so existing links keep working |
| `scripts/` | Build, publishing, and automation scripts (Python + Bash) |
| `media/` | Animated GIF exports of the visualizations |
| `docs/` | The WordPress embed guide |
| `archive/` | The original notebook/`.xls` workflow, v1–v3 charts (superseded), and the retired Windows automation (`weekly_update.ps1`, `publish_embed.ps1`) |

## Data

Four EIA weekly ending-stocks series, all in thousand barrels, fetched live from the EIA API on each build (endpoint `https://api.eia.gov/v2/petroleum/stoc/wstk/data/`; the API key lives in `.env` as `EIA_API_KEY`):

| Series | Description | Start |
|--------|-------------|-------|
| WCRSTUS1 | Crude Oil (incl. SPR) | Aug 1982 |
| WGTSTUS1 | Total Gasoline | Jan 1990 |
| WDISTUS1 | Distillate Fuel Oil (Diesel) | Aug 1982 |
| WCSSTUS1 | Crude Oil in Strategic Petroleum Reserve (SPR) | Aug 1982 |

Week number is computed as `(day-of-year − 1) ÷ 7 + 1`, capped at 52.

### Saved data and tracker feed

`scripts/tracker_feed.py` saves the API data and writes the feed the website's data tracker card reads (D4-346):

| File | Contents |
|------|----------|
| `data/weekly_stocks.csv` | Every week since 1982: crude oil incl. SPR, commercial crude, SPR, distillate, gasoline (thousand barrels) |
| `data/release_dates.csv` | The day each week's data was first seen here (seeded from the "data up to" commits, then added to by the script) |
| `latest.json` (repo root) | Headline number (U.S. commercial crude stocks, million barrels), change since last week, `data_date`, `release_date` (observed: the day the data was first seen), estimated `next_release`, and the other series under `details`. Published at `https://data4thepeople.github.io/eia_data_visualizations/latest.json` |

`weekly_update.sh` runs it after the charts and commits both files with them. It writes nothing if the EIA's newest week is only partly posted. Run by hand: `.venv/bin/python scripts/tracker_feed.py`. `release_date` is when the script first saw the week, so it is when the data was out by, not the EIA's publish time (the update only runs Wednesday and Thursday, so a missed run makes it later). `next_release` is the usual Wednesday pattern, not the EIA calendar, and `next_release_is_estimate` says so.

## Visualizations

Two build scripts generate three HTML files, all in the repo root; each opens directly in a browser (self-contained, no charting library, light mode only):

| Output (root) | Built by | Description |
|---------------|----------|-------------|
| `petroleum_seasonality_v2_viz.html` | `scripts/petroleum_seasonality_v2.py` | Seasonality chart: one line per year (1982–present) on a week 1–52 axis, current year in bold red, prior years colored by decade; product pills and decade toggles. This is the file published to the embeds repo. |
| `petroleum_seasonality_animation.html` | `scripts/petroleum_seasonality_v2.py` | The same chart with a replay animation that draws each year's line in chronological order, with speed controls. |
| `inventory_dot_strip_viz.html` | `scripts/inventory_dot_strip.py` | Dot strip: for a selected week of the year, every year is one dot — see the next section. |

**Dependencies:** `pandas`, `requests`, `python-dotenv` (see `requirements.txt`; installed in the repo's `.venv`).

Run the scripts from the repo root so the HTML lands in the root and `.env` resolves:

```bash
.venv/bin/python scripts/petroleum_seasonality_v2.py
.venv/bin/python scripts/inventory_dot_strip.py
```

Earlier iterations — the `eia_exploration.ipynb` notebook, manual `.xls` downloads, and `petroleum_seasonality_v1/v2/v3.html` — are preserved in `archive/`.

## Dot strip — where the current year stands

`scripts/inventory_dot_strip.py` fetches the same four series via the EIA API and generates `inventory_dot_strip_viz.html`, a standalone dot-strip visualization. For a selected week of the year, every year (1982–present) is one dot on a horizontal axis in thousand barrels, so the current year can be compared against the full history at the same point in the season. Prior-year median, mean, and IQR are overlaid, and the hover readout shows each year's distance from the prior-year median. Decade chips in the legend highlight a decade Tableau-style (everything else dims; the stats never change), a play button animates through the current year's weeks, and the week selector is capped at the latest week with current-year data.

The seasonality chart takes address options: `?product=crude_oil|gasoline|distillate|spr`, and `?through=2026-06-19` to open it as it stood that week, with a "Show the latest week" button. Dated posts use `?through=`.

The look and behavior of the pages live in `scripts/templates/`: `seasonality.html` and `dot_strip.html`, plus `shared.css`, `shared.js` and `d4tp_chart.css` (the site's chart theme, copied from the D4TP process folder). `scripts/viz_page.py` turns the EIA data into the pages' data and fills the templates. Inside an article frame a chart fills the frame's height and does not scroll. A link can open one view: `?product=gasoline`, `?decades=2010,2020`, `?week=20`.

In both build scripts, EIA API calls retry automatically on timeouts, dropped connections, and 5xx errors — the API is known to stall around release time. 

## Automated weekly update

`scripts/weekly_update.sh` automates the weekly refresh of this repo. It:

1. Pulls the latest from `origin`
2. Runs `petroleum_seasonality_v2.py` (builds the seasonality viz and the animation page) and `inventory_dot_strip.py`
3. Reads the latest data date from the build output and computes the week number (`(day-of-year − 1) ÷ 7 + 1`, capped at 52)
4. Commits the three HTML files with the message `week NN, data up to YYYY-MM-DD` and pushes — **only if** that data date is newer than the last `data up to ...` commit. If the EIA hasn't released new data yet, it exits without committing, so it's safe to run any time.

A systemd user timer (`eia-weekly-update.timer`) runs it every **Wednesday at 2:00 PM** Mountain time (4 PM ET, after the EIA API data is available at 1 PM ET), with a **Thursday 2:00 PM fallback** for holiday weeks when the EIA delays the report. On a normal week the Thursday run finds nothing new and exits quietly. If the machine was off at trigger time, the run starts as soon as it's back (`Persistent=true`); lingering is enabled so it runs without a login session.

Every run appends to `weekly_update.log` in the repo root (gitignored). If a week's commit didn't appear, check there first.

### The page's "Updated" date

After a weekly update reaches GitHub, `scripts/update_prismic.py` changes the "Updated" date and the schema's `dateModified` on the [methodology page](https://www.data4thepeople.com/p/methodology-the-petroleum-inventory-seasonality-ch) and leaves a draft in Prismic's Migration Release. Publishing it is a manual step. If the page is already dated after the newest data, it does nothing.

It runs on a Mac, not on the machine that updates the charts: Wednesday and Thursday at 4:30 PM and Monday at 11:00 AM Eastern, through launchd. It only reads GitHub and changes nothing in this repo. Log: `logs/update_prismic.log` (gitignored).

```bash
.venv/bin/python scripts/update_prismic.py -n --force   # show what it would change, send nothing
cp scripts/launchd/org.data4thepeople.inventorypage-weekly.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/org.data4thepeople.inventorypage-weekly.plist
```

Posts that open the chart at a past week with `?through=` keep their own dates.

### Slack notifications

The script posts to #research through a Slack incoming webhook and tags you. It reports success (with a link to the published page) and failure (with the reason). On Thursday it warns only if no new data has arrived all week. Settings live in `.env` (gitignored):

```
EIA_API_KEY=...
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
SLACK_USER_ID=U0XXXXXXX     # your Slack member ID (profile > ... > Copy member ID)
```

If `SLACK_WEBHOOK_URL` is missing, the script just logs that and continues.

### Setup on a new Debian machine

```bash
sudo apt install -y python3-venv
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# create .env (see above); the SSH key must be registered with GitHub (remote is git@github.com:...)
git config user.name "..." && git config user.email "..."
mkdir -p ~/.config/systemd/user
cp scripts/systemd/eia-weekly-update.* ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now eia-weekly-update.timer
sudo loginctl enable-linger "$USER"     # run without being logged in
```

### Running and inspecting

```bash
scripts/weekly_update.sh               # full run: pull, regenerate, commit + push if new data
scripts/weekly_update.sh --no-push     # same, but commit locally without pushing (testing)
scripts/weekly_update.sh --test-notify # send a test Slack message and exit
systemctl --user list-timers eia-weekly-update.timer   # next/last run
systemctl --user start eia-weekly-update.service       # run now through systemd
journalctl --user -u eia-weekly-update.service         # service output
```

### Verifying the systemd run

The script can be run by hand, but the timer runs it through systemd, which has a different environment (no shell profile, minimal `PATH`). To confirm that path works without waiting for the schedule:

```bash
systemctl --user start eia-weekly-update.service   # blocks until the run finishes
systemctl --user status eia-weekly-update.service  # "Active: inactive (dead)" + "status=0/SUCCESS" means it worked
journalctl --user -u eia-weekly-update.service -n 30 --no-pager
tail -20 weekly_update.log
```

Expected result when the week's data is already published: the log shows `no new data yet (latest is YYYY-MM-DD, already published) - nothing to do`, the service exits 0, and no Slack message is sent (except the Thursday "no data all week" warning). A failure shows `FAILED: <reason>` in the log, exits 1, and posts the reason to Slack. Check the schedule with `systemctl --user list-timers eia-weekly-update.timer`. After editing the files in `scripts/systemd/`, copy them to `~/.config/systemd/user/` and run `systemctl --user daemon-reload`.

### Windows version (archived)

The original PowerShell automation (`weekly_update.ps1`, run by a Windows Task Scheduler task, plus `publish_embed.ps1` for the retired embeds repo) is kept in `archive/` in case it's needed again. `weekly_update.ps1` locates the repo root as the parent of its own folder, so it still works from `archive/`. It expects `.venv\Scripts\python.exe`, and the Task Scheduler task must point at its new path. `publish_embed.ps1` has hard-coded Windows paths and is no longer needed.

The seasonality page is published on the Data 4 The People site, which reads the data from this repo, so no separate embed step is needed.
