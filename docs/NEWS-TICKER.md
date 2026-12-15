# News ticker, Nigerian + global headlines

A scrolling headline ticker for the dashboard, fully customisable in settings.
Deterministic core (`src/news.py`, stdlib only): settings validation, RSS/Atom
parsing, dedupe, filtering, ranking, JSON payload. Fetching is a thin wrapper;
a dead feed is skipped, never fatal. No model, no personal data.

## Settings (all customisable)

| Setting | Options | Default |
|---|---|---|
| `locations` | nigeria, lagos, abuja, rivers, cross-river, africa, global (multi-select) | nigeria + global |
| `custom_locations` | free-text place names (paired with custom feeds) |, |
| `news_types` | politics, business, tech, sports, entertainment, health, world, general | general, politics, business |
| `speed` | slow 30 / normal 60 / fast 120 / very_fast 200 px-per-second | normal |
| `speed_px_per_sec` | exact override, 5 to 500 | preset |
| `pause_on_hover` | true/false | true |
| `include_keywords` | headline must match at least one (if set) |, |
| `exclude_keywords` | headline dropped on any match |, |
| `sources_allow` / `sources_block` | source name lists |, |
| `max_headlines` | 1 to 200 | 30 |
| `refresh_minutes` | 1 to 1440 | 15 |
| `language` | e.g. `en`, `en-NG` | en |
| `breaking_only` | only breaking/urgent/alert headlines | false |
| `show_source`, `show_time` | display toggles | true |
| `direction` | left / right scroll | left |
| `custom_feeds` | your own `{source, url, location, type}` RSS/Atom feeds |, |

Invalid settings return a list of plain-language errors from
`TickerSettings.validate()`, the dashboard shows them, nothing silently breaks.

## How headlines are chosen

1. Feeds resolve from location × type in the registry (+ custom feeds), deduped.
2. Each feed parses (RSS 2.0 and Atom); bad XML yields nothing, not a crash.
3. Same story from multiple feeds dedupes by normalised title.
4. Keyword, source and breaking-only filters apply.
5. Ranking: breaking first, then newest, Nigeria before global on ties,
   capped at `max_headlines`.
6. `ticker_payload()` returns JSON: settings echoed (incl. px/sec for the
   scroll animation), count, headlines with source/link/time/breaking flag,
   and an honest empty state with a fix-it message.

## Sources and honesty

BBC and Al Jazeera public RSS endpoints are long-stable and marked
`verified: true` in the registry. Nigerian/state feeds (Premium Times, Punch,
Vanguard, Channels TV, Daily Trust, Guardian Nigeria, Nairametrics,
BusinessDay, Complete Sports, The Tide, CrossRiverWatch, AllAfrica) use their
conventional `/feed/` endpoints and are marked **`verified: false`** until a
live check confirms each one, the coordinator should run one fetch pass and
flip flags with evidence, dropping any that 404. Headlines link to the
publisher; the ticker shows title/source/time only, never full article text.

## Wiring (coordinator)

- MCP read tool: `news_ticker` (settings in, payload out); settings saved via
  the existing settings store.
- Dashboard: ticker strip under the greeting; scroll speed from `px_per_sec`,
  pause on hover/touch, reduced-motion = static list, breaking items styled
  distinctly, click opens the publisher link.
- Refresh on `refresh_minutes`; cache last good payload so a network blip
  shows slightly old headlines with their timestamps, not a blank strip.

## Community sources (v0.4.3)

- Hacker News top stories, Product Hunt trending and Reddit trending
  topics join the Nigeria and global news feeds.
- Every rolling headline is a clickable link to its original source.
  Pause on hover keeps links easy to tap.
- Reddit default communities: technology, world news, Nigeria, business
  and startups, editable in ticker settings. Honest note: r/Nigeria and
  r/business returned no posts at last check, so those slots stay empty
  until posts arrive. Nothing is faked to fill them.
- Product Hunt shows rank order. The public feed carries no vote counts,
  so no vote number is shown or invented.
