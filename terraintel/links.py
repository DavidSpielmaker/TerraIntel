"""What the reader has said about pairs of stories, so that later runs respect it.

Every link means the two are different stories and must not be merged again. On top
of that, `related` ones always share an entry in the brief, and `unrelated` ones never do.
"""

import json
from collections import defaultdict
from typing import Dict, Optional, Set, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .database import Brief, StoryLink

DIFFERENT, RELATED, UNRELATED = "different", "related", "unrelated"


def pair(one: int, other: int) -> Tuple[int, int]:
    return min(one, other), max(one, other)


def get(session: Session, one: int, other: int) -> Optional[StoryLink]:
    a, b = pair(one, other)
    return session.query(StoryLink).filter_by(story_a=a, story_b=b).first()


def put(session: Session, one: int, other: int, kind: str) -> None:
    link = get(session, one, other)
    if link:
        link.kind = kind
    else:
        a, b = pair(one, other)
        session.add(StoryLink(story_a=a, story_b=b, kind=kind))
    session.flush()


def of(session: Session, story_id: int) -> Dict[int, str]:
    """The stories linked to this one, and how."""
    rows = session.query(StoryLink).filter(or_(StoryLink.story_a == story_id, StoryLink.story_b == story_id))
    return {row.story_b if row.story_a == story_id else row.story_a: row.kind for row in rows}


def never_merge(session: Session) -> Dict[int, Set[int]]:
    apart = defaultdict(set)
    for row in session.query(StoryLink):
        apart[row.story_a].add(row.story_b)
        apart[row.story_b].add(row.story_a)
    return apart


def in_brief(session: Session) -> Dict[Tuple[int, int], bool]:
    """Pairs that must (True) or must not (False) share an entry."""
    rows = session.query(StoryLink).filter(StoryLink.kind.in_((RELATED, UNRELATED)))
    return {(row.story_a, row.story_b): row.kind == RELATED for row in rows}


def latest_brief(session: Session) -> Optional[Brief]:
    return session.query(Brief).order_by(Brief.id.desc()).first()


def replace_story(session: Session, gone: int, survivor: Optional[int]) -> None:
    """Hand a story's links and its place in the brief to the story that took its articles, if one did.

    Call this before deleting a story: SQLite may give its number to a new one.
    """
    for other, kind in of(session, gone).items():
        session.delete(get(session, gone, other))
        session.flush()
        if survivor and other != survivor:
            known = get(session, survivor, other)
            if not known or known.kind == DIFFERENT:
                put(session, survivor, other, kind)
    brief = latest_brief(session)
    if brief and any(gone in group["stories"] for group in brief.related_list):
        groups = []
        for group in brief.related_list:
            ids = [survivor if i == gone else i for i in group["stories"]]
            ids = [i for i in dict.fromkeys(ids) if i]
            if len(ids) > 1:
                groups.append(group | {"stories": ids})
        brief.related = json.dumps(groups)
    session.flush()
