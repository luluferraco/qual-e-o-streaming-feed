#!/usr/bin/env python3
"""Join ESPN's NFL scoreboard with hand-curated Brazil broadcasts -> public/games.json.
Stdlib only. Usage: build_feed.py [--scoreboard sample.json]"""
import json, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
BRT = timezone(timedelta(hours=-3))  # Brazil has no DST
EASTERN = ZoneInfo("America/New_York")
SCHEMA_VERSION = 1
LINK_RANK = {"event": 0, "channel": 1, "app": 2}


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


def listed_channels(entry):
    """The entry's channels as [{"channel": key, "override_url": url}], from either form:
    "channels": ["getv", {"channel": "disney", "override_url": "..."}]
    "channel": "disney", "override_url": "..."        (single channel)"""
    if "channels" in entry:
        return [{"channel": c} if isinstance(c, str) else c for c in entry["channels"]]
    return [entry] if entry.get("channel") else []


def check_broadcasts(broadcasts, channels):
    """A null channel or an empty list means "not filled in yet" and is allowed."""
    errors = []
    for key, entry in broadcasts.items():
        if key.startswith("_"):
            continue
        if ("channel" in entry) == ("channels" in entry):
            errors.append(f"{key}: needs 'channels' (or 'channel'), not both")
            continue
        if "channels" in entry:
            if "override_url" in entry:
                errors.append(f"{key}: put 'override_url' inside the item in 'channels'")
            if not isinstance(entry["channels"], list):
                errors.append(f"{key}: 'channels' must be a list")
                continue
        seen = set()
        for item in listed_channels(entry):
            name = item.get("channel") if isinstance(item, dict) else None
            if not isinstance(name, str) or name not in channels:
                errors.append(f"{key}: unknown channel '{name or item}'")
            elif name in seen:
                errors.append(f"{key}: channel '{name}' listed twice")
            else:
                seen.add(name)
    return errors


def auto_added(rule, sb, utc):
    """RedZone: regular-season Sunday afternoon games (kickoff from 13:00, before 19:00 US Eastern).
    Sunday Night Football and the early international games are not on it."""
    if rule != "sunday_afternoon" or sb["season"].get("type") != 2:
        return False
    eastern = utc.astimezone(EASTERN)
    return eastern.weekday() == 6 and 13 <= eastern.hour < 19


def broadcast(key, channels, override_url=None):
    ch = channels[key]
    exact = override_url or ch.get("resolver")
    return {"channel": key, "channelName": ch["name"],
            "url": override_url or ch["url"], "resolver": ch.get("resolver"),
            "link": "event" if exact else ch.get("link", "app")}


def rank(entry, sb, utc, channels):
    """Return (primary or None, secondary list), best first: tier, then link quality, then listed order."""
    found = [broadcast(i["channel"], channels, i.get("override_url")) for i in listed_channels(entry)]
    listed = {b["channel"] for b in found}
    found += [broadcast(k, channels) for k, ch in channels.items()
              if k not in listed and auto_added(ch.get("autoAdd"), sb, utc)]
    found.sort(key=lambda b: (channels[b["channel"]].get("secondaryOnly", False),
                              channels[b["channel"]]["tier"], LINK_RANK[b["link"]]))
    if found and not channels[found[0]["channel"]].get("secondaryOnly"):
        return found[0], found[1:]
    return None, found


def build_feed(sb, channels, broadcasts):
    games = []
    for e in sb["events"]:
        b = broadcasts.get(e["shortName"]) or {}
        utc = kickoff_utc(e)
        primary, secondary = rank(b, sb, utc, channels)
        games.append({
            "id": e["id"], "name": e["name"], "shortName": e["shortName"],
            "kickoffUTC": utc.isoformat(), "kickoffBRT": utc.astimezone(BRT).isoformat(),
            **(primary or dict.fromkeys(("channel", "channelName", "url", "resolver", "link"))),
            "secondary": secondary,
            "note": b.get("note"),
        })
    games.sort(key=lambda g: g["kickoffUTC"])
    return {"schemaVersion": SCHEMA_VERSION,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "season": sb["season"]["year"], "week": sb["week"]["number"], "games": games}


def parse_week_id(stem):
    """'2026-wk15' -> (2026, 2, 15); '2026-post1' -> (2026, 3, 1)."""
    year, rest = stem.split("-", 1)
    kind = "post" if rest.startswith("post") else "wk"
    return int(year), (3 if kind == "post" else 2), int(rest[len(kind):])


def build_history(channels, current, fetch=fetch_scoreboard):
    """One feed per week that has a broadcasts file, built the same way as games.json (schedule and channels only,
    no scores). The schedule is read from ESPN again for each past week, so nothing from ESPN is stored in the repo.
    Returns {week id: feed}; a week ESPN cannot serve is skipped, never a reason to stop publishing."""
    weeks = {}
    for path in sorted((ROOT / "data/broadcasts").glob("*.json"), key=lambda p: parse_week_id(p.stem)):
        year, season_type, number = parse_week_id(path.stem)
        try:
            if (current["season"]["year"], current["season"].get("type"), current["week"]["number"]) == (year, season_type, number):
                sb = current
            else:
                sb = fetch(f"?dates={year}&seasontype={season_type}&week={number}")
            broadcasts = json.loads(path.read_text())
            errors = check_broadcasts(broadcasts, channels)
            if errors:
                raise ValueError("; ".join(errors))
            weeks[path.stem] = build_feed(sb, channels, broadcasts)
        except Exception as e:  # noqa: BLE001 - history is optional
            print(f"warning: skipping {path.stem}: {e}", file=sys.stderr)
    return weeks


def week_index(weeks, current_id):
    return {"schemaVersion": SCHEMA_VERSION,
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "current": current_id,
            "weeks": [{"id": wid, "season": f["season"], "week": f["week"], "type": parse_week_id(wid)[1],
                       "firstKickoffBRT": f["games"][0]["kickoffBRT"] if f["games"] else None,
                       "url": f"weeks/{wid}.json"}
                      for wid, f in sorted(weeks.items(), key=lambda kv: parse_week_id(kv[0]))]}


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
    weeks = build_history(channels, sb) if "--scoreboard" not in argv else {}
    (ROOT / "public/weeks").mkdir(exist_ok=True)
    for wid, feed_ in weeks.items():
        (ROOT / "public/weeks" / f"{wid}.json").write_text(json.dumps(feed_, ensure_ascii=False, indent=2))
    (ROOT / "public/weeks.json").write_text(
        json.dumps(week_index(weeks, Path(week_file(sb)).stem), ensure_ascii=False, indent=2))
    print(f"wrote {len(weeks)} week files for the history")
    print(f"wrote {len(out['games'])} games for {out['season']} week {out['week']}; "
          f"{sum(1 for g in out['games'] if g['channel'] is None)} without a channel")


if __name__ == "__main__":
    main(sys.argv)
