"""Article fetcher from The Guardian Open Platform API."""

import hashlib
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional


class GuardianFetcher:
    """Fetches articles from The Guardian API (content back to 1999)."""

    def __init__(self, api_key: str):
        """
        Initialize Guardian fetcher.

        Args:
            api_key: Guardian Open Platform API key (free tier: 5,000 calls/day)
        """
        self.api_key = api_key
        self.base_url = "https://content.guardianapis.com"

    def fetch_articles(
        self,
        query: Optional[str] = None,
        section: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        page_size: int = 50,
        page: int = 1,
        order_by: str = 'newest',
        show_fields: str = 'all'
    ) -> List[Dict]:
        """
        Search for articles using Guardian API.

        Args:
            query: Search query (keywords, phrases)
            section: Filter by section (e.g., 'world', 'technology', 'politics')
            from_date: Start date for articles
            to_date: End date for articles
            page_size: Number of results per page (max 50)
            page: Page number for pagination
            order_by: Sort order ('newest', 'oldest', 'relevance')
            show_fields: Fields to return (default: 'all' for full content)

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/search"

        params = {
            'api-key': self.api_key,
            'page-size': min(page_size, 50),
            'page': page,
            'order-by': order_by,
            'show-fields': show_fields
        }

        if query:
            params['q'] = query
        if section:
            params['section'] = section
        if from_date:
            params['from-date'] = from_date.strftime('%Y-%m-%d')
        if to_date:
            params['to-date'] = to_date.strftime('%Y-%m-%d')

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('response', {}).get('status') == 'ok':
                results = data['response'].get('results', [])
                return self._process_articles(results)
            else:
                print(f"Guardian API error: {data.get('message', 'Unknown error')}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from Guardian: {e}")
            return []

    def fetch_by_section(
        self,
        section: str,
        from_date: Optional[datetime] = None,
        page_size: int = 50
    ) -> List[Dict]:
        """
        Fetch articles from a specific section.

        Args:
            section: Section name (e.g., 'world', 'politics', 'technology')
            from_date: Start date for articles
            page_size: Number of results

        Returns:
            List of article dictionaries
        """
        return self.fetch_articles(
            section=section,
            from_date=from_date,
            page_size=page_size
        )

    def fetch_by_tags(
        self,
        tags: str,
        from_date: Optional[datetime] = None,
        page_size: int = 50
    ) -> List[Dict]:
        """
        Fetch articles by tags.

        Args:
            tags: Comma-separated tag IDs
            from_date: Start date for articles
            page_size: Number of results

        Returns:
            List of article dictionaries
        """
        endpoint = f"{self.base_url}/search"

        params = {
            'api-key': self.api_key,
            'tag': tags,
            'page-size': min(page_size, 50),
            'order-by': 'newest',
            'show-fields': 'all'
        }

        if from_date:
            params['from-date'] = from_date.strftime('%Y-%m-%d')

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('response', {}).get('status') == 'ok':
                results = data['response'].get('results', [])
                return self._process_articles(results)
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from Guardian: {e}")
            return []

    def search_articles(
        self,
        query: str,
        from_date: Optional[datetime] = None,
        page_size: int = 50
    ) -> List[Dict]:
        """
        Search articles by keyword (convenience method).

        Args:
            query: Search keyword/phrase
            from_date: Start date for search
            page_size: Number of results

        Returns:
            List of article dictionaries
        """
        return self.fetch_articles(
            query=query,
            from_date=from_date,
            page_size=page_size,
            order_by='relevance'
        )

    def get_sections(self) -> List[Dict]:
        """
        Get available sections.

        Returns:
            List of section dictionaries
        """
        endpoint = f"{self.base_url}/sections"

        params = {
            'api-key': self.api_key
        }

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('response', {}).get('status') == 'ok':
                return data['response'].get('results', [])
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Error fetching sections from Guardian: {e}")
            return []

    def get_tags(
        self,
        tag_type: Optional[str] = None,
        page_size: int = 50
    ) -> List[Dict]:
        """
        Get available tags.

        Args:
            tag_type: Filter by tag type (e.g., 'keyword', 'contributor', 'tone')
            page_size: Number of results

        Returns:
            List of tag dictionaries
        """
        endpoint = f"{self.base_url}/tags"

        params = {
            'api-key': self.api_key,
            'page-size': min(page_size, 50)
        }

        if tag_type:
            params['type'] = tag_type

        try:
            response = requests.get(endpoint, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if data.get('response', {}).get('status') == 'ok':
                return data['response'].get('results', [])
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Error fetching tags from Guardian: {e}")
            return []

    def _process_articles(self, articles: List[Dict]) -> List[Dict]:
        """
        Process and normalize Guardian article data.

        Args:
            articles: Raw articles from Guardian API

        Returns:
            Processed articles with normalized fields
        """
        processed = []

        for article in articles:
            # Skip articles without URL or title
            if not article.get('webUrl') or not article.get('webTitle'):
                continue

            # Generate URL hash for deduplication
            url = article.get('webUrl')
            url_hash = hashlib.sha256(url.encode()).hexdigest()

            # Parse published date
            published_at = None
            if article.get('webPublicationDate'):
                try:
                    published_at = datetime.fromisoformat(
                        article['webPublicationDate'].replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError):
                    published_at = datetime.utcnow()

            # Extract fields if available
            fields = article.get('fields', {})

            # Extract section and tags
            section = article.get('sectionName', '')
            tags = [tag.get('webTitle', '') for tag in article.get('tags', [])]

            # Determine country (Guardian is primarily UK but covers international news)
            # Use section to infer country focus
            country = 'gb'  # Default to UK
            section_id = article.get('sectionId', '').lower()
            if 'us' in section_id or 'us-news' in section_id:
                country = 'us'
            elif 'australia' in section_id:
                country = 'au'

            processed_article = {
                'source_id': 'theguardian',
                'source_name': 'The Guardian',
                'title': article.get('webTitle'),
                'author': fields.get('byline'),
                'url': url,
                'url_hash': url_hash,
                'content': fields.get('bodyText'),  # Full article text
                'description': fields.get('standfirst') or fields.get('trailText'),
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country,
                'detected_language': 'en',  # Guardian is English-language
                'category': section
            }

            processed.append(processed_article)

        return processed

    @staticmethod
    def get_common_sections() -> List[str]:
        """
        Get list of common Guardian sections.

        Returns:
            List of section identifiers
        """
        return [
            'world',
            'politics',
            'business',
            'technology',
            'environment',
            'science',
            'money',
            'sport',
            'culture',
            'lifeandstyle',
            'education',
            'media',
            'society',
            'law',
            'uk-news',
            'us-news',
            'australia-news',
            'global-development',
            'cities'
        ]

    @staticmethod
    def get_common_tags() -> Dict[str, str]:
        """
        Get common Guardian tags by topic.

        Returns:
            Dictionary mapping topic names to tag IDs
        """
        return {
            'cybersecurity': 'technology/cybersecurity',
            'climate-change': 'environment/climate-change',
            'artificial-intelligence': 'technology/artificialintelligenceai',
            'coronavirus': 'world/coronavirus-outbreak',
            'ukraine': 'world/ukraine',
            'china': 'world/china',
            'russia': 'world/russia',
            'middle-east': 'world/middleeast',
            'elections': 'politics/elections',
            'economy': 'business/economics',
            'energy': 'business/energy',
            'defense': 'world/defence',
            'nato': 'world/nato',
        }
