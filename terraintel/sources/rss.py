"""RSS and Atom feeds, listed in data/feeds.json."""

import calendar
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from importlib.resources import files
from typing import Dict, List

import feedparser

from ..textutil import iso_z, on_site, utcnow
from .base import Http, RawArticle, SourceError, SourceResult, usable

STALE_AFTER = timedelta(days=10)


def catalogue() -> List[Dict]:
    return json.loads(files("terraintel").joinpath("data/feeds.json").read_text("utf-8"))


def selected_feeds(countries: List[str], topics: List[str], excluded: List[str] = ()) -> List[Dict]:
    """International feeds, plus those matching the chosen countries and topics, without the excluded outlets."""
    return [
        feed for feed in catalogue()
        if (feed["group"] == "world"
            or (feed["group"] == "country" and feed["country"] in countries)
            or (feed["group"] == "topic" and feed["topic"] in topics))
        and not on_site(feed["url"], excluded)
    ]


def _published(entry) -> datetime | None:
    stamp = entry.get("published_parsed") or entry.get("updated_parsed")
    if not stamp:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc).replace(tzinfo=None)
    except (ValueError, OverflowError):
        return None


def read_feed(feed: Dict, http: Http, max_items: int, max_age_hours: int):
    """Fetch one feed. Returns (articles, health)."""
    health = {"name": feed["name"], "url": feed["url"], "status": "ok", "items": 0, "newest": None, "note": ""}
    try:
        entries = feedparser.parse(http.get(feed["url"]).content).entries
    except SourceError as error:
        health.update(status="failed", note=str(error))
        return [], health
    if not entries:
        health.update(status="failed", note="the feed is empty")
        return [], health

    articles, dates = [], []
    for entry in entries:
        published = _published(entry)
        if published:
            dates.append(published)
        content = entry.content[0].get("value", "") if entry.get("content") else ""
        article = RawArticle(
            url=entry.get("link") or "", title=entry.get("title") or "", source_name=feed["name"],
            source_type="rss", published_at=published, description=entry.get("summary") or "",
            content=content, author=(entry.get("author") or "")[:200] or None, country=feed["country"],
            topic=feed.get("topic"),
        )
        if usable(article, max_age_hours):
            articles.append(article)

    newest = max(dates) if dates else None
    health["newest"] = iso_z(newest)
    if newest and newest < utcnow() - STALE_AFTER:
        health.update(status="stale", note="nothing new for over ten days")
    articles.sort(key=lambda a: a.published_at, reverse=True)
    articles = articles[:max_items]
    health["items"] = len(articles)
    return articles, health


def fetch(settings, http: Http) -> SourceResult:
    feeds = selected_feeds(settings.countries, settings.topics, settings.excluded_outlets)
    result = SourceResult("rss")
    with ThreadPoolExecutor(max_workers=12) as pool:
        for articles, health in pool.map(
                lambda feed: read_feed(feed, http, settings.max_per_feed, settings.max_age_hours), feeds):
            result.articles.extend(articles)
            result.feeds.append(health)
    broken = [f["name"] for f in result.feeds if f["status"] != "ok"]
    if feeds and len(broken) == len(feeds):
        result.status, result.note = "failed", "no feed could be read; check the internet connection"
    elif broken:
        result.status, result.note = "partial", f"{len(broken)} of {len(feeds)} feeds had problems: {', '.join(broken)}"
    return result
