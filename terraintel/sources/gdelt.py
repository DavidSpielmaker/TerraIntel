"""GDELT: a free index of world news. Broad but noisy, so it is off by default."""

import time
from datetime import datetime

from ..textutil import norm_country, site_name
from .base import Http, RawArticle, SourceError, SourceResult, usable

PAUSE_SECONDS = 6  # GDELT asks for at most one request every five seconds

_COUNTRY_CODES = {  # GDELT returns country names
    "united states": "us", "united kingdom": "gb", "germany": "de", "france": "fr", "china": "cn",
    "russia": "ru", "japan": "jp", "india": "in", "australia": "au", "canada": "ca", "brazil": "br",
    "israel": "il", "ukraine": "ua", "south korea": "kr", "italy": "it", "spain": "es", "mexico": "mx",
}


def _seen(value: str):
    try:
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ")
    except (TypeError, ValueError):
        return None


def fetch(settings, http: Http) -> SourceResult:
    articles, errors = [], []
    for index, topic in enumerate(settings.topics):
        if index:
            time.sleep(PAUSE_SECONDS)
        try:
            data = http.get_json("https://api.gdeltproject.org/api/v2/doc/doc", {
                "query": f"{topic} sourcelang:english", "mode": "artlist", "format": "json", "maxrecords": 50,
                "timespan": f"{min(settings.max_age_hours, 72)}h", "sort": "hybridrel",
            })
        except SourceError as error:
            errors.append(f"{topic}: {error}")
            if "rate limit" in str(error):
                break
            continue
        for item in data.get("articles") or []:
            articles.append(RawArticle(
                url=item.get("url") or "", title=item.get("title") or "",
                source_name=item.get("domain") or site_name(item.get("url") or ""), source_type="gdelt",
                published_at=_seen(item.get("seendate")), language="en",
                country=norm_country(_COUNTRY_CODES.get((item.get("sourcecountry") or "").lower())),
            ))
    result = SourceResult("gdelt", [a for a in articles if usable(a, settings.max_age_hours)])
    if errors:
        result.status = "partial" if articles else "failed"
        result.note = "; ".join(errors)
    return result
