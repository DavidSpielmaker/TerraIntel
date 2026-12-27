"""What every source shares: the article shape, HTTP, and error reporting."""

import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .. import __version__
from ..textutil import canonical_url, clean_text, is_web_url, site_name, to_utc, utcnow

# Named honestly: several outlets block browser look-alikes but allow feed readers.
USER_AGENT = f"TerraIntel/{__version__} (personal news reader)"
TIMEOUT = (6, 15)
MAX_BYTES = 4_000_000

# Video stubs, galleries and shopping posts that feeds mix in with the news.
_STUB_TITLE = re.compile(
    r"^\s*(watch|video|listen|photos?|gallery|podcast|in pictures|quiz|crossword)\s*[:|\-–]", re.I)


class SourceError(Exception):
    """A failure with a message that is safe to show: never a URL, which may hold a key."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status  # HTTP status, or 0 when no answer came back


class Disconnected(SourceError):
    """The connection could not be made, or broke."""


@dataclass
class RawArticle:
    url: str
    title: str
    source_name: str
    source_type: str
    published_at: Optional[datetime] = None
    description: str = ""
    content: str = ""
    author: Optional[str] = None
    country: Optional[str] = None
    language: Optional[str] = None
    topic: Optional[str] = None  # what the feed is about, for single-topic feeds


@dataclass
class SourceResult:
    name: str
    articles: List[RawArticle] = field(default_factory=list)
    status: str = "ok"  # ok, partial, failed, skipped
    note: str = ""
    feeds: List[Dict] = field(default_factory=list)  # RSS only: one entry per feed

    @classmethod
    def skipped(cls, name: str, note: str) -> "SourceResult":
        return cls(name, status="skipped", note=note)

    @classmethod
    def failed(cls, name: str, note: str) -> "SourceResult":
        return cls(name, status="failed", note=note)


class Http:
    """requests with timeouts, retries, a size cap and one session per thread.

    The retries come within a second or two. That does not help when a laptop went to sleep or the Wi-Fi
    dropped, so `second_try` starts over once, that many seconds after a connection failed.
    """

    def __init__(self, retries: int = 2, timeout=TIMEOUT, second_try: float = 0):
        self._local = threading.local()
        self._retries = retries
        self._timeout = timeout
        self._second_try = second_try

    def _session(self) -> requests.Session:
        if not hasattr(self._local, "session"):
            session = requests.Session()
            session.headers["User-Agent"] = USER_AGENT
            retry = Retry(total=self._retries, backoff_factor=0.5, status_forcelist=(500, 502, 503, 504),
                          allowed_methods=("GET",), raise_on_status=False)
            session.mount("https://", HTTPAdapter(max_retries=retry))
            session.mount("http://", HTTPAdapter(max_retries=retry))
            self._local.session = session
        return self._local.session

    def get(self, url: str, params: Optional[dict] = None, headers: Optional[dict] = None) -> requests.Response:
        try:
            return self._get(url, params, headers)
        except Disconnected:
            if not self._second_try:
                raise
        time.sleep(self._second_try)
        del self._local.session  # its connections are dead
        return self._get(url, params, headers)

    def _get(self, url: str, params: Optional[dict], headers: Optional[dict]) -> requests.Response:
        try:
            with self._session().get(url, params=params, headers=headers, timeout=self._timeout, stream=True) as response:
                body = b""
                for chunk in response.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SourceError("response too large")
                response._content = body
        except requests.exceptions.Timeout:
            raise SourceError("timed out") from None
        except requests.exceptions.SSLError:
            raise SourceError("certificate problem") from None
        except requests.exceptions.RequestException as error:
            raise Disconnected(f"could not connect ({type(error).__name__})") from None
        if response.status_code >= 400:
            raise SourceError(describe_status(response.status_code), response.status_code)
        return response

    def get_json(self, url: str, params: Optional[dict] = None, headers: Optional[dict] = None) -> dict:
        try:
            data = self.get(url, params, headers).json()
        except ValueError:
            raise SourceError("did not return JSON") from None
        if not isinstance(data, dict):
            raise SourceError("returned an unexpected shape")
        return data


def describe_status(code: int) -> str:
    known = {
        401: "the key or login was rejected (401)",
        403: "access refused (403)",
        404: "not found (404)",
        429: "rate limit reached (429)",
    }
    return known.get(code, f"server error ({code})" if code >= 500 else f"HTTP {code}")


def _drop_outlet(title: str, source: str) -> str:
    """Remove a trailing " - ESPN" that aggregators add to headlines."""
    head, dash, tail = title.rpartition(" - ")
    plain = re.sub(r"\W|^the|com$", "", tail.lower())
    known = re.sub(r"\W|^the|com$", "", source.lower())
    return head if dash and len(head) > 20 and plain and (plain in known or known in plain) else title


def usable(article: RawArticle, max_age_hours: int) -> bool:
    """Tidy an article in place and decide whether it is worth keeping."""
    article.title = _drop_outlet(clean_text(article.title).replace("\n", " "), article.source_name)
    if not article.title or not is_web_url(article.url) or _STUB_TITLE.match(article.title):
        return False
    article.url = canonical_url(article.url)
    if site_name(article.url) == "news.google.com":  # a redirect page, never the article
        return False
    if len(article.url) > 500:
        return False
    article.description = clean_text(article.description)
    article.content = clean_text(article.content)
    now = utcnow()
    article.published_at = min(to_utc(article.published_at) or now, now)
    return article.published_at >= now - timedelta(hours=max_age_hours)
