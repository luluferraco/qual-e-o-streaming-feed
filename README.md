# qual-e-o-streaming (feed)

Builds `games.json`: this week's NFL games, where to watch each one in Brazil, and a link that
opens the app. Read by the apps in `qual-e-o-streaming-apps`.

Personal project. Not affiliated with or endorsed by the NFL, any broadcaster or any streaming service.

## Weekly routine
1. On Wednesday the "Weekly draft" workflow opens a PR with the games and kickoff times.
2. Fill in each `channel` (keys from `data/channels.json`) in that PR, then merge.

## Files
- `data/channels.json` – channel key -> name and deep link
- `data/broadcasts/<season>-wk<N>.json` (`-post<N>` for playoffs) – per game:
  `{"channel": "...", "override_url": "...", "note": "..."}`
- `schema/games.schema.json` – shape of the output
- `scripts/draft_week.py` – adds missing games with `channel: null`; never changes filled entries
- `scripts/build_feed.py` – writes `public/games.json` (not committed)
- `python3 -m unittest discover -s tests` – checks the scripts and every broadcasts file

Schedule data comes from an unofficial ESPN endpoint. Raw responses, scores and live status are not stored here.

Publishing with GitHub Pages is not set up yet; it needs this repo to be public.

## Link rules (tested on a real Apple TV, tvOS)
- Disney+ per game: `"override_url": "disneyplus://www.disneyplus.com/browse/entity-<uuid>"` (paste the iOS share link, swap `https://` for `disneyplus://`). Without it the game falls back to `disneyplus://` (opens the app only). Netflix is app-only (`nflx://` title links just open the app); same override mechanism if that changes.
- YouTube / ge tv: the app resolves the live video ID when you tap, then opens `youtube://www.youtube.com/watch?v=<id>` (also works: `youtube://watch/<id>`). Live ID comes from the canonical link of `https://www.youtube.com/@getv/live` when `"isLive":true`; otherwise fall back to `youtube://`.
- Not working on tvOS: `vnd.youtube://`, `youtube://watch?v=`, `youtube://www.youtube.com/live/<id>`, any `https` link for Disney+/YouTube/Prime, `aiv://aiv/search` (crashes Prime), DAZN (nothing opens).
