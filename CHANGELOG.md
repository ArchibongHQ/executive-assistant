# Changelog

## v0.5.1, 19 Dec 2026

Menu and motion build. Categories grouped in a colour menu: Today, Life, Money and papers, House and System, with badges, drag reorder and keyboard access. Phone layout uses bottom tabs plus a drawer for the full menu. Motion effects: rolling numbers, staggered panel entry, value change flash, press feedback, smooth tab and drag moves, 200 to 300 milliseconds, transform and opacity only, reduced motion respected, no scroll linked animation in work screens. Design sources probed: MotionSites, Publik Phigor gift page, React Bits, Watermelon UI, Kokonut UI, Apache ECharts and Anime.js, patterns applied clean room, no copied assets. Honest limit: an Instagram reel shared as a reference could not be read behind the signup wall, so nothing from it is in the dashboard. Docs in docs/MENU-AND-MOTION.md.

## v0.5.0, 18 Dec 2026

Top five dashboard additions. Morning and evening brief with Sunday weekly review. Habits and self improvement with streaks, heatmap and energy check in. Goals with months of freedom, shown as Unknown until the owner enters the figures. Subscriptions and bills radar, renewals and price rises as notifications, cancelling through the approval queue. Documents and expiry vault with warnings at 90, 30 and 7 days. Docs in docs/TOP-FIVE.md.

## v0.4.6, 18 Dec 2026

Lists category in the dashboard. Wishlist and checklists loaded from the owner Apple Notes, 19 wishlist items and 11 checklist items, with tick off, priority and budget notes. Home shows open items as notifications. Price watch shows budget and last seen price with source and date, no background scraping claimed. Docs in docs/LISTS.md.


## v0.4.5, 17 December 2026

- Live weather report at the top of Home: current condition, feels like, low and high, rain chance, humidity, wind, UV index, air quality, sunrise and sunset, hourly outlook, five day outlook and alerts.
- Weather uses the saved profile location, editable in Settings, defaulting to Calabar until the owner sets one.
- Source and last refresh time are shown. A failed refresh keeps the last good report with a stale label. Missing fields show as unavailable, never guessed.
- New `docs/WEATHER.md`. README and dashboard docs updated to match.

## v0.4.4, 15 December 2026

- README rebuilt to master README template standard: status table, screenshots, workflow, architecture, standard procedure, agent skill and MCP, principles, repository map, development commands, core concepts, release builds, legal and full licence.
- Real screenshots of the reference dashboard, desktop and phone, demo data labelled, in docs/screenshots/.

All notable changes to Executive Assistant are recorded here.
The format follows Keep a Changelog. Versions follow semantic versioning.

Executive Assistant is a personal life dashboard to help one busy owner run
health, money, family, documents and home admin with deterministic agents,
an approval queue and bring your own AI.

## [0.4.3] - Home design, ticker sources, health recommendations

- Home restored to the original reference design, fully clickable into categories, with Night and Day toggle top right under the ticker on the greeting line, choice saved.
- Clean room starfield background in day and night mode, subtle behind panels, no copied assets.
- Ticker adds Hacker News top stories, Product Hunt trending and Reddit trending topics. Rolling headlines are clickable links to the original source. Honest notes: Reddit r/Nigeria and r/business returned no posts at last check; Product Hunt shows rank without vote counts.
- Health category gains profile setup (weight, height, goals), medical report upload or typed summary, and daily recommendations for steps, sun exposure, sleep, water, vitamins, minerals and nutrition. Recommendations tick off as done, streaks are kept, and open items appear as notifications. General guidance only, not medical advice.

## [0.4.2] - Home notifications and music widget

- Home shows notifications only. Category settings and controls live in each category. Notifications are clickable into their category and speak through the voice queue when voice is on.
- Who this is for, Build phases, domains and connector status moved to Settings.
- Music is audio only through the official Spotify or Apple Music widget for the connected platform. Sign in inside the widget for full songs on a subscription; signed out plays previews.

## [0.4.0] - Dashboard sync

The hosted dashboard and this repository now describe the same product.
Everything below shipped on the dashboard first and is recorded here so a
downloaded copy matches what the owner sees.

### Added

- News ticker that rolls horizontally, continuous and seamless, in the
  style of a broadcast news channel. Nigerian and global headlines flow
  right to left under a red NEWS label, with pause and play, pause on
  hover, and separators between stories.
- Ticker settings in full: locations (Nigerian cities, global regions and
  custom locations), 12 news types, speed from slow to very fast with a
  fine slider, scrolling, one at a time and still modes, themes, freshness
  window, sort order, watch and exclude keywords, excluded sources,
  auto refresh and display toggles. Default roll speed is 130.
- Searchable All headlines list beside the ticker.
- Colour branded categories. Approvals, to-dos, calendar, documents,
  health, money, family, news, music, voice, smart home, home lab and the
  rest each own a colour and icon across tab, header, icon chip and item
  markers, in light and dark. Labels stay, so colour is never the only
  signal.
- Drag friendly left bar. Category tabs reorder by pointer drag or
  keyboard, the order is saved, and a reset option restores the default.
- Dedicated category views. Home stays the general view with edits and
  controls for all categories. Tapping a category in the left bar opens a
  full view for only that category. Every dedicated view ends with its
  Digest, its Notifications and its Connection settings at the bottom, in
  that order.
- Voice on the dashboard. A Voice tab, a top Voice on or off button and a
  full Voice notifications panel. When voice is on, new approvals,
  deadlines, to-dos, decisions, inbox counts and the top new headline
  queue as they land and are spoken aloud in priority order. Quiet hours
  22:00 to 07:00 hold non urgent items and show them as held. Settings
  cover categories, voice engine (browser, device system or bring your
  own AI endpoint), voice choice, speed, volume, pitch and language, with
  test voice, read summary, speak typed text and a microphone button for
  Ask input.
- Music tab with playlist import and streaming, no paid account needed.
  Paste a public Spotify, Apple Music or YouTube playlist link, or paste
  a song list for private playlists. Songs match to YouTube public
  listings by themselves and matching runs to completion after import,
  with no button to press. Play all, Shuffle or tap any song to stream
  inside the dashboard through the official YouTube player. No Spotify
  Premium, no Apple developer account, no sign in, no keys.
- Smart Home category. All 17 brands listed by honest integration tier,
  each with connection settings and a ? connect guide on its card. The
  same cards sit in Settings under Connections.
- Home Lab category. A register for the hub, servers, services, storage
  and network devices, with address and last recorded status, plus
  connection settings and ? connect guides.
- Motion throughout the dashboard: rolling numbers, staggered panels,
  value change flash, press feedback, drag lift, skeleton states and
  ticker pause on hover. Transform and opacity only, reduced motion
  respected, no scroll linked animation inside operations screens.

### Changed

- Ticker mode default is the horizontal roll. Saved speed, locations,
  types and filters carry over.
- Category navigation opens dedicated views instead of filtering the
  Home view.

### Honest limits

- Voice speaks while the dashboard is open. If it is closed, queued items
  wait for the next visit. Voice starts off and needs one tap to arm,
  because browsers require a user gesture before speech.
- The bring your own AI voice plays from a local or no key endpoint,
  because no key is stored in the dashboard.
- Private playlists cannot be read from a link. Use a public link or a
  pasted song list. A YouTube match can occasionally be wrong or missing,
  and missing songs are marked not found, never faked.
- The dashboard cannot reach a home network by itself. Smart Home and
  Home Lab hold settings and recorded status. Tokens stay in the owner
  vault, never in the page.

## [0.3.0] - Voice, music, VLC player, smart home

### Added

- Voice notifications module: priority queue with urgent, high, normal
  and low bands, first in first out inside a band, dedupe inside five
  minutes, quiet hours deferral to the window end, category switches,
  and announcement templates for approvals, deadlines, health, money and
  news. Backends are payload builders for system speech, an OpenAI
  compatible speech endpoint named by environment variable only, and
  browser speech synthesis. Text is passed as a single argument or on
  standard input, so shell injection is structurally impossible.
- Music module: track, playlist and playback device models, Spotify and
  Apple Music adapter interfaces with tokens named by environment
  variable only, a unified playlist registry, and music schedules with
  weekday aware next run, conflict detection, volume ramp and fade out.
  Generic wake, focus and wind down presets included.
- Native VLC player integration: per operating system detection, libvlc
  loading through ctypes with an honest unavailable state, remote control
  and HTTP interface command builders bound to localhost, a player queue
  with repeat and shuffle, scheduled playback with start and stop times
  and volume ramp, media library scan and M3U read and write. Fallback
  detection for mpv and ffplay.
- Smart home and home lab module: a 17 brand registry covering Philips
  Hue, Aqara, SwitchBot, TP-Link Kasa, Samsung SmartThings, Google Home,
  Apple Home, Home Assistant, Crestron, Savant, Control4, Patobe Smart
  Homes, Lead Automation Technology, Delan Technologies, ADT, Vivint and
  SimpliSafe. Each brand carries category, protocols, local or cloud
  control, auth type with environment variable names only, capabilities
  and an honest integration tier: direct API, via Home Assistant, via
  Matter, or integrator only. Command builders for Hue, Kasa and Home
  Assistant. Scene runner is dry run by default.
- Docs: VOICE.md, MUSIC.md, PLAYER.md and SMART-HOME.md with connect
  steps, settings tables and honest limits per brand.

### Security

- Locks, cameras, alarms, security panels and garage doors always need
  owner approval. The gate cannot be configured away.
- Secret looking values are rejected where an environment variable name
  is expected.

### Honest limits

- Spotify playback control through the API needs Premium and an awake
  Connect device. Apple Music needs a paid developer account for a
  MusicKit token and has no server side remote playback. The dashboard
  music tab in 0.4.0 removes both dependencies for everyday listening.
- Spotify and Apple Music streams cannot play inside VLC. They are
  protected catalogues. VLC plays your own files and streams.
- Scheduled playback fires only while the host process is running.
- Google Home and Apple Home integrate through Matter sharing, not a
  direct API. Crestron, Savant, Control4 and the Nigerian integrators
  are controllable only through interfaces the installer exposes.

## [0.2.1] - News ticker

### Added

- News ticker module: Nigerian and global headlines from public RSS and
  Atom feeds. Locations cover Nigeria, Lagos, Abuja, Rivers, Cross
  River, Africa, Global and custom locations. Types cover politics,
  business, tech, sports, entertainment, health, world and general.
- Ticker settings with validation: speed presets slow 30, normal 60,
  fast 120 and very fast 200 pixels per second, exact speed override,
  pause on hover, include and exclude keywords, source allow and block
  lists, breaking only, maximum headlines, refresh minutes, language,
  direction, source and time display, and custom feeds.
- Feed registry by location and type. BBC and Al Jazeera feeds are
  marked verified. Nigerian feeds from Premium Times, Punch, Vanguard,
  Channels TV, Daily Trust, The Guardian Nigeria, Nairametrics,
  BusinessDay, Complete Sports, The Tide and CrossRiverWatch are marked
  unverified pending a live check. Dead feeds are skipped, never faked.
- Dedupe by normalised title and ranking that puts breaking first, then
  newest, then Nigeria before global. Ticker payload in JSON with an
  honest empty state.
- Docs: NEWS-TICKER.md with the full settings table and selection
  pipeline.

## [0.2.0] - Phases 2 to 4

### Added

- Phase 2, iCloud and health: read only iCloud adapter with a fetch only
  interface and CalDAV and CardDAV parsers, config by environment
  variable names only. Apple Health export parser for XML and JSON with
  summaries. Documents vault with renewal alerts at 90, 30 and 7 days
  and expired, shaped as approval items.
- Phase 2, money: bank statement CSV parser with flexible columns,
  decimal maths and currency agnostic handling, transaction categoriser,
  subscription scanner, tax tracker and anomaly flags. No bank login,
  ever. Statement upload only.
- Phase 3, family and registers: permission matrix with owner, admin,
  member and viewer roles, sensitive domains hidden from member and
  viewer, invite flow and audit log. Car, house and insurance registers
  with coming up dates. Allowlisted Shortcuts registry where unknown
  shortcuts are refused and high risk approval cannot be configured away.
- Phase 3, desktop and dashboard: improved single file dashboard with
  demo data labelled, approval queue first, heartbeat, light and dark.
  Tauri desktop scaffold with config, capabilities and per operating
  system installer notes.
- Phase 4, predictive and emergency: deadline forecast from median
  interval, cash flow trend, health trend flags and renewal scanner.
  Every prediction carries evidence, a confidence note and a not advice
  label. Thin data returns insufficient data. Emergency pack export is
  owner token gated with a SHA-256 manifest and a dashboard safe summary.
  Daily brief composer for 06:00 with text and HTML output.
- Agent tool surface extended with health summary, money status, vault
  alerts and emergency summary read tools, each honestly reporting not
  connected until data is linked.

### Honest limits

- CalDAV collection discovery and recurrence expansion are not
  implemented. They need a real account to verify.
- Health export is a snapshot. Live sync depends on a phone connector.
- The Tauri scaffold is not compiled. It needs Rust, generated icons and
  one build per operating system. Unsigned installers trip SmartScreen
  and Gatekeeper.
- Money import is CSV only, no PDF. Ambiguous slash dates read day
  first.
- Persistence is in memory and JSON until the Life Graph database lands.

## [0.1.0] - Phase 1, triage and approval queue

### Added

- Inbox triage: every message classified by bucket and score across
  deadline, security, money, papers, health, work and newsletter, with
  the action it needs.
- Approval queue: risk tiered decisions ranked for one tap approve or
  reject. Bulk actions are queued, never auto run. Sending, deleting,
  paying, submitting and sharing always wait for the owner.
- Heartbeat: a ping every 60 seconds from a deterministic script, not a
  model. Three missed pings show amber, ten raise an alert. Daily brief
  at about 06:00 local time.
- Dashboard: greeting, ask anything bar, metric cards, approval queue
  first, activity log and a 90 day timeline. Demo data is labelled demo
  and never presented as yours.
- Bring your own AI: any OpenAI compatible endpoint with base URL, model
  and the name of the environment variable holding the key. The key
  itself never enters config, files or logs. The model judges and
  drafts. It never does arithmetic or deadlines. No key means
  deterministic mode.
- Agent native surface: MCP and JSON stdio tools, a command line
  interface and AGENT.md, so Claude, Codex, OpenCode or any coding agent
  can drive it with no model inside the product. Write, send, pay,
  delete, submit and share tools are owner token gated.
- User agnostic first run: no name, mailbox, country or currency baked
  in. Personal data lives in the user store, never in the repository.
- Product requirements document, security checklist, continuous
  integration and the first test suite.
- MIT licence. Owner named as Peter Archibong (ArchibongHQ) in the
  licence and maintainer line only.

[0.4.0]: https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.4.0
[0.3.0]: https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.3.0
[0.2.1]: https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.2.1
[0.2.0]: https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.2.0
[0.1.0]: https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.1.0
