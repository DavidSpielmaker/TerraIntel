"""NewsData.io article fetcher for international news coverage."""

import hashlib
import requests
from datetime import datetime
from typing import List, Dict, Optional
from .extractor import ArticleExtractor


class NewsDataFetcher:
    """Fetches articles from NewsData.io API (free tier: 200 requests/day = 2000 articles/day)."""

    def __init__(self, api_key: str, extract_content: bool = True):
        """
        Initialize NewsData.io fetcher.

        Args:
            api_key: NewsData.io API key
            extract_content: Whether to extract full article content from URLs (recommended for free tier)
        """
        self.api_key = api_key
        self.base_url = "https://newsdata.io/api/1/latest"
        # Always enable content extraction for free tier since full_content parameter may not be available
        self.extract_content = extract_content
        self.extractor = ArticleExtractor() if extract_content else None

    def fetch_by_country(
        self,
        country: str,
        language: Optional[str] = None,
        category: Optional[str] = None,
        query: Optional[str] = None,
        max_articles: int = 10,
        full_content: bool = True
    ) -> List[Dict]:
        """
        Fetch articles by country from NewsData.io.

        Args:
            country: 2-letter ISO country code (e.g., 'us', 'gb', 'de')
            language: Optional language filter (e.g., 'en', 'de', 'ja')
            category: Optional category filter (business, entertainment, environment, food, health,
                      politics, science, sports, technology, top, world)
            query: Optional keywords to search for
            max_articles: Maximum number of articles to fetch (free: max 10 per request, paid: max 50)
            full_content: Whether to request full article content from API

        Returns:
            List of article dictionaries
        """
        params = {
            'apikey': self.api_key,
            'country': country.lower(),
            'size': min(max_articles, 10),  # Free tier limit: 10 articles per request
        }

        # Note: full_content parameter may not be available on free tier
        # We'll use ArticleExtractor instead for full content extraction

        if language:
            params['language'] = language.lower()
        if category:
            params['category'] = category.lower()
        if query:
            params['q'] = query

        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'success':
                return self._process_articles(data.get('results', []), country)
            else:
                error_msg = data.get('results', {}).get('message', 'Unknown error')
                print(f"NewsData.io API error: {error_msg}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from NewsData.io: {e}")
            return []
        except Exception as e:
            print(f"Error processing NewsData.io data: {e}")
            return []

    def fetch_latest(
        self,
        query: Optional[str] = None,
        language: Optional[str] = None,
        country: Optional[str] = None,
        category: Optional[str] = None,
        max_articles: int = 10,
        full_content: bool = True
    ) -> List[Dict]:
        """
        Fetch latest articles with optional filters.

        Args:
            query: Keywords to search for
            language: Language filter (e.g., 'en', 'de', 'ja')
            country: Country filter (e.g., 'us', 'gb', 'de')
            category: Category filter
            max_articles: Maximum number of articles
            full_content: Whether to request full article content

        Returns:
            List of article dictionaries
        """
        params = {
            'apikey': self.api_key,
            'size': min(max_articles, 10),
        }

        # Note: full_content parameter may not be available on free tier

        if query:
            params['q'] = query
        if language:
            params['language'] = language.lower()
        if country:
            params['country'] = country.lower()
        if category:
            params['category'] = category.lower()

        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'success':
                return self._process_articles(data.get('results', []), country)
            else:
                error_msg = data.get('results', {}).get('message', 'Unknown error')
                print(f"NewsData.io API error: {error_msg}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from NewsData.io: {e}")
            return []
        except Exception as e:
            print(f"Error processing NewsData.io data: {e}")
            return []

    def _process_articles(
        self,
        articles: List[Dict],
        country: Optional[str] = None
    ) -> List[Dict]:
        """
        Process and normalize NewsData.io article data.

        Args:
            articles: Raw articles from NewsData.io API
            country: Country code to assign

        Returns:
            Processed articles with normalized fields
        """
        processed = []

        # Extract additional content from URLs if enabled (fallback for truncated API content)
        extracted_content = {}
        if self.extractor and articles:
            print(f"Extracting additional content from {len(articles)} NewsData.io articles...")
            urls = [a.get('link') for a in articles if a.get('link')]
            if urls:
                extracted_content = self.extractor.extract_batch(urls)
                print(f"Successfully extracted {len(extracted_content)} articles")

        for article in articles:
            # Skip articles without URL or title
            if not article.get('link') or not article.get('title'):
                continue

            url = article.get('link', '')

            # Generate URL hash for deduplication
            url_hash = hashlib.sha256(url.encode()).hexdigest()

            # Parse published date - NewsData.io uses 'pubDate' in ISO format
            published_at = None
            if article.get('pubDate'):
                try:
                    published_at = datetime.fromisoformat(
                        article['pubDate'].replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError):
                    published_at = datetime.utcnow()
            else:
                published_at = datetime.utcnow()

            # Get content - prefer API full_content, fallback to extracted content
            content = None
            description = None

            # NewsData.io provides 'content' field when full_content=1
            if article.get('content'):
                content = article['content']

            # Check if content is truncated or missing, use extracted content
            extracted = extracted_content.get(url)
            if extracted and extracted.get('text'):
                # If API content is missing or seems truncated (< 500 chars), use extracted
                if not content or len(content) < 500:
                    content = extracted['text']

            # Get description
            if article.get('description'):
                description = article['description']
            elif content:
                # Create description from content
                description = content[:500] + '...' if len(content) > 500 else content

            # Extract author - NewsData.io provides 'creator' field (can be a list)
            author = None
            if article.get('creator'):
                if isinstance(article['creator'], list):
                    author = ', '.join(article['creator'])
                else:
                    author = article['creator']

            # Fallback to extracted author
            if not author and extracted and extracted.get('authors'):
                author = extracted['authors']

            # Extract source information
            source_id = article.get('source_id', '')
            source_name = article.get('source_name', '')
            if not source_name and source_id:
                source_name = source_id.replace('-', ' ').title()

            # Get country from article if not provided
            if not country and article.get('country'):
                if isinstance(article['country'], list) and article['country']:
                    country = article['country'][0].lower()
                elif isinstance(article['country'], str):
                    country = article['country'].lower()

            # Get language
            detected_language = None
            if article.get('language'):
                detected_language = article['language'].lower()

            # Get image URL
            image_url = article.get('image_url')

            # Get AI tags and sentiment if available
            ai_tags = article.get('ai_tag', [])
            sentiment = article.get('sentiment')

            processed_article = {
                'source_id': source_id,
                'source_name': source_name,
                'title': article.get('title', ''),
                'author': author,
                'url': url,
                'url_hash': url_hash,
                'content': content,
                'description': description,
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country,
                'detected_language': detected_language,
                'image_url': image_url,
                'ai_tags': ai_tags,
                'sentiment': sentiment
            }

            processed.append(processed_article)

        return processed

    @staticmethod
    def get_supported_countries() -> Dict[str, str]:
        """
        Get list of supported countries for NewsData.io.

        Returns:
            Dictionary mapping country codes to country names
        """
        # NewsData.io supports 90+ countries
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
        """Get list of supported language codes."""
        return [
            'ar', 'bn', 'zh', 'nl', 'en', 'fr', 'de', 'el', 'he', 'hi',
            'it', 'ja', 'ko', 'no', 'pl', 'pt', 'ro', 'ru', 'es', 'sv', 'tr', 'uk'
        ]

    @staticmethod
    def get_supported_categories() -> List[str]:
        """Get list of supported categories."""
        return [
            'business', 'entertainment', 'environment', 'food', 'health',
            'politics', 'science', 'sports', 'technology', 'top', 'world'
        ]
