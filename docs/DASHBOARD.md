# Reference Dashboard

One file: `app/index.html`. Open it in any modern browser. No build step, no
server, no account. All data in the file is demo data and is labelled as such.
Nothing personal ships in it.

## What it shows

- Colour branded categories in the left bar: Approvals, To-dos, Calendar,
  Documents, Health, Money, Family, News, Voice, Music, Smart Home,
  Home Lab and Settings. Each keeps its colour in the tab, header and cards.
  Labels stay visible, so colour is never the only signal.
- Drag to rearrange the left bar. The order is saved in localStorage on that
  device, with a reset button.
- Home is the general view of every category. Tapping a category opens a
  dedicated view for only that category. Every dedicated view ends with
  Digest, Notifications and Connection settings, in that order.
- CNN style news ticker: headlines roll right to left in a seamless loop,
  pause on hover or with the Pause button. Speed setting defaults to 130
  pixels per second and is saved on the device.
- Voice panel: browser speechSynthesis. When voice is on, notifications
  pushed to the queue are spoken as they land while the page is open.
  Controls cover on and off, speed, volume and quiet hours. Quiet hours
  hold non urgent items. Urgent items still speak.
- Music panel: import a public Spotify, Apple Music or YouTube playlist
  link, or paste a song list for private playlists. No Premium account and
  no developer account. YouTube links play in the embedded official player.
  Other songs link to a YouTube search for the public listing, because this
  static reference file cannot run the matching service. The hosted app
  matches songs to listings automatically after import.
- Smart Home: all 17 brands with honest tiers (Direct API, Via Home
  Assistant, Via Matter, Integrator only) and a ? connect guide on every
  card. Locks, cameras and alarms always need owner approval.
- Home Lab register: hub, servers, services and network entries with
  recorded status, saved in localStorage.

- Home follows the original reference design and everything on it is
  clickable into its category. Night and Day toggle sits top right under
  the ticker on the greeting line and the choice is saved. A clean room
  starfield background runs behind panels in both modes.
- Live weather at the top of Home, using the saved profile location
  from Settings, default Calabar. Current condition, feels like, low
  and high, rain, humidity, wind, UV, air quality, sunrise, sunset,
  hourly and five day outlook, alerts, source, refresh time and a
  stale label when a refresh fails. See `docs/WEATHER.md`.
- Health recommendations: profile setup, medical report upload or typed
  summary, daily tick off list with streaks and notifications. See
  `docs/HEALTH-RECOMMENDATIONS.md`.

## Honest limits

- This is a reference front end with demo data. It does not read mail,
  health, money or home devices by itself.
- A web page cannot reach a home network. Connection settings here record
  status and guidance only. Tokens and keys stay in the owner vault, never
  in the page or in localStorage.
- Voice speaks only while the page is open. Browsers may need one tap
  before speech is allowed.
- Music matching can pick a wrong or missing public listing. The hosted
  app marks those. This file links to search instead of guessing.
- Reduced motion is respected: the ticker stops rolling and panel motion
  is removed.

## Settings saved on the device

localStorage keys, all prefixed `ea.`: rail order, ticker speed, voice
preferences, imported track list and home lab entries. Clear site data to
reset everything.

Lists category holds wishlist and checklist items with tick off, priority and budget notes. Open items show on Home as notifications. See LISTS.md.

Top five additions: brief, habits, goals, subscriptions radar and documents expiry vault. Months of freedom reads Unknown until figures are entered. See TOP-FIVE.md.

Grouped colour menu: Today, Life, Money and papers, House and System. Phone bottom tabs with a drawer for the full menu. Motion: rolling numbers, staggered entry, value flash, press feedback, smooth tab and drag, reduced motion respected. See MENU-AND-MOTION.md.
