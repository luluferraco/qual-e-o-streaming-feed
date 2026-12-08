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

    def test_bad_entries_are_reported(self):
        errors = feed.check_broadcasts({"A @ B": {"channel": "typo"}, "C @ D": {}}, self.channels)
        self.assertEqual(len(errors), 2)

    def test_committed_broadcast_files_are_valid(self):
        for path in sorted((ROOT / "data/broadcasts").glob("*.json")):
            with self.subTest(path.name):
                self.assertEqual(feed.check_broadcasts(json.loads(path.read_text()), self.channels), [])

    def test_draft_keeps_what_was_filled_in(self):
        merged, added = draft_week.draft(self.sb, {"KC @ BUF": {"channel": "getv"}})
        self.assertEqual(merged["KC @ BUF"], {"channel": "getv"})
        self.assertEqual(added, ["GB @ LAR"])
        self.assertIsNone(merged["GB @ LAR"]["channel"])

    def test_playoffs_get_their_own_file_name(self):
        self.sb["season"]["type"] = 3
        self.assertEqual(feed.week_file(self.sb), "2026-post12.json")


if __name__ == "__main__":
    unittest.main()
