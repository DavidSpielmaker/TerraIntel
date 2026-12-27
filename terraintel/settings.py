"""User settings (stored in the database) and API keys (stored in .env)."""

import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from dotenv import dotenv_values
from sqlalchemy.orm import Session

from . import paths
from .database import UserPreference
from .textutil import norm_country

TOPICS = [
    "politics", "diplomacy", "defense", "security", "crime", "law", "economics", "business",
    "energy", "technology", "science", "health", "environment", "disaster", "society",
    "sports", "entertainment",
]
SOURCE_NAMES = ["rss", "guardian", "newsapi", "newsdata", "mediastack", "gdelt"]
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]

API_KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "guardian": "GUARDIAN_API_KEY",
    "newsapi": "NEWSAPI_KEY",
    "newsdata": "NEWSDATA_API_KEY",
    "mediastack": "MEDIASTACK_API_KEY",
}


class SettingError(ValueError):
    """A setting or key was given a value it cannot take."""


# --- Validators: take the text or JSON value, return the typed value. ---


def _items(value) -> List[str]:
    parts = value.split(",") if isinstance(value, str) else list(value or [])
    return list(dict.fromkeys(str(p).strip().lower() for p in parts if str(p).strip()))


def _choices(allowed: List[str], required: bool = False):
    def check(value):
        items = _items(value)
        unknown = [i for i in items if i not in allowed]
        if unknown:
            raise SettingError(f"unknown value: {', '.join(unknown)}. Choose from: {', '.join(allowed)}")
        if required and not items:
            raise SettingError("choose at least one")
        return items

    return check


def _countries(value):
    items = _items(value)
    codes = [norm_country(i) for i in items]
    if None in codes:
        raise SettingError("use two-letter country codes, such as us,gb,de")
    return list(dict.fromkeys(codes))


def _sites(value):
    sites = [re.sub(r"^(https?://)?(www\.)?", "", item).split("/")[0] for item in _items(value)]
    if not all(re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", site) for site in sites):
        raise SettingError("use website addresses, such as example.com,example.org")
    return list(dict.fromkeys(sites))


def _integer(low: int, high: int):
    def check(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise SettingError("must be a whole number") from None
        if not low <= number <= high:
            raise SettingError(f"must be between {low} and {high}")
        return number

    return check


def _boolean(value):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "yes", "on", "1"):
        return True
    if text in ("false", "no", "off", "0"):
        return False
    raise SettingError("must be true or false")


def _one_of(allowed: List[str]):
    def check(value):
        if value not in allowed:
            raise SettingError(f"choose from: {', '.join(allowed)}")
        return value

    return check


def _times(value):
    items = _items(value)
    if not items or any(not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in items):
        raise SettingError("use 24-hour times, such as 07:00 or 07:00,18:30")
    return sorted(items)


@dataclass(frozen=True)
class Field:
    default: Any
    parse: Callable[[Any], Any]
    help: str


FIELDS: Dict[str, Field] = {
    "topics": Field(["politics", "security", "defense", "energy", "economics"], _choices(TOPICS),
                    "Topics that rank higher in your brief"),
    "excluded_topics": Field([], _choices(TOPICS), "Topics left out of your brief"),
    "countries": Field(["us", "gb", "de", "fr", "cn", "ru", "jp", "in", "au"], _countries,
                       "Countries whose news outlets are read, besides the international ones"),
    "sources": Field(["rss", "guardian", "newsapi", "newsdata", "mediastack"],
                     _choices(SOURCE_NAMES, required=True), "Where articles come from"),
    "excluded_outlets": Field([], _sites, "Outlets to leave out, by website, such as example.com"),
    "max_age_hours": Field(48, _integer(6, 336), "Ignore articles older than this when fetching"),
    "max_per_feed": Field(25, _integer(1, 200), "Newest articles to take from each feed"),
    "brief_hours": Field(24, _integer(1, 720), "How far back the brief looks"),
    "brief_stories": Field(15, _integer(1, 100), "Stories in the brief"),
    "ai_enabled": Field(True, _boolean, "Use Claude for summaries, topics, places and entities"),
    "ai_model": Field("claude-haiku-5-5", _one_of(MODELS), "Claude model"),
    "ai_max_articles": Field(800, _integer(0, 5000), "Most articles sent to Claude in one run"),
    "notify": Field(True, _boolean, "Show a macOS notification after each scheduled run"),
    "schedule_times": Field(["07:00"], _times, "When the scheduled run happens"),
}


def _to_text(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return ",".join(value) if isinstance(value, list) else str(value)


class Settings:
    """Typed access to every setting: settings.brief_hours, settings.topics, ..."""

    def __init__(self, session: Session):
        self._session = session
        stored = {p.key: p.value for p in session.query(UserPreference)}
        self._values = {}
        for key, field in FIELDS.items():
            value = field.default
            if stored.get(key) is not None:
                try:
                    value = field.parse(stored[key])
                except SettingError:
                    pass  # a value from an older version; the default is safer than a crash
            self._values[key] = value

    def __getattr__(self, key: str):
        try:
            return self.__dict__["_values"][key]
        except KeyError:
            raise AttributeError(key) from None

    def as_dict(self) -> Dict[str, Any]:
        return dict(self._values)

    def set(self, key: str, value) -> Any:
        self.update({key: value})
        return self._values[key]

    def update(self, changes: Dict[str, Any]) -> None:
        """Validate every change first, then save them together."""
        parsed = {}
        for key, value in changes.items():
            if key not in FIELDS:
                raise SettingError(f"unknown setting: {key}")
            try:
                parsed[key] = FIELDS[key].parse(value)
            except SettingError as error:
                raise SettingError(f"{key}: {error}") from None
        for key, value in parsed.items():
            row = self._session.query(UserPreference).filter_by(key=key).first()
            if row is None:
                row = UserPreference(key=key)
                self._session.add(row)
            row.value = _to_text(value)
        self._session.commit()
        self._values.update(parsed)


# --- API keys ---


def api_key(name: str) -> Optional[str]:
    """The key from TerraIntel's own .env, else from the environment."""
    variable = API_KEYS[name]
    value = dotenv_values(paths.env_path()).get(variable) or os.environ.get(variable) or ""
    value = value.strip()
    return None if not value or value.startswith("your_") else value


def save_api_key(name: str, value: str) -> None:
    """Add or replace one key in .env, leaving every other line as it is."""
    if name not in API_KEYS:
        raise SettingError(f"unknown key: {name}")
    value = value.strip()
    if not re.fullmatch(r"[\w.\-]{8,300}", value, flags=re.ASCII):
        raise SettingError("that does not look like an API key")
    variable = API_KEYS[name]
    paths.ensure_home()
    path = paths.env_path()
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [line for line in lines if not re.match(rf"\s*{variable}\s*=", line)]
    lines.append(f"{variable}={value}")
    temporary = path.with_name(".env.tmp")
    temporary.touch(mode=0o600)
    temporary.chmod(0o600)
    temporary.write_text("\n".join(lines) + "\n")
    temporary.replace(path)
