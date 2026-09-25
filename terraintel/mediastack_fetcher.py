"""Article fetcher from Mediastack API."""

import hashlib
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional


class MediastackFetcher:
    """Fetches articles from Mediastack API (7,500+ news sources)."""

    def __init__(self, api_key: str):
        """
        Initialize Mediastack fetcher.

        Args:
            api_key: Mediastack API key (free tier: 100 requests/month)
        """
        self.api_key = api_key
        self.base_url = "http://api.mediastack.com/v1"  # Free tier uses HTTP

    def fetch_by_country(
        self,
        country: str,
        languages: Optional[str] = None,
        categories: Optional[str] = None,
        keywords: Optional[str] = None,
        limit: int = 25,
        offset: int = 0
    ) -> List[Dict]:
        """
        Fetch news articles by country.

        Args:
            country: 2-letter ISO country code (e.g., 'us', 'gb', 'de')
            languages: Comma-separated language codes (e.g., 'en,de')
            categories: Comma-separated categories (general, business, entertainment,
                       health, science, sports, technology)
            keywords: Keywords to search for
            limit: Number of articles to fetch (max 100, default 25)
            offset: Pagination offset

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/news"

        params = {
            'access_key': self.api_key,
            'countries': country.lower(),
            'limit': min(limit, 100),
            'offset': offset,
            'sort': 'published_desc'
        }

        if languages:
            params['languages'] = languages
        if categories:
            params['categories'] = categories
        if keywords:
            params['keywords'] = keywords

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if 'data' in data:
                return self._process_articles(data['data'], country)
            elif 'error' in data:
                error_msg = data['error'].get('message', 'Unknown error')
                print(f"Mediastack API error: {error_msg}")
                return []
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from Mediastack: {e}")
            return []

    def fetch_by_sources(
        self,
        sources: str,
        languages: Optional[str] = None,
        categories: Optional[str] = None,
        keywords: Optional[str] = None,
        limit: int = 25
    ) -> List[Dict]:
        """
        Fetch news articles from specific sources.

        Args:
            sources: Comma-separated source identifiers
            languages: Comma-separated language codes
            categories: Comma-separated categories
            keywords: Keywords to search for
            limit: Number of articles to fetch

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/news"

        params = {
            'access_key': self.api_key,
            'sources': sources,
            'limit': min(limit, 100),
            'sort': 'published_desc'
        }

        if languages:
            params['languages'] = languages
        if categories:
            params['categories'] = categories
        if keywords:
            params['keywords'] = keywords

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if 'data' in data:
                return self._process_articles(data['data'])
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from Mediastack: {e}")
            return []

    def fetch_by_keyword(
        self,
        keywords: str,
        countries: Optional[str] = None,
        languages: Optional[str] = None,
        categories: Optional[str] = None,
        limit: int = 25,
        date_from: Optional[datetime] = None
    ) -> List[Dict]:
        """
        Search articles by keyword.

        Args:
            keywords: Keywords to search for
            countries: Country code filter (optional)
            languages: Language codes (optional)
            categories: Category filter (optional)
            limit: Number of results (max 100)
            date_from: Start date for search (optional)

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/news"

        params = {
            'access_key': self.api_key,
            'keywords': keywords,
            'limit': min(limit, 100),
            'sort': 'published_desc'
        }

        if countries:
            params['countries'] = countries
        if languages:
            params['languages'] = languages
        if categories:
            params['categories'] = categories
        if date_from:
            params['date'] = date_from.strftime('%Y-%m-%d')

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if 'data' in data:
                return self._process_articles(data['data'], countries)
            elif 'error' in data:
                error_msg = data['error'].get('message', 'Unknown error')
                print(f"Mediastack API error: {error_msg}")
                return []
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from Mediastack: {e}")
            return []

    def get_sources(
        self,
        country: Optional[str] = None,
        category: Optional[str] = None,
        language: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """
        Get available news sources.

        Args:
            country: Filter by country code
            category: Filter by category
            language: Filter by language code
            limit: Maximum number of sources to return

        Returns:
            List of source dictionaries
        """
        endpoint = f"{self.base_url}/sources"

        params = {
            'access_key': self.api_key,
            'limit': min(limit, 100)
        }

        if country:
            params['countries'] = country
        if category:
            params['categories'] = category
        if language:
            params['languages'] = language

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            return data.get('data', [])

        except requests.exceptions.RequestException as e:
            print(f"Error fetching sources from Mediastack: {e}")
            return []

    def _process_articles(
        self,
        articles: List[Dict],
        country: Optional[str] = None
    ) -> List[Dict]:
        """
        Process and normalize Mediastack article data.

        Args:
            articles: Raw articles from API
            country: Country code to assign

        Returns:
            Processed articles with normalized fields
        """
        processed = []

        for article in articles:
            # Skip articles without URL or title
            if not article.get('url') or not article.get('title'):
                continue

            # Generate URL hash for deduplication
            url_hash = hashlib.sha256(article['url'].encode()).hexdigest()

            # Parse published date
            published_at = None
            if article.get('published_at'):
                try:
                    published_at = datetime.fromisoformat(
                        article['published_at'].replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError):
                    published_at = datetime.utcnow()

            # Detect language from article
            detected_language = article.get('language')

            # Extract country if not provided
            if not country and article.get('country'):
                country = article['country'].lower()

            processed_article = {
                'source_id': article.get('source'),
                'source_name': article.get('source'),
                'title': article.get('title'),
                'author': article.get('author'),
                'url': article.get('url'),
                'url_hash': url_hash,
                'content': None,  # Mediastack doesn't provide full content
                'description': article.get('description'),
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country,
                'detected_language': detected_language,
                'category': article.get('category')
            }

            processed.append(processed_article)

        return processed

    @staticmethod
    def get_supported_countries() -> Dict[str, str]:
        """
        Get list of supported countries for Mediastack.

        Returns:
            Dictionary mapping country codes to country names
        """
        return {
            'ae': 'United Arab Emirates',
            'ar': 'Argentina',
            'at': 'Austria',
            'au': 'Australia',
            'be': 'Belgium',
            'bg': 'Bulgaria',
            'br': 'Brazil',
            'ca': 'Canada',
            'ch': 'Switzerland',
            'cn': 'China',
            'co': 'Colombia',
            'cu': 'Cuba',
            'cz': 'Czech Republic',
            'de': 'Germany',
            'eg': 'Egypt',
            'fr': 'France',
            'gb': 'United Kingdom',
            'gr': 'Greece',
            'hk': 'Hong Kong',
            'hu': 'Hungary',
            'id': 'Indonesia',
            'ie': 'Ireland',
            'il': 'Israel',
            'in': 'India',
            'it': 'Italy',
            'jp': 'Japan',
            'kr': 'South Korea',
            'lt': 'Lithuania',
            'lv': 'Latvia',
            'ma': 'Morocco',
            'mx': 'Mexico',
            'my': 'Malaysia',
            'ng': 'Nigeria',
            'nl': 'Netherlands',
            'no': 'Norway',
            'nz': 'New Zealand',
            'ph': 'Philippines',
            'pl': 'Poland',
            'pt': 'Portugal',
            'ro': 'Romania',
            'rs': 'Serbia',
            'ru': 'Russia',
            'sa': 'Saudi Arabia',
            'se': 'Sweden',
            'sg': 'Singapore',
            'si': 'Slovenia',
            'sk': 'Slovakia',
            'th': 'Thailand',
            'tr': 'Turkey',
            'tw': 'Taiwan',
            'ua': 'Ukraine',
            'us': 'United States',
            've': 'Venezuela',
            'za': 'South Africa'
        }

    @staticmethod
    def get_supported_languages() -> List[str]:
        """Get list of supported languages."""
        return [
            'ar', 'de', 'en', 'es', 'fr', 'he', 'it', 'nl',
            'no', 'pt', 'ru', 'se', 'zh'
        ]

    @staticmethod
    def get_supported_categories() -> List[str]:
        """Get list of supported categories."""
        return [
            'general',
            'business',
            'entertainment',
            'health',
            'science',
            'sports',
            'technology'
        ]
