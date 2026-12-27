"""Every place articles come from, behind one interface.

A source is a function: (settings, http) -> SourceResult. It never raises for a
bad feed or a refused key; it reports what went wrong so the run can say so.
"""

from .base import Http, RawArticle, SourceResult
from . import apis, gdelt, rss

SOURCES = {
    "rss": rss.fetch,
    "guardian": apis.fetch_guardian,
    "newsapi": apis.fetch_newsapi,
    "newsdata": apis.fetch_newsdata,
    "mediastack": apis.fetch_mediastack,
    "gdelt": gdelt.fetch,
}

__all__ = ["Http", "RawArticle", "SourceResult", "SOURCES"]
