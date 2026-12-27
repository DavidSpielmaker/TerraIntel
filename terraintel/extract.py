"""Fetch article pages and pull out the text."""

import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

import trafilatura

from .sources.base import Http, RawArticle, SourceError
from .textutil import site_name, words

logging.getLogger("trafilatura").setLevel(logging.CRITICAL)
log = logging.getLogger(__name__)

ENOUGH_TEXT = 1200    # characters: below this, a feed's own text is only a teaser
MIN_TEXT = 300
WORKERS = 24
PER_SITE = 3          # simultaneous requests to one outlet
STRIKES = 3           # failures in a row before an outlet is left alone for this run
TIME_BUDGET = 180     # seconds for the whole stage


def _belongs(title: str, text: str) -> bool:
    """Reject boilerplate: real article text shares words with its headline."""
    wanted = set(words(title))
    if len(wanted) < 3:
        return True
    return len(wanted & set(words(text))) >= 2


def extract_text(html, title: str = "") -> str:
    text = trafilatura.extract(html, include_comments=False, include_tables=False, favor_precision=True) or ""
    return text if len(text) >= MIN_TEXT and _belongs(title, text) else ""


def _spread(articles: List[RawArticle]) -> List[RawArticle]:
    """Take one article per outlet in turn, so no outlet ties up the workers."""
    seen = defaultdict(int)
    ranked = []
    for article in articles:
        site = site_name(article.url)
        ranked.append((seen[site], article))
        seen[site] += 1
    return [article for _, article in sorted(ranked, key=lambda pair: pair[0])]


def fill_content(articles: List[RawArticle], http: Optional[Http] = None, budget: float = TIME_BUDGET) -> dict:
    """Add page text to articles whose source gave only a teaser. Returns counts."""
    # One quick attempt per page: a missing page costs little, a hanging one a lot.
    http = http or Http(retries=0, timeout=(5, 8))
    needed = _spread([a for a in articles if len(a.content) < ENOUGH_TEXT])
    sites = {site_name(a.url) for a in needed}
    gates = {site: threading.Semaphore(PER_SITE) for site in sites}
    strikes = dict.fromkeys(sites, 0)
    deadline = time.monotonic() + budget

    def work(article: RawArticle) -> bool:
        site = site_name(article.url)
        with gates[site]:
            if strikes[site] >= STRIKES or time.monotonic() > deadline:
                return False
            try:
                response = http.get(article.url)
            except SourceError as error:
                # 404 is about one page; anything else is about the outlet.
                if error.status != 404:
                    strikes[site] += 1
                return False
            strikes[site] = 0
        if "html" not in response.headers.get("Content-Type", "html"):
            return False
        try:
            text = extract_text(response.content, article.title)
        except Exception:  # a malformed page must not stop the run
            log.debug("extraction failed for %s", article.url, exc_info=True)
            return False
        if len(text) > len(article.content):
            article.content = text
            return True
        return False

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        filled = sum(pool.map(work, needed))
    return {
        "already_full": len(articles) - len(needed), "extracted": filled, "teaser_only": len(needed) - filled,
        "refused_by": sorted(site for site, count in strikes.items() if count >= STRIKES),
    }
