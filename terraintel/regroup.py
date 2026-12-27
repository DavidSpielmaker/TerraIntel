"""Corrections to the grouping, made by the reader from the dashboard or the terminal.

Each one is saved at once and kept by later runs. `rewrite` then brings the texts up to date.
"""

import json
from collections import Counter
from typing import Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from . import links
from .ai import Claude
from .brief import write_entries
from .database import Article, Story
from .stories import MAX_SPAN, Vectors, stem, summarize_facts, write_stories
from .textutil import words


class Refused(Exception):
    """The correction makes no sense. The message is for the reader."""


def _story(session: Session, story_id: int) -> Story:
    story = session.get(Story, story_id)
    if not story:
        raise Refused(f"There is no story {story_id}")
    return story


def _recount(story: Story) -> None:
    """Bring a story in line with its articles. Its text falls back to its main article's until it is rewritten."""
    story.written_for, story.why_it_matters, story.coverage_note = 0, None, None
    summarize_facts(story, list(story.articles))


def _drop_text(session: Session, story_ids: Iterable[int]) -> None:
    """Shared entries that hold these stories need a new text as well."""
    brief, touched = links.latest_brief(session), set(story_ids)
    if brief:
        brief.related = json.dumps([
            group | {"headline": None, "summary": None, "why_it_matters": None} if touched & set(group["stories"]) else group
            for group in brief.related_list])


def move_articles(session: Session, article_ids: Iterable[int], story_id: Optional[int] = None) -> Dict:
    """Move articles to another story, or into a new one of their own when `story_id` is None.

    A story left without articles is removed, so moving all of them merges two stories.
    Returns where they went, the stories to rewrite, and the story they came from (None if it is gone or was several).
    """
    wanted = set(article_ids)
    articles = session.query(Article).filter(Article.id.in_(wanted)).order_by(Article.published_at.desc()).all()
    if not articles or len(articles) != len(wanted):
        raise Refused("Those articles are no longer there")
    sources = {a.story_id: a.story for a in articles if a.story_id}
    if story_id is None:
        if len(sources) == 1 and len(articles) == len(next(iter(sources.values())).articles):
            raise Refused("These articles already are a story of their own")
        target = Story(headline=articles[0].headline)
        session.add(target)
        session.flush()
    else:
        target = _story(session, story_id)
        sources.pop(story_id, None)
        articles = [a for a in articles if a.story_id != story_id]
        if not articles:
            raise Refused("They already are in that story")
    dates = [a.published_at for a in [*articles, *target.articles]]
    if None in dates:
        session.rollback()
        raise Refused("An article without a date cannot be in a story")
    if max(dates) - min(dates) > MAX_SPAN:
        session.rollback()
        raise Refused(f"A story spans {MAX_SPAN.days} days at most, and these are further apart")

    for article in articles:
        article.story = target
    session.flush()
    left = []
    for number, source in sources.items():
        session.expire(source, ["articles"])
        if source.articles:
            left.append(number)
            _recount(source)
            if not links.get(session, number, target.id):
                links.put(session, number, target.id, links.DIFFERENT)
        else:
            links.replace_story(session, number, target.id)
            session.delete(source)
    session.flush()
    session.expire(target, ["articles"])
    _recount(target)
    changed = [target.id, *left]
    _drop_text(session, changed)
    session.commit()
    return {"story": target.id, "rewrite": changed, "came_from": left[0] if len(left) == len(sources) == 1 else None}


def _entry_of(groups: List[dict], story_id: int) -> List[int]:
    return next((group["stories"] for group in groups if story_id in group["stories"]), [story_id])


def share_entry(session: Session, story_id: int, other_id: int) -> Dict:
    """Show two stories, with whatever either already shares an entry with, as one entry from now on."""
    _story(session, story_id), _story(session, other_id)
    if story_id == other_id:
        raise Refused("Choose a different story")
    brief = links.latest_brief(session)
    groups = brief.related_list if brief else []
    mine, theirs = _entry_of(groups, story_id), _entry_of(groups, other_id)
    for one in mine:  # joining them overrules an earlier "not related" between any of these
        for other in theirs:
            link = links.get(session, one, other) if one != other else None
            if link and link.kind == links.UNRELATED:
                link.kind = links.DIFFERENT
    links.put(session, story_id, other_id, links.RELATED)
    if brief and mine is not theirs:
        merged = list(dict.fromkeys([*theirs, *mine]))
        rest = [g for g in groups if g["stories"] is not mine and g["stories"] is not theirs]
        brief.related = json.dumps([*rest, {"stories": merged, "headline": None, "summary": None, "why_it_matters": None}])
    session.commit()
    return {"rewrite": [story_id, other_id]}


def leave_entry(session: Session, story_id: int) -> Dict:
    """Show a story on its own from now on, apart from the stories it shares an entry with."""
    _story(session, story_id)
    brief = links.latest_brief(session)
    groups = brief.related_list if brief else []
    others = [i for i in _entry_of(groups, story_id) if i != story_id]
    others += [i for i, kind in links.of(session, story_id).items() if kind == links.RELATED and i not in others]
    if not others:
        raise Refused("That story already has an entry of its own")
    for other in others:
        links.put(session, story_id, other, links.UNRELATED)
    if brief:
        kept = []
        for group in groups:
            if story_id in group["stories"]:
                group = {"stories": [i for i in group["stories"] if i != story_id],
                         "headline": None, "summary": None, "why_it_matters": None}
            if len(group["stories"]) > 1:
                kept.append(group)
        brief.related = json.dumps(kept)
    session.commit()
    return {"rewrite": others, "others": others}


def forget(session: Session, story_id: int, other_id: int) -> None:
    """Drop a correction, and leave the pair to later runs again."""
    link = links.get(session, story_id, other_id)
    if not link:
        raise Refused("That correction is no longer there")
    session.delete(link)
    session.commit()


def rewrite(session: Session, claude: Optional[Claude], story_ids: Iterable[int]) -> List[str]:
    """Have Claude write the changed stories and shared entries again. Returns problems.

    Without Claude they keep their main article's text, and the next run with Claude writes them.
    """
    story_ids = list(story_ids)
    if not claude:
        return []
    problems = write_stories(session, claude, story_ids, only=True)["problems"]
    brief = links.latest_brief(session)
    waiting = [g["stories"] for g in brief.related_list if not g.get("headline")] if brief else []
    stories = session.query(Story).filter(Story.id.in_({i for ids in waiting for i in ids})).all()
    present = {s.id for s in stories}
    waiting = [ids for ids in waiting if len(present & set(ids)) > 1]
    if waiting:
        written, failed = write_entries(claude, stories, [[i for i in ids if i in present] for ids in waiting])
        problems += failed
        texts = {tuple(ids): entry for ids, entry in zip(waiting, written)}
        session.refresh(brief)  # another correction may have been made meanwhile
        brief.related = json.dumps([
            group if group.get("headline") else group | texts.get(tuple(group["stories"]), {}) | {"stories": group["stories"]}
            for group in brief.related_list])
        session.commit()
    return problems


def find_stories(session: Session, text: str = "", story_id: Optional[int] = None, article_ids: Iterable[int] = (),
                 limit: int = 8) -> List[Story]:
    """Stories to move something to: those matching `text`, or the most similar ones."""
    articles = session.query(Article).filter(Article.id.in_(list(article_ids))).all()
    here = session.get(Story, story_id) if story_id else None
    about = [f"{a.headline} {a.summary_text}" for a in articles] or ([f"{here.headline} {here.summary or ''}"] if here else [])
    dates = [a.published_at for a in articles if a.published_at] or ([here.first_published, here.last_published] if here else [])
    query = session.query(Story).filter(Story.article_count > 0)
    if dates:
        query = query.filter(Story.last_published >= max(dates) - MAX_SPAN, Story.first_published <= min(dates) + MAX_SPAN)
    if here:
        query = query.filter(Story.id != here.id)
    for word in text.split()[:8]:
        query = query.filter(Story.headline.icontains(word, autoescape=True))
    stories = query.order_by(Story.last_published.desc()).limit(3000).all()
    if not about:
        return stories[:limit]

    def count(words_of: str) -> Counter:
        return Counter(stem(word) for word in words(words_of))
    documents = [count(f"{s.headline} {s.summary or ''}") for s in stories]
    vectors = Vectors(documents)
    wanted = vectors.weigh(count(" ".join(about)))
    likeness = {s.id: sum(weight * wanted.get(term, 0.0) for term, weight in vectors.weigh(document).items())
                for s, document in zip(stories, documents)}
    return sorted(stories, key=lambda s: likeness[s.id], reverse=True)[:limit]
