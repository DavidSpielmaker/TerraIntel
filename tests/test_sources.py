"""Fetching: feeds, news APIs, page text, and removing duplicates."""

import io
from datetime import timedelta
from email.utils import format_datetime
from types import SimpleNamespace

import pytest
import requests

from terraintel import extract
from terraintel.analyze import analyze_basic
from terraintel.database import Article
from terraintel.ingest import only_new, store
from terraintel.settings import save_api_key
from terraintel.sources import SOURCES, Http, RawArticle, base, rss
from terraintel.sources.base import SourceError, usable
from terraintel.textutil import utcnow

FEED = {"name": "Test Times", "url": "https://t.com/rss", "country": "gb", "group": "world"}


class FakeHttp:
    """Answers from a dict of url prefix to bytes, dict, or exception."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def _find(self, url, params):
        self.calls.append((url, params))
        for prefix, answer in self.answers.items():
            if url.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise SourceError("not found (404)", 404)

    def get(self, url, params=None, headers=None):
        return SimpleNamespace(content=self._find(url, params), headers={"Content-Type": "text/html"})

    def get_json(self, url, params=None, headers=None):
        return self._find(url, params)


def feed_xml(*items):
    body = "".join(f"<item><title>{t}</title><link>{link}</link><description>{d}</description><pubDate>{p}</pubDate></item>"
                   for t, link, d, p in items)
    return f"<rss version='2.0'><channel><title>x</title>{body}</channel></rss>".encode()


def stamp(hours):
    return format_datetime(utcnow() - timedelta(hours=hours)) + " +0000" if hours is not None else ""


def test_a_dropped_connection_gets_a_second_try(monkeypatch):
    waits, calls = [], []

    def answer(url, **_options):
        calls.append(url)
        if len(calls) == 1:
            raise requests.exceptions.ConnectionError("reset by peer")
        response = requests.Response()
        response.status_code, response.raw = 200, io.BytesIO(b"hello")
        return response

    monkeypatch.setattr(requests.Session, "get", lambda self, url, **options: answer(url, **options))
    monkeypatch.setattr(base.time, "sleep", waits.append)
    assert Http(second_try=15).get("https://t.com").content == b"hello" and waits == [15]

    calls.clear()
    with pytest.raises(SourceError, match="could not connect"):
        Http().get("https://t.com")
    assert len(calls) == 1 and waits == [15]


def test_excluded_outlets_lose_their_feed():
    names = {f["name"] for f in rss.selected_feeds(["us"], [])}
    without = {f["name"] for f in rss.selected_feeds(["us"], [], ["pbs.org", "npr.org"])}
    assert names - without == {"PBS NewsHour", "NPR"} and "Fox News" not in names


def test_feed_entries_are_cleaned_and_filtered():
    xml = feed_xml(("Fire &amp;amp; rescue", "https://t.com/a?utm_source=rss", "&lt;p&gt;Two &lt;b&gt;hurt&lt;/b&gt;&lt;/p&gt;", stamp(2)),
                   ("Too old", "https://t.com/b", "", stamp(100)), ("Watch: a clip", "https://t.com/c", "", stamp(1)),
                   ("Bad link", "javascript:alert(1)", "", stamp(1)))
    articles, health = rss.read_feed(FEED, FakeHttp({"https://t.com": xml}), 25, 48)
    assert [(a.title, a.url, a.description, a.country) for a in articles] == [
        ("Fire & rescue", "https://t.com/a", "Two hurt", "gb")]
    assert health["status"] == "ok" and health["items"] == 1


def test_broken_and_abandoned_feeds_are_reported():
    _, dead = rss.read_feed(FEED, FakeHttp({"https://t.com": SourceError("not found (404)", 404)}), 25, 48)
    _, empty = rss.read_feed(FEED, FakeHttp({"https://t.com": b"<html>moved</html>"}), 25, 48)
    _, stale = rss.read_feed(FEED, FakeHttp({"https://t.com": feed_xml(("Old", "https://t.com/a", "", stamp(24 * 30)))}), 25, 48)
    assert (dead["status"], empty["status"], stale["status"]) == ("failed", "failed", "stale")


def test_one_bad_feed_makes_the_source_partial(settings, monkeypatch):
    monkeypatch.setattr(rss, "catalogue", lambda: [FEED, FEED | {"name": "Gone", "url": "https://gone.com/rss"}])
    result = rss.fetch(settings, FakeHttp({"https://t.com": feed_xml(("News item", "https://t.com/a", "", stamp(1)))}))
    assert result.status == "partial" and "Gone" in result.note and len(result.articles) == 1


def test_feed_choice_follows_countries_and_topics():
    names = {f["name"] for f in rss.selected_feeds(["jp"], ["energy"])}
    assert {"Al Jazeera", "Japan Times", "OilPrice.com"} <= names
    assert not {"Folha de S.Paulo", "TechCrunch"} & names


def test_catalogue_is_well_formed():
    feeds = rss.catalogue()
    assert len({f["url"] for f in feeds}) == len(feeds)
    assert all(f["group"] in ("world", "country", "topic") and len(f["country"]) == 2 for f in feeds)


@pytest.mark.parametrize("name", ["guardian", "newsapi", "newsdata", "mediastack"])
def test_api_without_key_is_skipped_and_with_bad_key_fails(name, settings):
    assert SOURCES[name](settings, FakeHttp({})).status == "skipped"
    save_api_key(name, "secret-key-123")
    result = SOURCES[name](settings, FakeHttp({"https://": SourceError("the key or login was rejected (401)", 401)}))
    assert result.status == "failed" and "rejected" in result.note and "secret" not in result.note


def test_guardian_and_newsapi_answers_are_understood(settings):
    save_api_key("guardian", "secret-key-123")
    save_api_key("newsapi", "secret-key-123")
    now = utcnow().isoformat() + "Z"
    guardian = SOURCES["guardian"](settings, FakeHttp({"https://content.guardianapis.com": {"response": {"results": [
        {"webTitle": "A", "webUrl": "https://www.theguardian.com/a", "webPublicationDate": now,
         "fields": {"bodyText": "Body", "trailText": "<b>Trail</b>", "byline": "Jo"}}]}}}))
    assert (guardian.articles[0].content, guardian.articles[0].description, guardian.articles[0].author) == ("Body", "Trail", "Jo")
    newsapi = SOURCES["newsapi"](settings, FakeHttp({"https://newsapi.org": {"articles": [
        {"title": "Storm batters the coast again - ESPN", "url": "https://www.espn.com/a", "publishedAt": now, "source": {"name": "ESPN"}},
        {"title": "Redirect only", "url": "https://news.google.com/rss/articles/x", "publishedAt": now, "source": {"name": "Google News"}}]}}))
    assert [a.title for a in newsapi.articles] == ["Storm batters the coast again"]


def test_gdelt_dates_parse(settings):
    settings.topics = ["energy"]
    seen = utcnow().strftime("%Y%m%dT%H%M%SZ")
    result = SOURCES["gdelt"](settings, FakeHttp({"https://api.gdeltproject.org": {"articles": [
        {"title": "Oil up", "url": "https://x.com/1", "seendate": seen, "domain": "x.com", "sourcecountry": "Germany"}]}}))
    assert result.articles[0].country == "de" and result.articles[0].published_at.strftime("%Y%m%dT%H%M%SZ") == seen


def test_future_dates_are_pulled_back_to_now():
    article = RawArticle("https://a.com/1", "Title", "A", "rss", published_at=utcnow() + timedelta(days=30))
    assert usable(article, 48) and article.published_at <= utcnow()


def page(text):
    return f"<html><body><article><p>{text}</p></article></body></html>".encode()


def test_page_text_fills_teasers_and_ignores_boilerplate():
    body = "Flood waters rose across Jakarta on Monday as officials opened emergency shelters. " * 8
    good = RawArticle("https://a.com/1", "Flood waters rise across Jakarta", "A", "rss", description="Teaser")
    junk = RawArticle("https://b.com/1", "Senate passes budget resolution", "B", "rss")
    full = RawArticle("https://c.com/1", "Full", "C", "rss", content="x" * 5000)
    http = FakeHttp({"https://a.com": page(body), "https://b.com": page("Sign up for our newsletter and never miss a thing today. " * 10)})
    counts = extract.fill_content([good, junk, full], http)
    assert good.content.startswith("Flood waters rose") and junk.content == ""
    assert (counts["already_full"], counts["extracted"], counts["teaser_only"]) == (1, 1, 1)


def test_an_outlet_that_refuses_is_left_alone():
    articles = [RawArticle(f"https://no.com/{i}", f"Title {i}", "No", "rss") for i in range(30)]
    http = FakeHttp({"https://no.com": SourceError("access refused (403)", 403)})
    counts = extract.fill_content(articles, http)
    assert counts["refused_by"] == ["no.com"]
    assert len(http.calls) <= extract.STRIKES + extract.PER_SITE


def test_duplicates_are_dropped_within_a_batch_and_against_the_database(session):
    def raw(url, title, source="A", content=""):
        return RawArticle(url, title, source, "rss", published_at=utcnow(), content=content)

    first = only_new(session, [raw("https://a.com/1", "Same", content="long text"), raw("https://a.com/1", "Same"),
                               raw("https://a.com/2", "same"), raw("https://b.com/1", "Same", "B")])
    assert sorted(a.url for a in first) == ["https://a.com/1", "https://b.com/1"]
    assert next(a for a in first if a.source_name == "A").content == "long text"
    store(session, first, analyze_basic)
    again = only_new(session, [raw("https://a.com/1", "Retitled"), raw("https://a.com/9", "Same"), raw("https://a.com/3", "New")])
    assert [a.url for a in again] == ["https://a.com/3"]
    assert session.query(Article).count() == 2


def test_republished_headline_is_dropped_but_a_daily_column_is_not(session):
    def raw(url, hours):
        return RawArticle(url, "Morning briefing", "A", "rss", published_at=utcnow() - timedelta(hours=hours))

    store(session, [raw("https://a.com/1", 26)], analyze_basic)
    assert only_new(session, [raw("https://a.com/2", 20)]) == []
    assert len(only_new(session, [raw("https://a.com/3", 1)])) == 1
