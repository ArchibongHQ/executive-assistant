import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from news import (TickerSettings, parse_feed, apply_filters, rank,
                  ticker_payload, Headline, SPEED_PRESETS)

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Demo</title>
<item><title>Breaking: Lagos bridge reopens</title><link>https://example.com/1</link>
<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><description>Traffic &lt;b&gt;eases&lt;/b&gt;</description></item>
<item><title>Naira strengthens against dollar</title><link>https://example.com/2</link>
<pubDate>Mon, 14 Dec 2026 09:00:00 GMT</pubDate><description>Markets</description></item>
<item><title>Celebrity gossip roundup</title><link>https://example.com/3</link>
<pubDate>Mon, 14 Dec 2026 11:00:00 GMT</pubDate><description>Showbiz</description></item>
</channel></rss>"""

ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Global summit opens</title><link href="https://example.com/4"/>
<updated>2026-12-14T08:00:00Z</updated><summary>World</summary></entry></feed>"""

def demo():
    return parse_feed(RSS, "Demo NG", "nigeria", "general") + \
           parse_feed(ATOM, "Demo World", "global", "world")

def test_parse_rss_and_atom():
    hs = demo()
    assert len(hs) == 4
    assert hs[0].breaking and hs[0].published.startswith("2026-12-14T10:00")
    assert "<b>" not in hs[0].summary
    assert hs[3].link == "https://example.com/4"

def test_bad_xml_is_empty_not_crash():
    assert parse_feed("<not xml", "X", "global", "general") == []

def test_settings_validation():
    assert TickerSettings().validate() == []
    bad = TickerSettings(locations=["moon"], news_types=["astrology"],
                         speed="warp", max_headlines=0, refresh_minutes=0,
                         direction="up", language="english!")
    assert len(bad.validate()) >= 7

def test_speed_presets_and_override():
    assert TickerSettings(speed="slow").px_per_sec == SPEED_PRESETS["slow"]
    assert TickerSettings(speed="fast").px_per_sec > TickerSettings(speed="slow").px_per_sec
    assert TickerSettings(speed_px_per_sec=45).px_per_sec == 45

def test_feeds_resolve_and_dedupe():
    s = TickerSettings(locations=["nigeria", "global"], news_types=["general", "world"])
    urls = [f["url"] for f in s.feeds()]
    assert len(urls) == len(set(urls)) and len(urls) >= 6
    assert any(f["verified"] for f in s.feeds())          # BBC/Al Jazeera marked verified
    assert any(not f["verified"] for f in s.feeds())      # Nigerian feeds honest unverified

def test_filters_keywords_sources_breaking():
    hs = demo()
    s = TickerSettings(exclude_keywords=["gossip"])
    assert all("gossip" not in h.title.lower() for h in apply_filters(hs, s))
    s = TickerSettings(include_keywords=["naira"])
    assert [h.title for h in apply_filters(hs, s)] == ["Naira strengthens against dollar"]
    s = TickerSettings(sources_block=["demo world"])
    assert all(h.source != "Demo World" for h in apply_filters(hs, s))
    s = TickerSettings(sources_allow=["Demo NG"])
    assert all(h.source == "Demo NG" for h in apply_filters(hs, s))
    s = TickerSettings(breaking_only=True)
    assert [h.title for h in apply_filters(hs, s)] == ["Breaking: Lagos bridge reopens"]

def test_dedupe_same_story():
    hs = demo() + parse_feed(RSS, "Other", "lagos", "general")
    titles = [h.title for h in apply_filters(hs, TickerSettings())]
    assert len(titles) == len(set(titles)) == 4

def test_rank_breaking_first_then_newest_and_cap():
    hs = demo()
    ranked = rank(hs, TickerSettings(max_headlines=2))
    assert len(ranked) == 2
    assert ranked[0].title.startswith("Breaking")

def test_payload_shape_and_empty_state():
    p = ticker_payload(demo(), TickerSettings())
    assert p["count"] == 4 and not p["empty"]
    assert p["settings"]["px_per_sec"] == 60
    assert p["headlines"][0]["breaking"] is True
    empty = ticker_payload(demo(), TickerSettings(include_keywords=["zzz-none"]))
    assert empty["empty"] and "No headlines" in empty["empty_message"]
