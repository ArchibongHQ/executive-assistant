# Playlist Import and YouTube Streaming

Import a playlist and stream it inside the Executive Assistant, with no
paid account anywhere in the chain. No Spotify Premium. No Apple
developer account. No sign in. No API key.

## How it works

1. Paste a public playlist link, or paste a song list.
2. The track list is read from the public page, or from the pasted text.
3. Every song matches to a public YouTube listing by itself. Matching
   runs to completion in batches with progress shown. Nobody presses a
   button again and again.
4. Play all, shuffle, or tap any song. Playback streams through
   YouTube's official embed player on the youtube-nocookie host.

## Accepted links

| Service | Example shape | Notes |
| --- | --- | --- |
| Spotify | `open.spotify.com/playlist/<id>` | Share links and `spotify:playlist:<id>` both work. Albums work too. |
| Apple Music | `music.apple.com/<country>/playlist/<name>/<id>` | The country code is kept as the storefront. Albums work too. |
| YouTube | `youtube.com/playlist?list=<id>` | A watch link with a `list` parameter works too. |
| YouTube Music | `music.youtube.com/playlist?list=<id>` | Detected as its own service. |

Only public links can be read. A private playlist link returns nothing
useful, by design of the source service. For private playlists, copy
the song list from the app and paste it instead.

## Pasted song list

One song per line:

```text
Artist Name - Song Title
Another Artist - Another Song
A Title With No Artist
```

Numbering and bullet prefixes are stripped. Exact duplicates are
dropped. Order is kept. The first part of a line is taken as the
artist, matching how Spotify and Apple Music copy lists.

## Matching

Each song carries one of three states:

| State | Meaning |
| --- | --- |
| `pending` | Not matched yet. |
| `matched` | A public YouTube listing was found. The matched title and channel are kept so a wrong recording can be spotted. |
| `not_found` | No public listing was found. The song stays in the playlist, marked, and is skipped during playback. It is never faked. |

Matching runs in batches (6 at a time by default) and reports progress
after each batch: total, done, matched, not found, remaining. One call
finishes the whole playlist. Already matched songs are left alone.
Songs marked `not_found` can be retried later on request, for example
after a listing appears. A search failure on one song marks that song
`not_found` and the run still completes.

The search itself is supplied by the host application. This module
holds no network code and no credentials.

## Playback

* Embed URL: `https://www.youtube-nocookie.com/embed/<video id>`, with
  related videos off and modest branding. Autoplay and start time are
  optional parameters.
* Watch URL: the plain YouTube watch page, always available as the
  fallback when a video owner blocks embedding.
* Search URL: a public search for the song, for manual checking of a
  match.

Nothing is downloaded, copied, or rehosted. Streams come from YouTube,
under YouTube's terms, through YouTube's own player.

## Honest limits

* Private playlists cannot be read from a link. Paste the song list.
* A match can occasionally be the wrong recording: a live version, a
  cover, or a sped up edit. The matched title is shown for checking,
  and a song can be re-matched or removed.
* Some songs have no public YouTube listing. They stay `not_found`.
* Embed playback can be blocked by the video owner or by region. The
  watch URL is the fallback.
* Reading a public playlist page depends on that page staying public
  and readable. If a service changes its public pages, link import for
  that service can break until the reader is updated. Pasted lists keep
  working regardless.

## Code

`src/playlist_import.py`, standard library only:

* `parse_playlist_link(url)` detects the service and extracts the id.
* `parse_song_list(text)` parses pasted lines into tracks.
* `auto_match(matches, search, batch_size, on_progress)` matches to
  completion with progress callbacks.
* `embed_url`, `watch_url`, `search_url` build playback and fallback
  links.
* `playable_queue(matches)` returns only the songs that can stream,
  in playlist order.
