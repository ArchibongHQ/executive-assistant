"""Playlist import and YouTube matching for Executive Assistant.

Import a playlist without any paid account, developer account, sign in,
or API key:

* Paste a public Spotify, Apple Music, or YouTube playlist link.
  This module detects the service and extracts the playlist id.
  Fetching the public page and reading its track list is the host
  application's job; this module only parses links and lists.
* Or paste a song list, one song per line, for private playlists
  from any service. Lines read as "Artist - Title" or just "Title".

Each song then matches to a public YouTube listing. Matching runs to
completion by itself in batches, with a progress callback, so nobody
has to press a button again and again. The actual YouTube search is
injected by the host as a callable; this module never touches the
network and never invents a match. A song with no public listing is
marked not_found, honestly.

Playback uses YouTube's official embed player on the privacy enhanced
youtube-nocookie host. No stream is downloaded, copied, or rehosted.

Honest limits:
* Private playlists cannot be read from a link. Paste the song list.
* A match can occasionally be the wrong recording (live version, cover,
  sped up edit). The matched title is kept so a person can check it.
* Some songs have no public YouTube listing. They stay not_found.
* Embed playback can be blocked by the video owner or by region.
  The watch URL is always available as the fallback.
* Nothing here needs Spotify Premium or an Apple developer account,
  and nothing here bypasses either service's access rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Iterable, Optional
from urllib.parse import parse_qs, quote, urlparse

__all__ = [
    "Service",
    "PlaylistLink",
    "parse_playlist_link",
    "Track",
    "parse_song_list",
    "MatchStatus",
    "YouTubeMatch",
    "MatchProgress",
    "auto_match",
    "embed_url",
    "watch_url",
    "search_url",
    "LIMITS",
]

LIMITS = (
    "Private playlists cannot be read from a link; paste the song list.",
    "A YouTube match can occasionally be the wrong recording; "
    "the matched title is kept for checking.",
    "Some songs have no public YouTube listing and stay not_found.",
    "Embed playback can be blocked by the video owner or by region; "
    "the watch URL is the fallback.",
    "No Premium account, developer account, sign in, or API key is used.",
)


class Service(str, Enum):
    SPOTIFY = "spotify"
    APPLE_MUSIC = "apple_music"
    YOUTUBE = "youtube"
    YOUTUBE_MUSIC = "youtube_music"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PlaylistLink:
    """A parsed public playlist link."""

    service: Service
    playlist_id: str
    kind: str = "playlist"  # playlist, album, or track list context
    storefront: Optional[str] = None  # Apple Music country code, if present
    original_url: str = ""

    @property
    def public_page_url(self) -> str:
        """The public page the host reads to get the track list."""
        if self.service is Service.SPOTIFY:
            return f"https://open.spotify.com/{self.kind}/{self.playlist_id}"
        if self.service is Service.APPLE_MUSIC:
            store = self.storefront or "us"
            return (
                f"https://music.apple.com/{store}/{self.kind}/"
                f"{self.playlist_id}"
            )
        if self.service in (Service.YOUTUBE, Service.YOUTUBE_MUSIC):
            return f"https://www.youtube.com/playlist?list={self.playlist_id}"
        return self.original_url


_SPOTIFY_HOSTS = {"open.spotify.com", "play.spotify.com", "spotify.com"}
_APPLE_HOSTS = {"music.apple.com", "itunes.apple.com"}
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
_YOUTUBE_MUSIC_HOSTS = {"music.youtube.com"}

# Spotify ids are base62. Apple playlist ids look like pl.u-xxxx or
# pl.xxxx. YouTube list ids start with PL, UU, OL, RD, or similar.
_SPOTIFY_ID = re.compile(r"^[A-Za-z0-9]{10,40}$")
_APPLE_ID = re.compile(r"^(pl\.[\w-]+|\d{5,})$")
_YOUTUBE_LIST_ID = re.compile(r"^[A-Za-z0-9_-]{10,64}$")


def parse_playlist_link(url: str) -> Optional[PlaylistLink]:
    """Detect the service and extract the playlist id from a link.

    Returns None when the link is not a recognised public playlist or
    album link. Accepts share links with tracking parameters, locale
    prefixes, and the spotify: URI form.
    """
    if not url or not isinstance(url, str):
        return None
    text = url.strip()

    # spotify:playlist:<id> and spotify:album:<id> URI form.
    uri = re.match(r"^spotify:(playlist|album):([A-Za-z0-9]+)$", text)
    if uri:
        kind, pid = uri.group(1), uri.group(2)
        if _SPOTIFY_ID.match(pid):
            return PlaylistLink(Service.SPOTIFY, pid, kind, None, text)
        return None

    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    query = parse_qs(parsed.query)

    if host in _SPOTIFY_HOSTS:
        # Paths: /playlist/<id>, /album/<id>, optionally /intl-xx/ first,
        # or /user/<name>/playlist/<id> in older links.
        for index, part in enumerate(parts):
            if part in ("playlist", "album") and index + 1 < len(parts):
                pid = parts[index + 1]
                if _SPOTIFY_ID.match(pid):
                    return PlaylistLink(
                        Service.SPOTIFY, pid, part, None, url.strip()
                    )
                return None
        return None

    if host in _APPLE_HOSTS:
        # Paths: /<storefront>/playlist/<slug>/<id> or /<storefront>/album/<slug>/<id>.
        # The id is the last segment; the slug before it is decorative.
        if len(parts) >= 3 and parts[1] in ("playlist", "album"):
            storefront = parts[0].lower() if len(parts[0]) == 2 else None
            pid = parts[-1]
            if _APPLE_ID.match(pid):
                return PlaylistLink(
                    Service.APPLE_MUSIC, pid, parts[1], storefront, url.strip()
                )
        return None

    if host in _YOUTUBE_HOSTS or host in _YOUTUBE_MUSIC_HOSTS:
        service = (
            Service.YOUTUBE_MUSIC
            if host in _YOUTUBE_MUSIC_HOSTS
            else Service.YOUTUBE
        )
        list_values = query.get("list") or []
        if list_values and _YOUTUBE_LIST_ID.match(list_values[0]):
            return PlaylistLink(
                service, list_values[0], "playlist", None, url.strip()
            )
        return None

    return None


@dataclass
class Track:
    """One song in an imported playlist."""

    title: str
    artist: str = ""
    source: str = "pasted"  # spotify, apple_music, youtube, pasted

    @property
    def label(self) -> str:
        return f"{self.artist} - {self.title}" if self.artist else self.title

    @property
    def search_query(self) -> str:
        """Plain query for finding this song on YouTube."""
        return f"{self.artist} {self.title}".strip()


# Separators people actually paste: hyphen, en dash, em dash, bullet,
# and "by". These are input data patterns, not prose punctuation.
_SEPARATORS = [" - ", " \u2013 ", " \u2014 ", " | ", " \u2022 "]
_NUMBERING = re.compile(r"^\s*(?:\d{1,3}[.)]\s*|[-*\u2022]\s*)")


def parse_song_list(text: str, source: str = "pasted") -> list[Track]:
    """Parse a pasted song list, one song per line.

    Accepts "Artist - Title", "Title - Artist" is NOT guessed at; the
    first part is taken as the artist, matching how Spotify and Apple
    Music copy lists. A line with no separator is a title on its own.
    Numbering and bullet prefixes are stripped. Blank lines and exact
    duplicates (same artist and title, case folded) are dropped, order
    is kept.
    """
    tracks: list[Track] = []
    seen: set[tuple[str, str]] = set()
    if not text:
        return tracks
    for raw_line in text.splitlines():
        line = _NUMBERING.sub("", raw_line).strip()
        if not line:
            continue
        artist, title = "", line
        for sep in _SEPARATORS:
            if sep in line:
                left, _, right = line.partition(sep)
                if left.strip() and right.strip():
                    artist, title = left.strip(), right.strip()
                break
        key = (artist.casefold(), title.casefold())
        if key in seen:
            continue
        seen.add(key)
        tracks.append(Track(title=title, artist=artist, source=source))
    return tracks


class MatchStatus(str, Enum):
    PENDING = "pending"
    MATCHED = "matched"
    NOT_FOUND = "not_found"


@dataclass
class YouTubeMatch:
    """Match state for one track."""

    track: Track
    status: MatchStatus = MatchStatus.PENDING
    video_id: Optional[str] = None
    matched_title: str = ""  # kept so a person can spot a wrong match
    channel: str = ""

    @property
    def playable(self) -> bool:
        return self.status is MatchStatus.MATCHED and bool(self.video_id)


@dataclass(frozen=True)
class MatchProgress:
    """Progress snapshot passed to the callback after each batch."""

    total: int
    done: int
    matched: int
    not_found: int
    remaining: int

    @property
    def fraction(self) -> float:
        return self.done / self.total if self.total else 1.0


# The host supplies search: given a query, return (video_id, title,
# channel) for the best public listing, or None when there is none.
SearchFn = Callable[[str], Optional[tuple[str, str, str]]]
ProgressFn = Callable[[MatchProgress], None]


def auto_match(
    matches: list[YouTubeMatch],
    search: SearchFn,
    batch_size: int = 6,
    on_progress: Optional[ProgressFn] = None,
    retry_not_found: bool = False,
) -> MatchProgress:
    """Match every pending song to YouTube, running to completion.

    Works in batches so progress can be shown while it runs. There is
    no button to press again: one call finishes the whole playlist.
    Already matched songs are left alone. Songs marked not_found are
    left alone unless retry_not_found is set. A search that raises is
    treated as no result for that song, never as a crash, and the run
    still completes. Returns the final progress snapshot.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    def snapshot() -> MatchProgress:
        matched = sum(1 for m in matches if m.status is MatchStatus.MATCHED)
        missing = sum(1 for m in matches if m.status is MatchStatus.NOT_FOUND)
        return MatchProgress(
            total=len(matches),
            done=matched + missing,
            matched=matched,
            not_found=missing,
            remaining=len(matches) - matched - missing,
        )

    todo = [
        m
        for m in matches
        if m.status is MatchStatus.PENDING
        or (retry_not_found and m.status is MatchStatus.NOT_FOUND)
    ]
    for start in range(0, len(todo), batch_size):
        for match in todo[start : start + batch_size]:
            try:
                result = search(match.track.search_query)
            except Exception:
                result = None
            if result and result[0]:
                match.status = MatchStatus.MATCHED
                match.video_id = result[0]
                match.matched_title = result[1] if len(result) > 1 else ""
                match.channel = result[2] if len(result) > 2 else ""
            else:
                match.status = MatchStatus.NOT_FOUND
                match.video_id = None
        if on_progress is not None:
            on_progress(snapshot())
    final = snapshot()
    if on_progress is not None and not todo:
        on_progress(final)
    return final


_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


def _check_video_id(video_id: str) -> str:
    if not video_id or not _VIDEO_ID.match(video_id):
        raise ValueError(f"not a valid YouTube video id: {video_id!r}")
    return video_id


def embed_url(
    video_id: str,
    autoplay: bool = False,
    start_seconds: int = 0,
    playlist_id: Optional[str] = None,
) -> str:
    """Official embed player URL on the youtube-nocookie host."""
    vid = _check_video_id(video_id)
    params = ["rel=0", "modestbranding=1"]
    if autoplay:
        params.append("autoplay=1")
    if start_seconds and start_seconds > 0:
        params.append(f"start={int(start_seconds)}")
    if playlist_id:
        if not _YOUTUBE_LIST_ID.match(playlist_id):
            raise ValueError(f"not a valid playlist id: {playlist_id!r}")
        params.append(f"list={playlist_id}")
    return f"https://www.youtube-nocookie.com/embed/{vid}?" + "&".join(params)


def watch_url(video_id: str) -> str:
    """Plain watch page URL, the fallback when embedding is blocked."""
    return f"https://www.youtube.com/watch?v={_check_video_id(video_id)}"


def search_url(track: Track) -> str:
    """Public search page for a song, for manual checking."""
    return (
        "https://www.youtube.com/results?search_query="
        + quote(track.search_query)
    )


def playable_queue(matches: Iterable[YouTubeMatch]) -> list[YouTubeMatch]:
    """Only the songs that can actually stream, in playlist order."""
    return [m for m in matches if m.playable]
