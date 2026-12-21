import json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_feed as feed
import draft_week

TYPES = {"string": str, "integer": int, "object": dict, "array": list, "null": type(None)}


def load(path):
    return json.loads((ROOT / path).read_text())


def check(value, schema, where="$"):
    """Covers only the JSON Schema keywords that games.schema.json uses."""
    if "enum" in schema and value not in schema["enum"]:
        raise AssertionError(f"{where}: expected one of {schema['enum']}")
    if "const" in schema and value != schema["const"]:
        raise AssertionError(f"{where}: expected {schema['const']}")
    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not isinstance(value, tuple(TYPES[t] for t in allowed)):
            raise AssertionError(f"{where}: expected {allowed}")
    for key in schema.get("required", []):
        if key not in value:
            raise AssertionError(f"{where}: missing {key}")
    for key, sub in schema.get("properties", {}).items():
        if isinstance(value, dict) and key in value:
            check(value[key], sub, f"{where}.{key}")
    if "items" in schema:
        for i, item in enumerate(value):
            check(item, schema["items"], f"{where}[{i}]")


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.sb = load("tests/fixtures/scoreboard.json")
        self.channels = load("data/channels.json")

    def test_output_matches_schema_and_is_sorted(self):
        out = feed.build_feed(self.sb, self.channels, {"KC @ BUF": {"channel": "getv"}})
        check(out, load("schema/games.schema.json"))
        self.assertEqual([g["shortName"] for g in out["games"]], ["GB @ LAR", "KC @ BUF"])
        self.assertIsNone(out["games"][0]["url"])
        self.assertEqual(out["games"][1]["resolver"]["type"], "youtube_live")

    def test_override_url_wins(self):
        out = feed.build_feed(self.sb, self.channels,
                              {"KC @ BUF": {"channel": "disney", "override_url": "disneyplus://x"}})
        self.assertEqual(out["games"][1]["url"], "disneyplus://x")

    def test_history_builds_one_feed_per_broadcasts_file(self):
        calls = []
        def fetch(query):
            calls.append(query)
            return self.sb
        weeks = feed.build_history(self.channels, self.sb, fetch)
        self.assertEqual(list(weeks), sorted(p.stem for p in (ROOT / "data/broadcasts").glob("*.json")))
        self.assertTrue(all("dates=2026&seasontype=2&week=" in q for q in calls))
        for f in weeks.values():
            check(f, load("schema/games.schema.json"))
        index = feed.week_index(weeks, "2026-wk15")
        self.assertEqual([w["id"] for w in index["weeks"]], list(weeks))

    def test_history_skips_a_week_espn_cannot_serve(self):
        def fetch(query):
            raise OSError("down")
        weeks = feed.build_history(self.channels, self.sb, fetch)
        current = f"{self.sb['season']['year']}-wk{self.sb['week']['number']}"
        self.assertEqual(list(weeks), [current])  # only the week already in hand is built

    def game(self, entry, date="2026-11-26T21:25Z"):
        self.sb["events"] = [{"id": "1", "name": "A at B", "shortName": "A @ B", "date": date}]
        out = feed.build_feed(self.sb, self.channels, {"A @ B": entry})
        check(out, load("schema/games.schema.json"))
        return out["games"][0]

    def keys(self, game):
        return game["channel"], [b["channel"] for b in game["secondary"]]

    def test_channels_are_ranked_by_tier(self):
        game = self.game({"channels": ["dazn", "sportv2", "getv", "globo"]})
        self.assertEqual(self.keys(game), ("globo", ["getv", "sportv2", "dazn"]))

    def test_same_tier_prefers_the_event_link(self):
        game = self.game({"channels": ["sportv2", {"channel": "disney", "override_url": "disneyplus://x"}]})
        self.assertEqual(self.keys(game), ("disney", ["sportv2"]))
        self.assertEqual((game["url"], game["link"]), ("disneyplus://x", "event"))
        self.assertEqual(game["secondary"][0]["link"], "app")

    def test_same_tier_and_link_keeps_listed_order(self):
        self.assertEqual(self.keys(self.game({"channels": ["disney", "sportv2"]})), ("disney", ["sportv2"]))
        self.assertEqual(self.keys(self.game({"channels": ["sportv2", "disney"]})), ("sportv2", ["disney"]))

    def test_redzone_is_secondary_on_sunday_afternoon_games(self):
        sunday_afternoon, sunday_night = "2026-11-29T21:25Z", "2026-11-30T01:20Z"
        self.assertEqual(self.keys(self.game({"channel": "dazn"}, sunday_afternoon)), ("dazn", ["redzone"]))
        self.assertEqual(self.keys(self.game({"channels": []}, sunday_afternoon)), (None, ["redzone"]))
        self.assertEqual(self.keys(self.game({"channel": "dazn"}, sunday_night)), ("dazn", []))
        self.assertEqual(self.keys(self.game({"channel": "dazn"})), ("dazn", []))  # Thursday
        london_morning = "2026-11-29T14:30Z"  # 09:30 US Eastern
        self.assertEqual(self.keys(self.game({"channel": "dazn"}, london_morning)), ("dazn", []))
        early_window = "2026-11-29T18:00Z"  # 13:00 US Eastern
        self.assertEqual(self.keys(self.game({"channel": "dazn"}, early_window)), ("dazn", ["redzone"]))
        self.sb["season"]["type"] = 3
        self.assertEqual(self.keys(self.game({"channel": "dazn"}, sunday_afternoon)), ("dazn", []))

    def test_bad_channel_lists_are_reported(self):
        errors = feed.check_broadcasts({
            "A @ B": {"channels": ["getv", "typo"]},
            "C @ D": {"channels": ["getv", "getv"]},
            "E @ F": {"channels": "getv"},
            "G @ H": {"channel": "getv", "channels": []},
            "I @ J": {"channels": ["disney"], "override_url": "disneyplus://x"},
        }, self.channels)
        self.assertEqual(len(errors), 5)

    def test_bad_entries_are_reported(self):
        errors = feed.check_broadcasts({"A @ B": {"channel": "typo"}, "C @ D": {}}, self.channels)
        self.assertEqual(len(errors), 2)

    def test_committed_broadcast_files_are_valid(self):
        for path in sorted((ROOT / "data/broadcasts").glob("*.json")):
            with self.subTest(path.name):
                self.assertEqual(feed.check_broadcasts(json.loads(path.read_text()), self.channels), [])

    def test_draft_prefills_the_fixed_slots(self):
        def guess(date, season_type=2):
            return draft_week.guess({"season": {"type": season_type}}, {"date": date})[0]
        self.assertEqual(guess("2026-12-18T01:15Z"), "sportv2")  # Thursday night
        self.assertEqual(guess("2026-12-21T01:20Z"), "sportv2")  # Sunday night
        self.assertEqual(guess("2026-12-22T01:15Z"), "disney")   # Monday night
        self.assertEqual(guess("2026-12-20T18:00Z"), "dazn")     # Sunday afternoon
        self.assertEqual(guess("2027-01-19T01:15Z", 3), "dazn")  # playoffs have no fixed slot

    def test_draft_keeps_what_was_filled_in(self):
        merged, added = draft_week.draft(self.sb, {"KC @ BUF": {"channel": "getv"}})
        self.assertEqual(merged["KC @ BUF"], {"channel": "getv"})
        self.assertEqual(added, ["GB @ LAR"])
        self.assertEqual(merged["GB @ LAR"]["channels"], ["dazn"])
        self.assertEqual(feed.check_broadcasts(merged, self.channels), [])

    def test_playoffs_get_their_own_file_name(self):
        self.sb["season"]["type"] = 3
        self.assertEqual(feed.week_file(self.sb), "2026-post12.json")


if __name__ == "__main__":
    unittest.main()
