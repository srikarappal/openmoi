import json
from datetime import UTC, datetime

import feedparser
import httpx
import pytest
from fake_services import CHANNEL_ID

from moi_brain.feeds import FeedError, FeedFetcher, channel_page_videos, entry_image, entry_record, published_from_age, read_takeout, strip_html


@pytest.fixture
def fetcher(tmp_path, services):
    with httpx.Client(timeout=5) as http:
        yield FeedFetcher(http, tmp_path / "channels.json", services.base_url)


def test_fetch_rss_reads_entries(fetcher, services):
    records = fetcher.fetch_rss(f"{services.base_url}/rss/tech.xml")
    assert len(records) == 5
    first = records[0]
    assert first["native_id"] == "tech1"
    assert first["title"] == "New laptop chip doubles battery life"
    assert first["url"].startswith(f"{services.base_url}/articles/tech1")
    assert first["kind"] == "article"
    assert first["published_at"].endswith("+00:00")


def test_an_unchanged_feed_answers_304_and_still_lists_its_entries(fetcher, services):
    url = f"{services.base_url}/rss/etag.xml"
    first = fetcher.fetch_rss(url)
    assert len(first) == 1
    assert fetcher.fetch_rss(url) == first
    etag_requests = [request for request in services.requests if request["path"] == "/rss/etag.xml"]
    assert etag_requests[-1]["headers"]["if-none-match"] == '"v1"'
    assert etag_requests[0]["headers"]["user-agent"].startswith("openMoi")


def test_broken_and_missing_feeds_raise(fetcher, services):
    with pytest.raises(FeedError, match="not a readable feed"):
        fetcher.fetch_rss(f"{services.base_url}/rss/broken.xml")
    with pytest.raises(FeedError, match="404"):
        fetcher.fetch_rss(f"{services.base_url}/rss/missing.xml")


def test_unreachable_host_raises(tmp_path):
    with httpx.Client(timeout=1) as http:
        with pytest.raises(FeedError):
            FeedFetcher(http, tmp_path / "c.json").fetch_rss("http://127.0.0.1:9/feed.xml")


def test_youtube_handle_resolves_once_and_marks_shorts(fetcher, services, tmp_path):
    records = fetcher.fetch_youtube("@veritasium")
    assert [record["media_kind"] for record in records] == ["long_video", "short_video", "long_video"]
    assert {record["author_handle"] for record in records} == {"veritasium"}
    assert records[0]["native_id"] == "VIDEO00001A"
    assert records[0]["image_url"] == "https://i.ytimg.com/vi/VIDEO00001A/hqdefault.jpg"
    assert (tmp_path / "channels.json").read_text().count(CHANNEL_ID) == 1
    fetcher.fetch_youtube("veritasium")
    assert len([request for request in services.requests if request["path"] == "/@veritasium"]) == 1


def test_youtube_channel_id_skips_resolution(fetcher, services):
    records = fetcher.fetch_youtube(CHANNEL_ID)
    assert len(records) == 3
    assert records[0]["author_handle"] is None
    assert not [request for request in services.requests if request["path"].startswith("/@")]


def test_unknown_youtube_handle_raises(fetcher):
    with pytest.raises(FeedError, match="could not be loaded"):
        fetcher.fetch_youtube("@nobody")


def test_channel_cache_is_reused_across_fetchers(tmp_path, services):
    (tmp_path / "channels.json").write_text(f'{{"veritasium": "{CHANNEL_ID}"}}')
    with httpx.Client(timeout=5) as http:
        FeedFetcher(http, tmp_path / "channels.json", services.base_url).fetch_youtube("@veritasium")
    assert not [request for request in services.requests if request["path"] == "/@veritasium"]


def test_youtube_falls_back_to_the_channel_page_when_the_feed_server_is_down(fetcher, services):
    services.youtube_feed_down = True
    records = fetcher.fetch_youtube("@veritasium")
    assert [record["native_id"] for record in records] == ["VIDEO00001A", "VIDEO00002C", "VIDEO00003D"]
    first = records[0]
    assert first["url"] == "https://www.youtube.com/watch?v=VIDEO00001A"
    assert (first["title"], first["author_name"], first["author_handle"]) == ("Why the sky is blue, really", "Veritasium", "veritasium")
    assert (first["kind"], first["media_kind"], first["image_url"]) == ("video", "long_video", "https://i.ytimg.com/vi/VIDEO00001A/hq720.jpg")
    assert records[0]["published_at"] > records[1]["published_at"] > records[2]["published_at"]
    page_request = next(request for request in services.requests if request["path"] == f"/channel/{CHANNEL_ID}/videos")
    assert page_request["headers"]["accept-language"] == "en"


def test_feed_and_page_ids_match_so_videos_do_not_repeat(fetcher, services):
    from_feed = {record["native_id"] for record in fetcher.fetch_youtube(CHANNEL_ID)}
    services.youtube_feed_down = True
    from_page = {record["native_id"] for record in fetcher.fetch_youtube(CHANNEL_ID)}
    assert {"VIDEO00001A", "VIDEO00002C"} <= from_feed & from_page


def test_youtube_fails_only_when_the_page_fails_too(tmp_path, services):
    services.youtube_feed_down = True
    (tmp_path / "channels.json").write_text('{"ghost": "UCghostchannel0000000001"}')
    with httpx.Client(timeout=5) as http:
        with pytest.raises(FeedError, match="returned 404; the channel page failed too"):
            FeedFetcher(http, tmp_path / "channels.json", services.base_url).fetch_youtube("@ghost")


@pytest.mark.parametrize(
    "page",
    [
        "<html>no data</html>",
        "<script>var ytInitialData = {broken;</script>",
        "<script>var ytInitialData = {not: json};</script>",
        '<script>var ytInitialData = {"a": 1};</script>',
    ],
)
def test_channel_pages_without_videos_give_nothing(page):
    assert channel_page_videos(page, datetime.now(UTC)) == []


@pytest.mark.parametrize(
    ("label", "hours"),
    [("4 hours ago", 4), ("Streamed 1 day ago", 24), ("2 weeks ago", 336), ("10 million views 3 months ago", 2160)],
)
def test_published_from_age(label, hours):
    now = datetime(2026, 11, 7, tzinfo=UTC)
    assert (now - datetime.fromisoformat(published_from_age(label, now))).total_seconds() == hours * 3600
    assert published_from_age("10 million views", now) is None


def test_read_takeout(tmp_path):
    path = tmp_path / "subscriptions.csv"
    assert read_takeout(path) == []
    path.write_text("Channel Id,Channel Url,Channel Title\nUCaaaaaaaaaaaaaaaaaaaaaa,u,A\n,u,blank\n")
    assert read_takeout(path) == ["UCaaaaaaaaaaaaaaaaaaaaaa"]


def test_entry_image_sources():
    media_content = feedparser.parse(
        '<rss xmlns:media="http://search.yahoo.com/mrss/" version="2.0"><channel><item><title>a</title>'
        '<media:content url="https://i/a.jpg" medium="image"/></item></channel></rss>'
    ).entries[0]
    assert entry_image(media_content, "") == "https://i/a.jpg"
    enclosure = feedparser.parse(
        '<rss version="2.0"><channel><item><title>b</title><enclosure url="https://i/b.png" type="image/png" length="1"/></item></channel></rss>'
    ).entries[0]
    assert entry_image(enclosure, "") == "https://i/b.png"
    assert entry_image({}, '<p>x</p><img alt="" src="https://i/c.gif">') == "https://i/c.gif"
    assert entry_image({}, "<p>no image</p>") is None
    in_full_text = {"content": [{"value": '<figure><img alt="" src="https://i/v.jpg?quality=90&#038;strip=all" /></figure><p>story</p>'}]}
    assert entry_image(in_full_text, "A summary without a picture") == "https://i/v.jpg?quality=90&strip=all"


def test_entry_titles_are_unescaped_even_when_double_escaped():
    parsed = feedparser.parse(
        '<rss version="2.0"><channel><item><title>AMD&amp;#8217;s &amp;amp; Intel&amp;#8216;s week</title><link>https://a.com/1</link></item></channel></rss>'
    ).entries[0]
    assert entry_record(parsed, "article")["title"] == "AMD\u2019s & Intel\u2018s week"


def test_entry_record_without_dates_or_links():
    record = entry_record({"title": "T", "summary": "<b>bold</b> &amp; plain"}, "article")
    assert record["text"] == "bold  & plain"
    assert record["published_at"] is None
    assert record["url"] == ""


def test_strip_html():
    assert strip_html("<p>a</p><br>b &lt;c&gt;") == "a  b <c>"
    assert strip_html(None) == ""


def test_entry_image_skips_candidates_without_an_address():
    entry = {
        "media_thumbnail": [{"width": "120"}],
        "media_content": [{"medium": "image"}, {"url": "https://i/clip.mp4", "type": "video/mp4"}],
        "links": [{"rel": "enclosure", "type": "image/jpeg", "href": "https://i/e.jpg"}],
    }
    assert entry_image(entry, "") == "https://i/e.jpg"


def youtube_down(request: httpx.Request) -> httpx.Response:
    """YouTube with the feed server down; the channel page has no uploads and the handle page no channel id."""
    if request.url.path == "/feeds/videos.xml":
        return httpx.Response(404, text="not found")
    if request.url.path.endswith("/videos"):
        return httpx.Response(200, text="<html><script>var ytInitialData = {\"contents\": {}};</script></html>")
    return httpx.Response(200, text="<html>a channel page without ids</html>")


@pytest.fixture
def offline_fetcher(tmp_path):
    with httpx.Client(transport=httpx.MockTransport(youtube_down)) as http:
        yield FeedFetcher(http, tmp_path / "channels.json", "https://yt.example")


def test_a_channel_page_without_uploads_is_an_error(offline_fetcher):
    with pytest.raises(FeedError, match="returned 404; the channel page listed no videos"):
        offline_fetcher.fetch_youtube(CHANNEL_ID)


def test_a_handle_page_without_a_channel_id_is_an_error(offline_fetcher):
    with pytest.raises(FeedError, match="@ghost has no channel id on its page"):
        offline_fetcher.fetch_youtube("@ghost")


def test_page_entries_without_ids_are_skipped():
    data = {
        "contents": [
            {"lockupViewModel": {"contentType": "LOCKUP_CONTENT_TYPE_VIDEO"}},
            {"videoRenderer": {"title": {"runs": [{"text": "no id"}]}}},
            {"videoRenderer": {"videoId": "VIDEO00009Z", "title": {"runs": [{"text": "Bare "}, {"text": "video"}]}}},
        ]
    }
    page = f"<script>var ytInitialData = {json.dumps(data)};</script>"
    [video] = channel_page_videos(page, datetime.now(UTC))
    assert (video["native_id"], video["title"], video["image_url"], video["published_at"], video["author_name"]) == ("VIDEO00009Z", "Bare video", None, None, None)


def moved_site(request: httpx.Request) -> httpx.Response:
    """A feed address that now serves the site's HTML, with an ETag and an empty but valid feed next to it."""
    if request.url.path == "/empty.xml":
        return httpx.Response(200, text='<?xml version="1.0"?><rss version="2.0"><channel><title>quiet</title></channel></rss>')
    if request.headers.get("if-none-match") == '"html1"':
        return httpx.Response(304)
    return httpx.Response(200, text="<html><head><title>We moved</title></head><body><p>Hello</p></body></html>", headers={"etag": '"html1"'})


def test_a_page_that_is_not_a_feed_stays_an_error_and_an_empty_feed_is_fine(tmp_path):
    with httpx.Client(transport=httpx.MockTransport(moved_site)) as http:
        fetcher = FeedFetcher(http, tmp_path / "channels.json")
        for attempt in range(2):
            with pytest.raises(FeedError, match="is not a readable feed"):
                fetcher.fetch_rss("https://moved.example/feed.xml")
        assert fetcher.fetch_rss("https://moved.example/empty.xml") == []


def test_a_lockup_with_parts_of_another_shape_is_skipped():
    data = {"contents": [{"lockupViewModel": {"contentType": "LOCKUP_CONTENT_TYPE_VIDEO", "contentId": "VIDEO00007G", "metadata": ["not", "a", "dict"]}}]}
    assert channel_page_videos(f"<script>var ytInitialData = {json.dumps(data)};</script>", datetime.now(UTC)) == []

