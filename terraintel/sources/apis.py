"""News APIs that need a key. Each run spends as few requests as it can."""

from datetime import timedelta

from ..settings import api_key
from ..textutil import norm_country, site_name, utcnow
from .base import Http, RawArticle, SourceError, SourceResult, usable

NO_KEY = "no API key set"


def _collect(name: str, settings, articles) -> SourceResult:
    return SourceResult(name, [a for a in articles if usable(a, settings.max_age_hours)])


def fetch_guardian(settings, http: Http) -> SourceResult:
    key = api_key("guardian")
    if not key:
        return SourceResult.skipped("guardian", NO_KEY)
    since = utcnow() - timedelta(hours=settings.max_age_hours)
    try:
        data = http.get_json("https://content.guardianapis.com/search", {
            "api-key": key, "page-size": 100, "order-by": "newest", "from-date": since.date().isoformat(),
            "section": "world|us-news|uk-news|politics|business|environment|technology|science|law|australia-news",
            "show-fields": "bodyText,trailText,byline",
        })
    except SourceError as error:
        return SourceResult.failed("guardian", str(error))
    articles = []
    for item in data.get("response", {}).get("results", []):
        fields = item.get("fields") or {}
        articles.append(RawArticle(
            url=item.get("webUrl") or "", title=item.get("webTitle") or "", source_name="The Guardian",
            source_type="guardian", published_at=item.get("webPublicationDate"),
            description=fields.get("trailText") or "", content=fields.get("bodyText") or "",
            author=(fields.get("byline") or "")[:200] or None, country="gb", language="en",
        ))
    return _collect("guardian", settings, articles)


def fetch_newsapi(settings, http: Http) -> SourceResult:
    key = api_key("newsapi")
    if not key:
        return SourceResult.skipped("newsapi", NO_KEY)
    if "us" not in settings.countries:
        # Its headlines endpoint returns nothing for any other country.
        return SourceResult.skipped("newsapi", "only covers the US, which is not one of your countries")
    try:
        data = http.get_json("https://newsapi.org/v2/top-headlines", {"country": "us", "pageSize": 100},
                             headers={"X-Api-Key": key})
    except SourceError as error:
        return SourceResult.failed("newsapi", str(error))
    articles = []
    for item in data.get("articles") or []:
        # NewsAPI cuts content at 200 characters, so leave it for the extractor.
        articles.append(RawArticle(
            url=item.get("url") or "", title=item.get("title") or "",
            source_name=(item.get("source") or {}).get("name") or site_name(item.get("url") or ""),
            source_type="newsapi", published_at=item.get("publishedAt"), description=item.get("description") or "",
            author=(item.get("author") or "")[:200] or None, country="us",
        ))
    return _collect("newsapi", settings, articles)


def fetch_newsdata(settings, http: Http) -> SourceResult:
    key = api_key("newsdata")
    if not key:
        return SourceResult.skipped("newsdata", NO_KEY)
    articles, errors = [], []
    # Ten articles per request on the free plan, so ask per country to keep a spread.
    for country in settings.countries:
        try:
            data = http.get_json("https://newsdata.io/api/1/latest", {
                "country": country, "size": 10, "prioritydomain": "top", "removeduplicate": 1,
                "excludecategory": "sports,entertainment,lifestyle",
            }, headers={"X-ACCESS-KEY": key})
        except SourceError as error:
            errors.append(f"{country}: {error}")
            if "rejected" in str(error) or "rate limit" in str(error):
                break
            continue
        for item in data.get("results") or []:
            content = item.get("content") or ""
            articles.append(RawArticle(
                url=item.get("link") or "", title=item.get("title") or "",
                source_name=item.get("source_name") or item.get("source_id") or site_name(item.get("link") or ""),
                source_type="newsdata", published_at=item.get("pubDate"), description=item.get("description") or "",
                content="" if content.startswith("ONLY AVAILABLE") else content,
                author=", ".join(str(c) for c in item.get("creator") or [] if c)[:200] or None, country=country,
            ))
    result = _collect("newsdata", settings, articles)
    if errors:
        result.status = "partial" if articles else "failed"
        result.note = "; ".join(errors)
    return result


def fetch_mediastack(settings, http: Http) -> SourceResult:
    key = api_key("mediastack")
    if not key:
        return SourceResult.skipped("mediastack", NO_KEY)
    # The free plan allows about 100 requests a month, so everything goes in one.
    try:
        data = http.get_json("https://api.mediastack.com/v1/news", {
            "access_key": key, "countries": ",".join(settings.countries), "limit": 100, "sort": "published_desc",
            "categories": "general,business,health,science,technology",
        })
    except SourceError as error:
        return SourceResult.failed("mediastack", str(error))
    articles = [RawArticle(
        url=item.get("url") or "", title=item.get("title") or "",
        source_name=item.get("source") or site_name(item.get("url") or ""), source_type="mediastack",
        published_at=item.get("published_at"), description=item.get("description") or "",
        author=(item.get("author") or "")[:200] or None, country=norm_country(item.get("country")),
        language=item.get("language"),
    ) for item in data.get("data") or []]
    return _collect("mediastack", settings, articles)
