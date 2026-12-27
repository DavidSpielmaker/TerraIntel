"""Turn fetched articles into database rows, without duplicates."""

from collections import defaultdict
from datetime import timedelta
from typing import Callable, List, Optional

from sqlalchemy.orm import Session

from .database import Article
from .sources.base import RawArticle
from .textutil import url_hash, utcnow

# An outlet using one headline twice within this time has republished the article.
# Further apart, it is more likely a regular column such as "Morning briefing".
REPUBLISHED = timedelta(hours=24)


def only_new(session: Session, raw: List[RawArticle]) -> List[RawArticle]:
    """Drop repeats, both within this batch and against what is stored."""
    unique, titles = {}, set()
    # Prefer the copy that already carries the most text.
    for article in sorted(raw, key=lambda a: len(a.content), reverse=True):
        title = (article.source_name.lower(), article.title.lower())
        if article.url not in unique and title not in titles:
            unique[article.url] = article
            titles.add(title)

    hashes = {url_hash(url): url for url in unique}
    keys = list(hashes)
    for start in range(0, len(keys), 500):
        chunk = keys[start:start + 500]
        for (known,) in session.query(Article.url_hash).filter(Article.url_hash.in_(chunk)):
            unique.pop(hashes[known], None)
    if not unique:
        return []

    earliest = min(a.published_at for a in unique.values()) - REPUBLISHED
    stored = defaultdict(list)
    for name, title, published in (session.query(Article.source_name, Article.title, Article.published_at)
                                   .filter(Article.published_at >= earliest)):
        stored[((name or "").lower(), title.lower())].append(published)
    return [a for a in unique.values()
            if not any(abs(a.published_at - published) <= REPUBLISHED
                       for published in stored.get((a.source_name.lower(), a.title.lower()), ()))]


def store(session: Session, raw: List[RawArticle], prepare: Callable[[Article, Optional[str]], None]) -> List[int]:
    """Save articles and return their ids. `prepare` fills in the basic analysis."""
    rows = []
    now = utcnow()
    for item in raw:
        row = Article(
            source_name=item.source_name[:200], source_type=item.source_type, title=item.title,
            author=item.author, url=item.url, url_hash=url_hash(item.url), content=item.content or None,
            description=item.description or None, published_at=item.published_at, fetched_at=now,
            country=item.country, detected_language=item.language, analysis_attempts=0,
        )
        prepare(row, item.topic)
        session.add(row)
        rows.append(row)
    session.commit()
    return [row.id for row in rows]
