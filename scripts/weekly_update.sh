#!/usr/bin/env bash
# Weekly EIA visualization update (Linux port of weekly_update.ps1).
#
# Regenerates the three HTML visualizations, and if the EIA data is newer than
# the last published week, commits them with "week NN, data up to YYYY-MM-DD"
# and pushes to origin. Safe to run any time: when no new data has been
# released yet (e.g. a holiday-delayed report), it logs and exits without
# committing, so the Thursday fallback run is a no-op after a successful
# Wednesday run.
#
# Usage:
#   scripts/weekly_update.sh            # normal (commit + push)
#   scripts/weekly_update.sh --no-push  # commit locally but don't push (testing)
#   scripts/weekly_update.sh --test-notify  # send a test Slack message and exit
#
# Scheduled by the systemd user timer eia-weekly-update.timer (see scripts/systemd/).
# Log: weekly_update.log in the repo root (gitignored).

set -uo pipefail

NO_PUSH=0
TEST_NOTIFY=0
[[ "${1:-}" == "--no-push" ]] && NO_PUSH=1
[[ "${1:-}" == "--test-notify" ]] && TEST_NOTIFY=1

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$REPO/.venv/bin/python"
LOG="$REPO/weekly_update.log"
HTML_FILES=(
  petroleum_seasonality_v2_viz.html
  petroleum_seasonality_animation.html
  inventory_dot_strip_viz.html
)
# Tracker feed for the website's data tracker card (scripts/tracker_feed.py).
FEED_FILES=(
  latest.json
  data/weekly_stocks.csv
  data/release_dates.csv
)

log() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG"; }

PAGE_URL="https://www.data4thepeople.com/p/methodology-the-petroleum-inventory-seasonality-ch"

# Read one KEY from .env without sourcing it (no code execution).
env_get() { grep -m1 "^$1=" "$REPO/.env" 2>/dev/null | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'; }

# Slack notification: notify <ok|warn|fail> <message>. Posts to the channel behind
# SLACK_WEBHOOK_URL (.env) and tags SLACK_USER_ID. Never fails the run itself.
notify() {
  local kind="$1" msg="$2" hook uid tag icon text
  hook="$(env_get SLACK_WEBHOOK_URL)"; uid="$(env_get SLACK_USER_ID)"
  if [[ -z "$hook" ]]; then log "slack not configured (SLACK_WEBHOOK_URL missing) - not notifying"; return 0; fi
  [[ -n "$uid" ]] && tag="<@$uid> " || tag=""
  case "$kind" in
    ok)   icon=":white_check_mark:"; text="$tag$icon EIA weekly viz update done. $msg
<$PAGE_URL|View the published page>" ;;
    warn) icon=":warning:";          text="$tag$icon EIA weekly viz update: $msg" ;;
    *)    icon=":x:";                text="$tag$icon EIA weekly viz update FAILED: $msg
Log: $LOG on $(hostname)" ;;
  esac
  local payload
  payload="$("$PY" -c 'import json,sys;print(json.dumps({"text":sys.argv[1]}))' "$text")" || return 0
  curl -fsS -m 20 -X POST -H 'Content-type: application/json' --data "$payload" "$hook" >>"$LOG" 2>&1 \
    || log "slack notification failed to send"
  return 0
}

fail() {
  log "FAILED: $*"
  notify fail "$*"
  exit 1
}

# GitHub over SSH occasionally drops connections; retry network git commands.
git_net() {
  local attempt
  for attempt in 1 2 3; do
    if git -C "$REPO" "$@" >>"$LOG" 2>&1; then return 0; fi
    if (( attempt < 3 )); then
      log "git $* failed, retrying in 30s (attempt $attempt/3)"
      sleep 30
    fi
  done
  return 1
}

if (( TEST_NOTIFY )); then
  notify ok "(Test message - no update was run.)"
  log "test notification sent"
  exit 0
fi

cd "$REPO" || fail "cannot cd to $REPO"
log "=== weekly update started ==="

[[ -x "$PY" ]] || fail "$PY not found - create the venv (see README)"

# Pull first - the repo gets pushes from elsewhere.
git_net pull --no-rebase || fail "git pull failed after 3 attempts (see $LOG)"

log "running petroleum_seasonality_v2.py"
"$PY" scripts/petroleum_seasonality_v2.py >>"$LOG" 2>&1 \
  || fail "petroleum_seasonality_v2.py failed (see $LOG)"

log "running inventory_dot_strip.py"
dot_out="$("$PY" scripts/inventory_dot_strip.py 2>>"$LOG")" \
  || fail "inventory_dot_strip.py failed (see $LOG)"
while IFS= read -r line; do log "  $line"; done <<<"$dot_out"

log "running tracker_feed.py"
"$PY" scripts/tracker_feed.py >>"$LOG" 2>&1 \
  || fail "tracker_feed.py failed (see $LOG)"

# Latest data date, from the script's own sanity-check line.
data_date="$(grep -oP 'Last available week of data: \K\d{4}-\d{2}-\d{2}' <<<"$dot_out" | head -1)"
[[ -n "$data_date" ]] || fail "could not find the data date in inventory_dot_strip.py output"

# Week number, same formula as the Python scripts: (day-of-year - 1) / 7 + 1, capped at 52.
doy=$((10#$(date -d "$data_date" +%j)))
week=$(( (doy - 1) / 7 + 1 ))
(( week > 52 )) && week=52

# Only publish when the data is newer than the last "data up to ..." commit.
last_msg="$(git log --grep='data up to' -1 --format=%s)"
if [[ "$last_msg" =~ data\ up\ to\ ([0-9]{4}-[0-9]{2}-[0-9]{2}) ]]; then
  last_date="${BASH_REMATCH[1]}"
  if [[ ! "$data_date" > "$last_date" ]]; then
    log "no new data yet (latest is $data_date, already published) - nothing to do"
    # Quiet on a normal Thursday (Wednesday already published); warn if this week's data never arrived.
    age=$(( $(date +%s) - $(git log --grep='data up to' -1 --format=%ct) ))
    if [[ "$(date +%u)" == "4" ]] && (( age > 3*86400 )); then
      notify warn "No new EIA data as of Thursday (latest is still $data_date). The release may be delayed; check eia.gov and rerun scripts/weekly_update.sh."
    fi
    exit 0
  fi
fi

if [[ -z "$(git status --porcelain -- "${HTML_FILES[@]}" "${FEED_FILES[@]}")" ]]; then
  log "data date $data_date is new but no HTML changed - nothing to commit"
  notify warn "Data date $data_date is new but no HTML changed, so nothing was committed."
  exit 0
fi

message="week $week, data up to $data_date"
git add -- "${HTML_FILES[@]}" "${FEED_FILES[@]}"
git commit -m "$message" >>"$LOG" 2>&1 || fail "git commit failed (see $LOG)"
log "committed: $message"

if (( NO_PUSH )); then
  log "--no-push set: skipping push"
else
  git_net push || fail "git push failed after 3 attempts (see $LOG)"
  log "pushed to origin"
fi

log "=== weekly update finished ==="
notify ok "Published: $message"
exit 0
