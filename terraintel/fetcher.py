"""Article fetcher from various news sources."""

import hashlib
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import json


class ArticleFetcher:
    """Fetches articles from various news APIs."""

    def __init__(self, api_key: str):
        """Initialize fetcher with API key."""
        self.api_key = api_key
        self.base_url = "https://newsapi.org/v2"

    def fetch_by_country(
        self,
        country: str,
        category: Optional[str] = None,
        query: Optional[str] = None,
        page_size: int = 100
    ) -> List[Dict]:
        """
        Fetch top headlines by country.

        Args:
            country: 2-letter ISO country code (e.g., 'us', 'gb', 'de')
            category: News category (business, entertainment, general, health, science, sports, technology)
            query: Keywords to search for
            page_size: Number of articles to fetch (max 100)

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/top-headlines"

        params = {
            'country': country.lower(),
            'apiKey': self.api_key,
            'pageSize': min(page_size, 100)
        }

        if category:
            params['category'] = category
        if query:
            params['q'] = query

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'ok':
                return self._process_articles(data.get('articles', []), country)
            else:
                print(f"API error: {data.get('message', 'Unknown error')}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching articles: {e}")
            return []

    def fetch_everything(
        self,
        query: str,
        language: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        page_size: int = 100
    ) -> List[Dict]:
        """
        Search all articles with specific criteria.

        Args:
            query: Keywords or phrases to search for
            language: 2-letter ISO language code
            from_date: Start date for articles
            to_date: End date for articles
            page_size: Number of articles to fetch

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/everything"

        params = {
            'q': query,
            'apiKey': self.api_key,
            'pageSize': min(page_size, 100),
            'sortBy': 'publishedAt'
        }

        if language:
            params['language'] = language
        if from_date:
            params['from'] = from_date.isoformat()
        if to_date:
            params['to'] = to_date.isoformat()

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'ok':
                return self._process_articles(data.get('articles', []))
            else:
                print(f"API error: {data.get('message', 'Unknown error')}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching articles: {e}")
            return []

    def _process_articles(self, articles: List[Dict], country: Optional[str] = None) -> List[Dict]:
        """
        Process and normalize article data.

        Args:
            articles: Raw articles from API
            country: Country code to assign to articles

        Returns:
            Processed articles with additional metadata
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
            if article.get('publishedAt'):
                try:
                    published_at = datetime.fromisoformat(
                        article['publishedAt'].replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError):
                    published_at = datetime.utcnow()

            processed_article = {
                'source_id': article.get('source', {}).get('id'),
                'source_name': article.get('source', {}).get('name'),
                'title': article.get('title'),
                'author': article.get('author'),
                'url': article.get('url'),
                'url_hash': url_hash,
                'content': article.get('content'),
                'description': article.get('description'),
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country,
            }

            processed.append(processed_article)

        return processed

    @staticmethod
    def get_supported_countries() -> Dict[str, str]:
        """
        Get list of supported countries for NewsAPI.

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
    def get_supported_categories() -> List[str]:
        """Get list of supported categories."""
        return [
            'business',
            'entertainment',
            'general',
            'health',
            'science',
            'sports',
            'technology'
        ]
