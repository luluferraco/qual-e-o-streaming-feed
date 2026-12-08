#!/usr/bin/env python3
"""Join ESPN's NFL scoreboard with hand-curated Brazil broadcasts -> public/games.json.
Stdlib only. Usage: build_feed.py [--scoreboard sample.json]"""
import json, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
BRT = timezone(timedelta(hours=-3))  # Brazil has no DST
SCHEMA_VERSION = 1


def fetch_scoreboard(query=""):
    with urllib.request.urlopen(ESPN + query, timeout=30) as r:
        return json.load(r)


def load_scoreboard(argv):
    if "--scoreboard" in argv:
        return json.loads(Path(argv[argv.index("--scoreboard") + 1]).read_text())
    return fetch_scoreboard()


def week_file(sb):
    """Playoff week numbers restart at 1, so they need their own file names."""
    prefix = "post" if sb["season"].get("type") == 3 else "wk"
    return f"{sb['season']['year']}-{prefix}{sb['week']['number']}.json"


def kickoff_utc(event):
    return datetime.fromisoformat(event["date"].replace("Z", "+00:00"))


def check_broadcasts(broadcasts, channels):
    """A null channel means "not filled in yet" and is allowed."""
    errors = []
    for key, entry in broadcasts.items():
        if key.startswith("_"):
            continue
        if "channel" not in entry:
            errors.append(f"{key}: missing 'channel'")
        elif entry["channel"] is not None and entry["channel"] not in channels:
            errors.append(f"{key}: unknown channel '{entry['channel']}'")
    return errors


def build_feed(sb, channels, broadcasts):
    games = []
    for e in sb["events"]:
        b = broadcasts.get(e["shortName"]) or {}
        key = b.get("channel")
        ch = channels[key] if key else None
        utc = kickoff_utc(e)
        games.append({
            "id": e["id"], "name": e["name"], "shortName": e["shortName"],
            "kickoffUTC": utc.isoformat(), "kickoffBRT": utc.astimezone(BRT).isoformat(),
            "channel": key,
            "channelName": ch["name"] if ch else None,
            "resolver": ch.get("resolver") if ch else None,
            "url": (b.get("override_url") or ch["url"]) if ch else None,
            "note": b.get("note"),
        })
    games.sort(key=lambda g: g["kickoffUTC"])
    return {"schemaVersion": SCHEMA_VERSION,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "season": sb["season"]["year"], "week": sb["week"]["number"], "games": games}


def main(argv):
    sb = load_scoreboard(argv)
    channels = json.loads((ROOT / "data/channels.json").read_text())
    bpath = ROOT / "data/broadcasts" / week_file(sb)
    broadcasts = json.loads(bpath.read_text()) if bpath.exists() else {}
    if not bpath.exists():
        print(f"warning: {bpath.name} missing; all games get channel=null", file=sys.stderr)

    errors = check_broadcasts(broadcasts, channels)
    if errors:
        sys.exit("invalid broadcasts file:\n" + "\n".join(errors))

    out = build_feed(sb, channels, broadcasts)
    (ROOT / "public").mkdir(exist_ok=True)
    (ROOT / "public/games.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"wrote {len(out['games'])} games for {out['season']} week {out['week']}; "
          f"{sum(1 for g in out['games'] if g['channel'] is None)} without a channel")


if __name__ == "__main__":
    main(sys.argv)
