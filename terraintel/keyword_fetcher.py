"""Keyword-based article fetcher across multiple sources."""

from typing import List, Dict, Optional
from datetime import datetime, timedelta


class KeywordFetcher:
    """Fetches articles by keyword search across all available sources."""

    def __init__(self, config):
        """
        Initialize keyword fetcher with all available sources.

        Args:
            config: TerraIntel configuration object
        """
        self.config = config

    def fetch_by_keyword(
        self,
        keyword: str,
        sources: List[str] = None,
        country: Optional[str] = None,
        language: str = 'en',
        max_results: int = 100,
        days_back: int = 7
    ) -> Dict[str, List[Dict]]:
        """
        Search for articles by keyword across multiple sources.

        Args:
            keyword: Search keyword/phrase
            sources: List of sources to search (default: all available)
            country: Country code filter (optional)
            language: Language code (default: en)
            max_results: Maximum total results across all sources
            days_back: How many days back to search (default: 7)

        Returns:
            Dictionary mapping source names to lists of articles
        """
        if sources is None:
            sources = self._get_available_sources()

        results = {}
        total_fetched = 0
        per_source_limit = max(10, max_results // len(sources))

        from_date = datetime.utcnow() - timedelta(days=days_back)

        print(f"\n🔍 Searching for '{keyword}' across {len(sources)} sources...")
        print(f"   Date range: Last {days_back} days")
        print(f"   Max results: {max_results}\n")

        for source in sources:
            if total_fetched >= max_results:
                break

            try:
                articles = self._fetch_from_source(
                    source=source,
                    keyword=keyword,
                    country=country,
                    language=language,
                    max_results=per_source_limit,
                    from_date=from_date
                )

                if articles:
                    results[source] = articles
                    total_fetched += len(articles)
                    print(f"✓ {source}: {len(articles)} articles")
                else:
                    print(f"- {source}: No results")

            except Exception as e:
                print(f"✗ {source}: Error - {str(e)}")

        print(f"\n📊 Total: {total_fetched} articles from {len(results)} sources\n")
        return results

    def _fetch_from_source(
        self,
        source: str,
        keyword: str,
        country: Optional[str],
        language: str,
        max_results: int,
        from_date: datetime
    ) -> List[Dict]:
        """Fetch keyword results from a specific source."""

        if source == 'newsapi':
            return self._fetch_newsapi(keyword, country, language, max_results, from_date)
        elif source == 'mediastack':
            return self._fetch_mediastack(keyword, country, language, max_results, from_date)
        elif source == 'guardian':
            return self._fetch_guardian(keyword, from_date, max_results)
        elif source == 'gdelt':
            return self._fetch_gdelt(keyword, country, max_results)
        elif source == 'rss':
            # RSS doesn't support keyword search, skip
            return []
        else:
            return []

    def _fetch_newsapi(
        self,
        keyword: str,
        country: Optional[str],
        language: str,
        max_results: int,
        from_date: datetime
    ) -> List[Dict]:
        """Fetch from NewsAPI by keyword."""
        if not self.config.newsapi_key:
            return []

        try:
            from newsapi import NewsApiClient
            from hashlib import sha256

            newsapi = NewsApiClient(api_key=self.config.newsapi_key)

            # Use everything endpoint for keyword search
            response = newsapi.get_everything(
                q=keyword,
                language=language,
                from_param=from_date.strftime('%Y-%m-%d'),
                page_size=min(max_results, 100),
                sort_by='publishedAt'
            )

            articles = []
            for article in response.get('articles', []):
                url = article.get('url')
                if not url:
                    continue

                url_hash = sha256(url.encode()).hexdigest()
                published_str = article.get('publishedAt')
                published_at = datetime.fromisoformat(published_str.replace('Z', '+00:00')) if published_str else datetime.utcnow()

                articles.append({
                    'source_id': article.get('source', {}).get('id') or 'newsapi',
                    'source_name': article.get('source', {}).get('name') or 'NewsAPI',
                    'title': article.get('title'),
                    'author': article.get('author'),
                    'url': url,
                    'url_hash': url_hash,
                    'content': article.get('content'),
                    'description': article.get('description'),
                    'published_at': published_at,
                    'fetched_at': datetime.utcnow(),
                    'country': country,
                    'detected_language': language
                })

            return articles

        except Exception as e:
            print(f"NewsAPI error: {e}")
            return []

    def _fetch_mediastack(
        self,
        keyword: str,
        country: Optional[str],
        language: str,
        max_results: int,
        from_date: datetime
    ) -> List[Dict]:
        """Fetch from Mediastack by keyword."""
        if not self.config.mediastack_key:
            return []

        try:
            from .mediastack_fetcher import MediastackFetcher

            fetcher = MediastackFetcher(self.config.mediastack_key)
            return fetcher.fetch_by_keyword(
                keywords=keyword,
                countries=country,
                languages=language,
                limit=max_results,
                date_from=from_date
            )

        except Exception as e:
            print(f"Mediastack error: {e}")
            return []

    def _fetch_guardian(
        self,
        keyword: str,
        from_date: datetime,
        max_results: int
    ) -> List[Dict]:
        """Fetch from The Guardian by keyword."""
        if not self.config.guardian_key:
            return []

        try:
            from .guardian_fetcher import GuardianFetcher

            fetcher = GuardianFetcher(self.config.guardian_key)
            return fetcher.search_articles(
                query=keyword,
                from_date=from_date,
                page_size=max_results
            )

        except Exception as e:
            print(f"Guardian error: {e}")
            return []

    def _fetch_gdelt(
        self,
        keyword: str,
        country: Optional[str],
        max_results: int
    ) -> List[Dict]:
        """Fetch from GDELT by keyword."""
        try:
            from .gdelt_fetcher import GDELTFetcher

            fetcher = GDELTFetcher()
            return fetcher.search_by_keyword(
                keyword=keyword,
                country=country,
                max_results=max_results
            )

        except Exception as e:
            print(f"GDELT error: {e}")
            return []

    def _get_available_sources(self) -> List[str]:
        """Get list of available sources based on API keys."""
        sources = []

        if self.config.newsapi_key:
            sources.append('newsapi')
        if self.config.mediastack_key:
            sources.append('mediastack')
        if self.config.guardian_key:
            sources.append('guardian')

        # GDELT is always available (no key required)
        sources.append('gdelt')

        return sources
