#!/usr/bin/env python3
"""After a weekly data update, mark the inventory methodology page as updated in Prismic.

Runs on Eric's Mac (scripts/launchd/, Wednesday and Thursday 16:30, Monday 11:00 Eastern). The charts themselves are
updated and pushed by scripts/weekly_update.sh on another machine. This script only reads GitHub: it fetches origin
and looks for the newest "week NN, data up to YYYY-MM-DD" commit. It never changes a file in this checkout or pushes.

If the page's schema dateModified is older than that commit, two things change on the page and nothing else:

  updated_date          today
  schema dateModified   now, on every node that carries it

(The Dataset's temporalCoverage is open-ended, "1982-01-01/..", so it needs no weekly change.) The page goes to
Prismic's Migration API, which puts it in the Migration Release as a draft. Publishing stays a manual step in Prismic.

Which version it starts from: drafts cannot be read back, so the script keeps a copy of what it last sent
(logs/prismic-last-push.json, not in git). If the published page is older than that copy, a draft is still waiting, and
the script builds on the copy. Otherwise it builds on the published page. A draft of this page sent some other way (by
hand or with the POST.md importer) and not yet published is not visible here and would be overwritten, so publish
such a draft before the next run.

Keys come from ~/.claude/d4tp-process/.env: PRISMIC_TOKEN (write), PRISMIC_REPO, PRISMIC_ACCESS_TOKEN (read).

  .venv/bin/python scripts/update_prismic.py               # update the draft if the page is behind the data
  .venv/bin/python scripts/update_prismic.py -n            # show what would change, send nothing
  .venv/bin/python scripts/update_prismic.py -n --force    # the same, even if the page is not behind
  .venv/bin/python scripts/update_prismic.py --scheduled   # as launchd runs it: log to a file, show an alert box
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_env  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
UID = "methodology-the-petroleum-inventory-seasonality-ch"
DOC_ID = "ah2knREAACoAZVOe"
PAGE = f"https://www.data4thepeople.com/p/{UID}"
LOGS = ROOT / "logs"
LAST_PUSH = LOGS / "prismic-last-push.json"
MIGRATION_API = "https://migration.prismic.io/documents"
SLICE_KEYS = ("slice_type", "slice_label", "variation", "version", "items", "primary")


class Problem(Exception):
    """Something went wrong that the log and the alert should name."""


def when(s):
    return datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", s.replace("Z", "+00:00")))


def newest_week():
    """(data week, time it was committed) of the newest weekly update on GitHub."""
    for attempt in range(3):
        r = subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "main"], capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            break
        if attempt < 2:
            time.sleep(30)
    else:
        raise Problem("could not reach GitHub: " + r.stderr.strip()[:200])
    out = subprocess.run(["git", "-C", str(ROOT), "log", "FETCH_HEAD", "-1", "-E", "--grep=^week [0-9]+, data up to ", "--format=%cI %s"],
                         capture_output=True, text=True, check=True).stdout.strip()
    m = re.match(r"(\S+) week \d+, data up to (\d{4}-\d\d-\d\d)", out)
    if not m:
        raise Problem("no weekly update commit found on GitHub")
    return m[2], when(m[1])


def http(url, *, method="GET", headers=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:   # never print the address: it carries the read token
        raise Problem(f"Prismic answered {e.code}: {e.read().decode()[:300]}") from None


def read_published():
    repo, token = os.environ["PRISMIC_REPO"], os.environ["PRISMIC_ACCESS_TOKEN"]
    base = f"https://{repo}.cdn.prismic.io/api/v2"
    api = http(f"{base}?" + urllib.parse.urlencode({"access_token": token}))
    master = next(r["ref"] for r in api["refs"] if r.get("isMasterRef"))
    q = urllib.parse.urlencode({"access_token": token, "ref": master, "q": f'[[at(my.blog_post.uid,"{UID}")]]'})
    hits = http(f"{base}/documents/search?{q}")["results"]
    if not hits or hits[0]["id"] != DOC_ID:
        raise Problem(f"published page {UID} ({DOC_ID}) not found")
    return hits[0]


def to_migration(v):
    """Content API shapes to Migration API shapes: images and document links by id."""
    if isinstance(v, list):
        return [to_migration(x) for x in v]
    if not isinstance(v, dict):
        return v
    if v.get("link_type") == "Document" and v.get("id"):
        return {"link_type": "Document", "id": v["id"]}
    if "dimensions" in v and "id" in v and "url" in v:
        return {k: v[k] for k in ("id", "alt", "copyright", "dimensions", "edit") if k in v}
    return {k: to_migration(x) for k, x in v.items() if k not in ("key", "isBroken")}


def published_payload(doc):
    data = {k: v for k, v in doc["data"].items() if v is not None}
    data["slices"] = [{k: s[k] for k in SLICE_KEYS if k in s} for s in data.get("slices", [])]
    return {"uid": doc["uid"], "tags": doc["tags"], "data": to_migration(data)}


def modified(schema_text):
    """The Article's dateModified in a schema."""
    schema = json.loads(schema_text)
    article = next((n for n in schema.get("@graph", [schema]) if n.get("@type") == "Article"), {})
    if not article.get("dateModified"):
        raise Problem("the page's schema has no Article dateModified; not sending")
    return when(article["dateModified"])


def run(dry=False, force=False):
    """Returns a message when a draft was sent, None when there was nothing to do."""
    d4tp_env.load_env()
    for k in ("PRISMIC_TOKEN", "PRISMIC_REPO", "PRISMIC_ACCESS_TOKEN"):
        if not os.environ.get(k):
            raise Problem(f"{k} is not set in ~/.claude/d4tp-process/.env")
    week, committed = newest_week()
    doc = read_published()
    payload, base = published_payload(doc), f"published page, {doc['last_publication_date']}"
    last = json.loads(LAST_PUSH.read_text()) if LAST_PUSH.exists() else None
    if last and when(last["pushed_at"]) > when(doc["last_publication_date"]):
        payload, base = last["payload"], f"last push, {last['pushed_at']} (a draft is waiting)"
    data = payload["data"]
    old = modified(data["schema"])
    if old >= committed and not force:
        print(f"nothing to do: the page is dated {old.isoformat()}, after the data through {week} went up ({committed.isoformat()})")
        return None

    now = datetime.now().astimezone().replace(microsecond=0)
    before = data.get("updated_date")
    # Replace the text, not the parsed object, so the rest of the schema stays word for word.
    data["schema"] = re.sub(r'("dateModified"\s*:\s*")[^"]*(")', lambda m: m[1] + now.isoformat() + m[2], data["schema"])
    data["updated_date"] = now.date().isoformat()
    if modified(data["schema"]) != now:
        raise Problem("the schema date did not change; not sending")
    print(f"base: {base}\n  updated_date: {before} -> {data['updated_date']}\n  dateModified: {old.isoformat()} -> {now.isoformat()}")
    if dry:
        print("dry run: nothing sent")
        return None
    http(f"{MIGRATION_API}/{DOC_ID}", method="PUT", body=payload, headers={
        "Authorization": f"Bearer {os.environ['PRISMIC_TOKEN']}", "repository": os.environ["PRISMIC_REPO"], "Content-Type": "application/json"})
    LOGS.mkdir(exist_ok=True)
    LAST_PUSH.write_text(json.dumps({"pushed_at": datetime.now().astimezone().isoformat(), "payload": payload}, indent=2))
    msg = f"Data through {week} is live. The page's new date is a draft in the Migration Release; publish it there."
    print(msg)
    return msg


def alert(title, text):
    script = 'on run a\ndisplay alert (item 1 of a) message (item 2 of a) buttons {"Open page", "OK"} default button "OK" giving up after 43200\nend run'
    r = subprocess.run(["osascript", "-e", script, title, text], capture_output=True, text=True)
    if "button returned:Open page" in r.stdout:
        subprocess.run(["open", PAGE])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", "--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="go ahead even if the page is not behind the data")
    ap.add_argument("--scheduled", action="store_true")
    a = ap.parse_args()
    if a.scheduled:
        LOGS.mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(LOGS / "update_prismic.log", "a", buffering=1)
        print(f"\n=== {datetime.now().astimezone():%Y-%m-%d %H:%M %Z} ===")
    try:
        msg = run(a.dry_run, a.force)
    except Exception as e:
        print(f"FAILED: {e}") if isinstance(e, Problem) else traceback.print_exc()
        if a.scheduled:
            alert("Inventory page date update failed", f"{e if isinstance(e, Problem) else type(e).__name__}. Details in logs/update_prismic.log.")
        return 1
    if msg and a.scheduled:
        alert("Inventory page date updated", msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
