"""The user's watchlist: names and phrases to follow across all articles."""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional

from sqlalchemy.orm import Session, selectinload

from .database import Article, EntityMention, WatchItem, WatchMatch
from .textutil import phrase_pattern, to_utc

CATEGORIES = ["Person", "Organization", "Topic", "Location", "Custom"]


def _searchable(article: Article) -> str:
    """What an article is about: its headline, summary and names, not every passing mention."""
    names = " | ".join(m.entity.name for m in article.current_mentions if m.entity.origin)
    return "\n".join(filter(None, [article.title, article.headline, article.description, article.summary_text, names]))


def _load(session: Session, article_ids: Optional[Iterable[int]]):
    query = session.query(Article).options(
        selectinload(Article.summaries), selectinload(Article.translations),
        selectinload(Article.entity_mentions).selectinload(EntityMention.entity))
    if article_ids is None:
        return query.yield_per(500)
    ids = list(article_ids)
    return [a for start in range(0, len(ids), 500)
            for a in query.filter(Article.id.in_(ids[start:start + 500]))]


def match_articles(session: Session, article_ids: Iterable[int]) -> int:
    """Check these articles against every item on the watchlist."""
    items = session.query(WatchItem).all()
    patterns = [(item.id, phrase_pattern(item.phrase_list)) for item in items]
    added = 0
    for article in _load(session, article_ids):
        text = _searchable(article)
        for item_id, pattern in patterns:
            if pattern and pattern.search(text) and not session.get(WatchMatch, (item_id, article.id)):
                session.add(WatchMatch(watch_id=item_id, article_id=article.id))
                added += 1
    session.commit()
    return added


def add_item(session: Session, name: str, phrases: List[str], category: str = "Custom",
             item_id: Optional[str] = None, enabled: bool = True, created_at: Optional[datetime] = None) -> WatchItem:
    """Create a watchlist item and find the stored articles that match it."""
    name = name.strip()[:200]
    phrases = list(dict.fromkeys(" ".join(p.split()) for p in phrases if p and p.strip()))
    if not name or not phrases:
        raise ValueError("give a name and at least one search phrase")
    if any(len(p) < 2 for p in phrases):
        raise ValueError("search phrases need at least two characters")
    item = WatchItem(id=item_id or uuid.uuid4().hex[:8], name=name, phrases=json.dumps(phrases, ensure_ascii=False),
                     category=category if category in CATEGORIES else "Custom", enabled=enabled)
    if created_at:
        item.created_at = created_at
    session.add(item)
    session.flush()
    pattern = phrase_pattern(phrases)
    session.add_all([WatchMatch(watch_id=item.id, article_id=article.id)
                     for article in _load(session, None) if pattern.search(_searchable(article))])
    session.commit()
    return item


def import_json(session: Session, path: Path) -> int:
    """Bring over the old custom_entities.json, once."""
    added = 0
    for old in json.loads(path.read_text("utf-8")):
        if session.get(WatchItem, old["id"]) is None:
            add_item(session, old["name"], old["search_phrases"], old.get("category", "Custom"),
                     item_id=old["id"], enabled=old.get("enabled", True), created_at=to_utc(old.get("created_at")))
            added += 1
    return added
