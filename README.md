# qual-e-o-streaming (feed)

Builds `games.json`: this week's NFL games, where to watch each one in Brazil, and a link that
opens the app. Read by the apps in `qual-e-o-streaming-apps`.

Personal project. Not affiliated with or endorsed by the NFL, any broadcaster or any streaming service.

## Weekly routine
1. On Wednesday at 10:30 (Brazil) the "Weekly draft" workflow opens a PR with the games and kickoff times.
2. Check each `channels` list (keys from `data/channels.json`) in that PR, then merge. Lists are pre-filled: Thursday and
   Sunday night `sportv2`, Monday night `disney`, the rest `dazn`. Fix the two Sunday ESPN games, the SporTV and ge tv
   afternoon games, and any Netflix or Prime game.

## Files
- `data/channels.json` – channel key -> name, tier and deep link
- `data/broadcasts/<season>-wk<N>.json` (`-post<N>` for playoffs) – per game:
  `{"channels": ["getv", {"channel": "disney", "override_url": "..."}], "note": "..."}`
- `schema/games.schema.json` – shape of the output
- `scripts/draft_week.py` – adds missing games with pre-filled `channels`; never changes filled entries
- `scripts/build_feed.py` – writes `public/games.json` (this week) plus `public/weeks.json` and
  `public/weeks/<id>.json` (every past week that has a file in `data/broadcasts/`, same shape, schedule and channels only,
  no scores). Past schedules are read from ESPN at build time, so the only thing kept in the repo is each week's channels. (not committed)
- `site/index.html` – the public page listing the week's games
- `python3 -m unittest discover -s tests` – checks the scripts and every broadcasts file

Schedule data comes from an unofficial ESPN endpoint. Raw responses, scores and live status are not stored here.

## Published feed
- Data for the apps: https://luluferraco.github.io/qual-e-o-streaming-feed/games.json
- Page for people: https://luluferraco.github.io/qual-e-o-streaming-feed/

The "Publish" workflow rebuilds both on every push to `main` (so merging the weekly PR publishes it)
and every 6 hours. The shape of `games.json` is described in `schema/games.schema.json`.

## Several channels per game
List every Brazilian channel, in any order. A plain key uses the default link; use
`{"channel": "...", "override_url": "..."}` for a link to that exact game. The single-channel form
`{"channel": "...", "override_url": "..."}` still works.

The build picks the primary one and keeps the rest in `secondary`, ordered by:
1. `tier` in `data/channels.json`, lowest first: TV Globo (1), ge tv (2), SporTV / ESPN-Disney+ / Prime / Netflix (3), DAZN with Game Pass (4)
2. link quality: a link to the exact game (`override_url` or a live resolver) before one that only opens the app
3. the order you listed them

`redzone` is `secondaryOnly` (never primary) and is added automatically to regular-season Sunday afternoon
games (kickoff from 13:00 and before 19:00 US Eastern), so not to Sunday Night Football or the early
international games. On those games it
is listed in `secondary`, like any other extra channel. Its link only opens Disney+; a RedZone link is not tested yet.
The `globo` link has not been tested on an Apple TV either.

## Link rules (tested on a real Apple TV, tvOS)
- Disney+ per game: `"override_url": "disneyplus://www.disneyplus.com/browse/entity-<uuid>"` (paste the iOS share link, swap `https://` for `disneyplus://`). Without it the game falls back to `disneyplus://` (opens the app only). Netflix is app-only (`nflx://` title links just open the app); same override mechanism if that changes.
- YouTube / ge tv: the app resolves the live video ID when you tap, then opens `youtube://www.youtube.com/watch?v=<id>` (also works: `youtube://watch/<id>`). Live ID comes from the canonical link of `https://www.youtube.com/@getv/live` when `"isLive":true`; otherwise fall back to `youtube://`.
- Not working on tvOS: `vnd.youtube://`, `youtube://watch?v=`, `youtube://www.youtube.com/live/<id>`, any `https` link for Disney+/YouTube/Prime, `aiv://aiv/search` (crashes Prime), DAZN (nothing opens).
