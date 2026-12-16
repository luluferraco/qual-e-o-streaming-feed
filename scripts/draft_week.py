#!/usr/bin/env python3
"""Create (or top up) the broadcasts file for the upcoming week, channels pre-filled from the fixed rules below.
The pre-fill is a starting guess: check it before merging. Existing entries are never changed. Usage: draft_week.py [--scoreboard sample.json]"""
import json, sys

import build_feed as feed


def upcoming(argv):
    sb = feed.load_scoreboard(argv)
    done = all(e.get("status", {}).get("type", {}).get("completed") for e in sb["events"])
    if done and "--scoreboard" not in argv:
        # ESPN has not rolled over yet: ask for the next week explicitly.
        sb = feed.fetch_scoreboard(
            f"?seasontype={sb['season']['type']}&week={sb['week']['number'] + 1}")
    return sb


def guess(sb, event):
    """Brazil's fixed slots (2026 season, regular season): Thursday and Sunday night on SporTV, Monday night on
    ESPN. Everything else starts on DAZN, whose Game Pass has every game. The Sunday afternoon ESPN, SporTV and
    ge tv picks, and Netflix or Prime specials, change weekly and are left to the person reviewing."""
    local = feed.kickoff_utc(event).astimezone(feed.EASTERN)
    if sb.get("season", {}).get("type") == 2 and local.hour >= 19:
        slot = {3: "sportv2", 6: "sportv2", 0: "disney"}.get(local.weekday())
        if slot:
            return [slot]
    return ["dazn"]


def draft(sb, existing):
    """Return (merged broadcasts, list of newly added game keys)."""
    merged, added = dict(existing), []
    merged.setdefault("_source", "channels are pre-filled guesses; check each one, keys are in data/channels.json")
    for e in sorted(sb["events"], key=feed.kickoff_utc):
        if e["shortName"] not in merged:
            local = feed.kickoff_utc(e).astimezone(feed.BRT)
            merged[e["shortName"]] = {"kickoffBRT": local.strftime("%Y-%m-%d %H:%M"), "channels": guess(sb, e)}
            added.append(e["shortName"])
    return merged, added


def main(argv):
    sb = upcoming(argv)
    if not sb["events"]:
        print("no games found; nothing to draft")
        return
    path = feed.ROOT / "data/broadcasts" / feed.week_file(sb)
    existing = json.loads(path.read_text()) if path.exists() else {}
    merged, added = draft(sb, existing)
    if not added:
        print(f"{path.name} already lists every game")
        return
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n")
    print(f"added {len(added)} games to {path.name}")


if __name__ == "__main__":
    main(sys.argv)
