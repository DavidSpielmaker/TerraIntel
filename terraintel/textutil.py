"""Small text, URL and date helpers shared by every stage of the pipeline."""

import hashlib
import html
import re
from datetime import datetime, timezone
from typing import Iterable, List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# --- Dates: the database stores naive UTC everywhere. ---


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc(value) -> Optional[datetime]:
    """Convert an ISO string or datetime to naive UTC. Naive input is taken as UTC."""
    if not value:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def iso_z(value: Optional[datetime]) -> Optional[str]:
    """ISO 8601 with an explicit Z, so browsers do not read it as local time."""
    return value.isoformat(timespec="seconds") + "Z" if value else None


# --- URLs ---

_TRACKING_PREFIXES = ("utm_", "at_", "ns_", "mc_", "pk_")
_TRACKING_KEYS = {
    "fbclid", "gclid", "cmp", "cmpid", "ref", "ref_src", "smid", "ncid", "ftag", "ocid",
    "traffic_source", "taid", "partner", "emc", "rss", "mod", "xtor", "maca",
}


def canonical_url(url: str) -> str:
    """Strip tracking parameters and fragments so one article has one URL."""
    parts = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in _TRACKING_KEYS and not k.lower().startswith(_TRACKING_PREFIXES)
    ]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), ""))


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


def is_web_url(url: Optional[str]) -> bool:
    if not url:
        return False
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or "." not in host:
        return False
    # Feed content decides which URLs get fetched; never let it name this machine or LAN.
    return not re.fullmatch(r"[\d.]+|localhost(\..*)?|.*\.(local|internal|lan)", host)


def site_name(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def on_site(url: str, sites) -> bool:
    """Whether a page is on one of these sites. "example.com" also covers news.example.com."""
    host = site_name(url)
    return any(host == site or host.endswith("." + site) for site in sites)


# --- Text ---

_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)
_SPACE = re.compile(r"[ \t\r\f\v\u00a0]+")


def clean_text(value: Optional[str]) -> str:
    """Turn feed HTML into plain text."""
    if not value:
        return ""
    text = _BLOCK.sub(" ", value)
    text = re.sub(r"<\s*(br|/p|/div|/li)\b[^>]*>", "\n", text, flags=re.I)
    text = _TAG.sub(" ", text)
    text = html.unescape(html.unescape(text))
    text = _TAG.sub(" ", text)
    text = _SPACE.sub(" ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def first_sentences(text: str, count: int = 3, max_chars: int = 600) -> str:
    flat = re.sub(r"\s+", " ", text or "").strip()
    sentences = re.split(r"(?<=[.!?。])\s+(?=[\"“'A-Z0-9])", flat)
    result = " ".join(sentences[:count])
    if len(result) > max_chars:
        result = result[:max_chars].rsplit(" ", 1)[0] + "…"
    return result


_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
STOPWORDS = frozenset(
    """a about above after again against all also am an and any are as at be because been before being
    below between both but by can could did do does doing down during each few for from further had has
    have having he her here hers him his how i if in into is it its itself just last like made make may
    me more most my new no nor not now of off on once one only or other our out over own people said same
    say says she should so some such than that the their them then there these they this those three
    through to today too two under until up us very was we week were what when where which while who whom
    why will with would year years you your""".split()
)


def words(text: str) -> List[str]:
    """Lower-case content words, with possessives removed."""
    found = (re.sub(r"['’]s?$", "", w) for w in _WORD.findall((text or "").lower()))
    return [w for w in found if len(w) > 1 and w not in STOPWORDS]


def phrase_pattern(phrases: Iterable[str]) -> Optional[re.Pattern]:
    """A whole-word matcher, so "AI" does not match "said".

    Phrases of up to three letters in capitals ("AI", "EU", "UN") stay
    case-sensitive; anything longer ignores case.
    """
    exact, loose = [], []
    for phrase in phrases:
        phrase = phrase.strip()
        if not phrase:
            continue
        escaped = r"\s+".join(re.escape(p) for p in phrase.split())
        (exact if len(phrase) <= 3 and phrase.isupper() else loose).append(escaped)
    parts = []
    if exact:
        parts.append(rf"(?<!\w)(?:{'|'.join(exact)})(?!\w)")
    if loose:
        parts.append(rf"(?i:(?<!\w)(?:{'|'.join(loose)})(?!\w))")
    return re.compile("|".join(parts)) if parts else None


# --- Countries ---

_COUNTRY_ALIASES = {"uk": "gb", "en": "gb", "usa": "us", "el": "gr"}


def norm_country(code: Optional[str]) -> Optional[str]:
    """Lower-case ISO 3166 alpha-2, or None."""
    code = (code or "").strip().lower()
    code = _COUNTRY_ALIASES.get(code, code)
    return code if re.fullmatch(r"[a-z]{2}", code) else None
