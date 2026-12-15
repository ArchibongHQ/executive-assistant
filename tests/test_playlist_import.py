"""Fixture tests for playlist_import. No network, no real accounts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from playlist_import import (  # noqa: E402
    LIMITS,
    MatchStatus,
    Service,
    Track,
    YouTubeMatch,
    auto_match,
    embed_url,
    parse_playlist_link,
    parse_song_list,
    playable_queue,
    search_url,
    watch_url,
)


# Link parsing: Spotify

def test_spotify_playlist_link_with_share_params():
    link = parse_playlist_link(
        "https://open.spotify.com/playlist/37i9dQZF1DX6Axm04pkvqs?si=abc123"
    )
    assert link is not None
    assert link.service is Service.SPOTIFY
    assert link.playlist_id == "37i9dQZF1DX6Axm04pkvqs"
    assert link.kind == "playlist"
    assert link.public_page_url == (
        "https://open.spotify.com/playlist/37i9dQZF1DX6Axm04pkvqs"
    )


def test_spotify_album_locale_and_uri_forms():
    album = parse_playlist_link(
        "https://open.spotify.com/intl-en/album/4aawyAB9vmqN3uQ7FjRGTy"
    )
    assert album is not None and album.kind == "album"
    uri = parse_playlist_link("spotify:playlist:37i9dQZF1DX6Axm04pkvqs")
    assert uri is not None and uri.service is Service.SPOTIFY
    bare = parse_playlist_link("open.spotify.com/playlist/37i9dQZF1DX6Axm04pkvqs")
    assert bare is not None


def test_spotify_track_link_is_not_a_playlist():
    assert parse_playlist_link(
        "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"
    ) is None


# Link parsing: Apple Music

def test_apple_music_playlist_link():
    link = parse_playlist_link(
        "https://music.apple.com/ng/playlist/worship/pl.u-abc123XYZ"
    )
    assert link is not None
    assert link.service is Service.APPLE_MUSIC
    assert link.playlist_id == "pl.u-abc123XYZ"
    assert link.storefront == "ng"
    assert link.public_page_url.startswith("https://music.apple.com/ng/playlist/")


def test_apple_music_album_link():
    link = parse_playlist_link(
        "https://music.apple.com/us/album/example/1234567890"
    )
    assert link is not None and link.kind == "album"
    assert link.playlist_id == "1234567890"


# Link parsing: YouTube

def test_youtube_playlist_link():
    link = parse_playlist_link(
        "https://www.youtube.com/playlist?list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"
    )
    assert link is not None
    assert link.service is Service.YOUTUBE
    assert link.playlist_id == "PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"


def test_youtube_watch_link_with_list_and_music_host():
    watch = parse_playlist_link(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"
    )
    assert watch is not None and watch.service is Service.YOUTUBE
    music = parse_playlist_link(
        "https://music.youtube.com/playlist?list=OLAK5uy_example123456"
    )
    assert music is not None and music.service is Service.YOUTUBE_MUSIC


def test_unknown_and_empty_links_return_none():
    assert parse_playlist_link("") is None
    assert parse_playlist_link("not a link") is None
    assert parse_playlist_link("https://example.com/playlist/abc") is None
    assert parse_playlist_link("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is None


# Pasted song list

def test_parse_song_list_artist_title_and_title_only():
    tracks = parse_song_list(
        "Adaeze Example - Morning Song\n"
        "Just A Title\n"
        "\n"
        "2. Second Artist - Second Song\n"
        "- Bullet Artist - Bullet Song\n"
    )
    assert [(t.artist, t.title) for t in tracks] == [
        ("Adaeze Example", "Morning Song"),
        ("", "Just A Title"),
        ("Second Artist", "Second Song"),
        ("Bullet Artist", "Bullet Song"),
    ]
    assert tracks[0].label == "Adaeze Example - Morning Song"
    assert tracks[0].search_query == "Adaeze Example Morning Song"


def test_parse_song_list_dedupes_and_keeps_order():
    tracks = parse_song_list("A - One\nB - Two\na - one\n")
    assert [t.title for t in tracks] == ["One", "Two"]
    assert parse_song_list("") == []


# Auto match to completion

def _matches(n):
    return [
        YouTubeMatch(Track(title=f"Song {i}", artist="Artist"))
        for i in range(n)
    ]


def test_auto_match_runs_to_completion_in_batches():
    matches = _matches(13)
    seen = []

    def search(query):
        return ("vid12345678", query + " (Official)", "Some Channel")

    final = auto_match(matches, search, batch_size=6, on_progress=seen.append)
    assert final.total == 13
    assert final.matched == 13
    assert final.not_found == 0
    assert final.remaining == 0
    assert final.fraction == 1.0
    # Progress after each batch: 6, 12, 13 done. No button pressed again.
    assert [p.done for p in seen] == [6, 12, 13]
    assert all(m.status is MatchStatus.MATCHED for m in matches)
    assert len(playable_queue(matches)) == 13


def test_auto_match_marks_missing_and_survives_search_errors():
    matches = _matches(4)

    def search(query):
        if "Song 1" in query:
            return None
        if "Song 2" in query:
            raise RuntimeError("search backend down")
        return ("vid12345678", "Title", "Channel")

    final = auto_match(matches, search, batch_size=2)
    assert final.matched == 2
    assert final.not_found == 2
    assert final.remaining == 0
    assert matches[1].status is MatchStatus.NOT_FOUND
    assert matches[1].video_id is None
    assert not matches[1].playable


def test_auto_match_skips_done_and_can_retry_not_found():
    matches = _matches(3)
    matches[0].status = MatchStatus.MATCHED
    matches[0].video_id = "vid12345678"
    matches[1].status = MatchStatus.NOT_FOUND
    calls = []

    def search(query):
        calls.append(query)
        return ("vid87654321", "Title", "Channel")

    auto_match(matches, search)
    assert len(calls) == 1  # only the pending song
    assert matches[1].status is MatchStatus.NOT_FOUND

    auto_match(matches, search, retry_not_found=True)
    assert matches[1].status is MatchStatus.MATCHED


def test_auto_match_empty_and_bad_batch_size():
    progress = []
    final = auto_match([], lambda q: None, on_progress=progress.append)
    assert final.total == 0 and final.fraction == 1.0
    assert len(progress) == 1
    try:
        auto_match(_matches(1), lambda q: None, batch_size=0)
    except ValueError:
        pass
    else:
        raise AssertionError("batch_size 0 must raise")


# Embed and fallback URLs

def test_embed_url_uses_nocookie_host():
    url = embed_url("dQw4w9WgXcQ", autoplay=True, start_seconds=30)
    assert url.startswith("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?")
    assert "autoplay=1" in url
    assert "start=30" in url
    assert "rel=0" in url


def test_watch_and_search_urls():
    assert watch_url("dQw4w9WgXcQ") == (
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    )
    url = search_url(Track(title="Morning Song", artist="Adaeze Example"))
    assert url.startswith("https://www.youtube.com/results?search_query=")
    assert "Adaeze" in url


def test_bad_video_id_rejected():
    for bad in ("", "has space", "a/b", "../etc"):
        try:
            embed_url(bad)
        except ValueError:
            continue
        raise AssertionError(f"bad id accepted: {bad!r}")


def test_limits_are_stated():
    text = " ".join(LIMITS).lower()
    assert "private" in text
    assert "not_found" in text
    assert "premium" in text
