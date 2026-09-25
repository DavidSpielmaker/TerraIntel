"""GDELT article fetcher for international news coverage."""

import hashlib
import requests
from datetime import datetime
from typing import List, Dict, Optional
from urllib.parse import quote
from .extractor import ArticleExtractor


class GDELTFetcher:
    """Fetches articles from GDELT Project API."""

    def __init__(self, extract_content: bool = True):
        """
        Initialize GDELT fetcher.

        Args:
            extract_content: Whether to extract full article content from URLs
        """
        self.base_url = "https://api.gdeltproject.org/api/v2/doc/doc"
        self.extract_content = extract_content
        self.extractor = ArticleExtractor() if extract_content else None

    def fetch_by_country(
        self,
        country: str,
        timespan: str = "1day",
        max_records: int = 250,
        language: Optional[str] = None,
        city: Optional[str] = None,
        state: Optional[str] = None
    ) -> List[Dict]:
        """
        Fetch articles by country from GDELT.

        Args:
            country: 2-letter ISO country code (e.g., 'us', 'de', 'jp')
            timespan: Time range (e.g., '1day', '3days', '1week')
            max_records: Maximum number of articles to fetch (max 250 per GDELT)
            language: Optional language filter (e.g., 'english', 'german', 'japanese')
            city: Optional city filter (e.g., 'New York', 'Berlin')
            state: Optional state/region filter (e.g., 'NY', 'California')

        Returns:
            List of article dictionaries
        """
        # GDELT uses various formats - some use 2-letter codes, others use full names
        country_name_map = {
            'us': 'US',  # GDELT uses "US" not "United States"
            'gb': 'United Kingdom',
            'de': 'Germany',
            'fr': 'France',
            'jp': 'Japan',
            'cn': 'China',
            'ca': 'Canada',
            'au': 'Australia',
            'in': 'India',
            'br': 'Brazil',
            'mx': 'Mexico',
            'it': 'Italy',
            'es': 'Spain',
            'ru': 'Russia',
            'kr': 'South Korea',
            'nl': 'Netherlands',
            'se': 'Sweden',
            'no': 'Norway',
            'dk': 'Denmark',
            'fi': 'Finland',
            'pl': 'Poland',
            'tr': 'Turkey',
            'za': 'South Africa',
            'ar': 'Argentina',
            'at': 'Austria',
            'be': 'Belgium',
            'ch': 'Switzerland',
            'cz': 'Czech Republic',
            'eg': 'Egypt',
            'gr': 'Greece',
            'hu': 'Hungary',
            'id': 'Indonesia',
            'ie': 'Ireland',
            'il': 'Israel',
            'my': 'Malaysia',
            'ng': 'Nigeria',
            'nz': 'New Zealand',
            'ph': 'Philippines',
            'pt': 'Portugal',
            'ro': 'Romania',
            'sa': 'Saudi Arabia',
            'sg': 'Singapore',
            'th': 'Thailand',
            'ua': 'Ukraine',
            'ae': 'United Arab Emirates',
            've': 'Venezuela',
            'vn': 'Vietnam'
        }

        country_name = country_name_map.get(country.lower(), country.upper())

        # Build query for country-specific news
        # GDELT uses "sourcecountry:" for filtering
        query = f'sourcecountry:{country_name}'

        # Add city filter if specified
        if city:
            query += f' "{city}"'

        # Add state filter if specified
        if state:
            query += f' "{state}"'

        # Add language filter if specified
        if language:
            query += f" sourcelang:{language}"

        params = {
            'query': query,
            'mode': 'artlist',
            'maxrecords': min(max_records, 250),  # GDELT max is 250
            'timespan': timespan,
            'format': 'json',
            'sort': 'datedesc'  # Most recent first
        }

        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()

            # Check if response is actually JSON
            content_type = response.headers.get('Content-Type', '')
            if 'json' not in content_type.lower():
                print(f"GDELT returned non-JSON response for {country.upper()}: {content_type}")
                print(f"Response preview: {response.text[:200]}")
                return []

            data = response.json()

            if 'articles' in data:
                return self._process_articles(data['articles'], country)
            else:
                print(f"No articles found in GDELT response for {country.upper()}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from GDELT: {e}")
            return []
        except Exception as e:
            print(f"Error processing GDELT data: {e}")
            return []

    def fetch_by_query(
        self,
        query: str,
        country: Optional[str] = None,
        timespan: str = "1day",
        max_records: int = 250
    ) -> List[Dict]:
        """
        Fetch articles by search query.

        Args:
            query: Search terms
            country: Optional country filter
            timespan: Time range
            max_records: Maximum number of articles

        Returns:
            List of article dictionaries
        """
        # Build query
        search_query = f'"{query}"'

        if country:
            search_query += f" sourcecountry:{country.upper()}"

        params = {
            'query': search_query,
            'mode': 'artlist',
            'maxrecords': min(max_records, 250),
            'timespan': timespan,
            'format': 'json',
            'sort': 'datedesc'
        }

        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            if 'articles' in data:
                return self._process_articles(data['articles'], country)
            else:
                return []

        except requests.exceptions.RequestException as e:
            print(f"Network error fetching from GDELT: {e}")
            return []
        except Exception as e:
            print(f"Error processing GDELT data: {e}")
            return []

    def search_by_keyword(
        self,
        keyword: str,
        country: Optional[str] = None,
        max_results: int = 100
    ) -> List[Dict]:
        """
        Search for articles by keyword (convenience method).

        Args:
            keyword: Keyword to search for
            country: Optional country filter
            max_results: Maximum number of results

        Returns:
            List of article dictionaries
        """
        return self.fetch_by_query(
            query=keyword,
            country=country,
            timespan='7day',  # Search last 7 days
            max_records=max_results
        )

    def _process_articles(
        self,
        articles: List[Dict],
        country: Optional[str] = None
    ) -> List[Dict]:
        """
        Process and normalize GDELT article data.

        Args:
            articles: Raw articles from GDELT API
            country: Country code to assign

        Returns:
            Processed articles with normalized fields
        """
        processed = []

        # Extract content from URLs if enabled
        extracted_content = {}
        if self.extractor and articles:
            print(f"Extracting content from {len(articles)} articles...")
            urls = [a.get('url') for a in articles if a.get('url')]
            extracted_content = self.extractor.extract_batch(urls[:50])  # Limit to first 50 for performance
            print(f"Successfully extracted {len(extracted_content)} articles")

        for article in articles:
            # Skip articles without URL or title
            if not article.get('url') or not article.get('title'):
                continue

            # Generate URL hash for deduplication
            url_hash = hashlib.sha256(article['url'].encode()).hexdigest()

            # Parse date - GDELT uses 'seendate' in YYYYMMDDHHMMSS format
            published_at = None
            if article.get('seendate'):
                try:
                    # Convert GDELT date format: 20250106120000 -> datetime
                    date_str = str(article['seendate'])
                    published_at = datetime.strptime(date_str, '%Y%m%d%H%M%S')
                except (ValueError, AttributeError):
                    published_at = datetime.utcnow()
            else:
                published_at = datetime.utcnow()

            # Extract language - GDELT uses 'language' field
            detected_language = None
            if article.get('language'):
                # GDELT uses full language names, convert to ISO codes
                lang_map = {
                    'English': 'en',
                    'German': 'de',
                    'Japanese': 'ja',
                    'French': 'fr',
                    'Spanish': 'es',
                    'Chinese': 'zh',
                    'Russian': 'ru',
                    'Arabic': 'ar',
                    'Portuguese': 'pt',
                    'Italian': 'it',
                    'Dutch': 'nl',
                    'Korean': 'ko',
                    'Hindi': 'hi',
                    'Turkish': 'tr',
                    'Polish': 'pl',
                    'Swedish': 'sv',
                    'Norwegian': 'no',
                    'Danish': 'da',
                    'Finnish': 'fi'
                }
                detected_language = lang_map.get(article['language'], 'en')

            # Extract source country if not provided
            if not country and article.get('sourcecountry'):
                country = article['sourcecountry'].lower()

            # Get extracted content if available
            url = article.get('url', '')
            extracted = extracted_content.get(url)

            # Use extracted data if available, otherwise use GDELT data
            title = extracted.get('title') if extracted else article.get('title', '')
            content = extracted.get('text') if extracted else None
            description = content[:500] if content else article.get('title', '')
            author = extracted.get('authors') if extracted else None

            # Update published date from extracted if available
            if extracted and extracted.get('publish_date'):
                published_at = extracted['publish_date']

            processed_article = {
                'source_id': article.get('domain', ''),
                'source_name': article.get('domain', '').replace('www.', '').split('.')[0].title(),
                'title': title,
                'author': author,
                'url': url,
                'url_hash': url_hash,
                'content': content,
                'description': description,
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country,
                'detected_language': detected_language,
            }

            processed.append(processed_article)

        return processed

    @staticmethod
    def get_supported_countries() -> Dict[str, str]:
        """
        Get list of countries with good GDELT coverage.

        Returns:
            Dictionary mapping country codes to country names
        """
        # GDELT covers virtually all countries, but these have the most sources
        return {
            'us': 'United States',
            'gb': 'United Kingdom',
            'ca': 'Canada',
            'au': 'Australia',
            'de': 'Germany',
            'fr': 'France',
            'es': 'Spain',
            'it': 'Italy',
            'nl': 'Netherlands',
            'be': 'Belgium',
            'ch': 'Switzerland',
            'at': 'Austria',
            'se': 'Sweden',
            'no': 'Norway',
            'dk': 'Denmark',
            'fi': 'Finland',
            'pl': 'Poland',
            'cz': 'Czech Republic',
            'ru': 'Russia',
            'ua': 'Ukraine',
            'tr': 'Turkey',
            'jp': 'Japan',
            'cn': 'China',
            'kr': 'South Korea',
            'in': 'India',
            'id': 'Indonesia',
            'th': 'Thailand',
            'sg': 'Singapore',
            'my': 'Malaysia',
            'ph': 'Philippines',
            'vn': 'Vietnam',
            'br': 'Brazil',
            'ar': 'Argentina',
            'mx': 'Mexico',
            'cl': 'Chile',
            'co': 'Colombia',
            'za': 'South Africa',
            'ng': 'Nigeria',
            'eg': 'Egypt',
            'il': 'Israel',
            'sa': 'Saudi Arabia',
            'ae': 'United Arab Emirates',
            'nz': 'New Zealand',
            'ie': 'Ireland',
            'pt': 'Portugal',
            'gr': 'Greece'
        }

    @staticmethod
    def get_supported_languages() -> List[str]:
        """Get list of supported language filters."""
        return [
            'english', 'german', 'french', 'spanish', 'italian', 'portuguese',
            'dutch', 'russian', 'chinese', 'japanese', 'korean', 'arabic',
            'turkish', 'polish', 'swedish', 'norwegian', 'danish', 'finnish',
            'czech', 'greek', 'hebrew', 'hindi', 'indonesian', 'thai', 'vietnamese'
        ]
