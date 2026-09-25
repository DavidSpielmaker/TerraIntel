"""RSS feed aggregator for international news sources."""

import hashlib
import feedparser
from datetime import datetime
from typing import List, Dict, Optional
from time import mktime
import ssl
from .extractor import ArticleExtractor


class RSSFetcher:
    """Fetches articles from RSS feeds (unlimited and free)."""

    def __init__(self, extract_content: bool = True):
        """
        Initialize RSS fetcher.

        Args:
            extract_content: Whether to extract full article content from URLs
        """
        # Configure feedparser settings
        feedparser.SANITIZE_HTML = True

        # Disable SSL verification for public RSS feeds to avoid certificate issues
        # This is safe for public news feeds
        if hasattr(ssl, '_create_unverified_context'):
            ssl._create_default_https_context = ssl._create_unverified_context

        # Initialize article content extractor
        self.extract_content = extract_content
        self.extractor = ArticleExtractor() if extract_content else None

    def fetch_from_feed(
        self,
        feed_url: str,
        country: Optional[str] = None,
        max_articles: int = 50
    ) -> List[Dict]:
        """
        Fetch articles from a single RSS feed.

        Args:
            feed_url: URL of the RSS/Atom feed
            country: Country code to assign to articles
            max_articles: Maximum number of articles to fetch

        Returns:
            List of article dictionaries
        """
        try:
            # Parse the feed
            feed = feedparser.parse(feed_url)

            if feed.bozo and feed.bozo_exception:
                print(f"RSS parsing warning for {feed_url}: {feed.bozo_exception}")

            # Get entries (articles)
            entries = feed.entries[:max_articles]

            # Process articles
            return self._process_entries(entries, country, feed_url)

        except Exception as e:
            print(f"Error fetching RSS feed {feed_url}: {e}")
            return []

    def fetch_from_feeds(
        self,
        feed_urls: List[str],
        country: Optional[str] = None,
        max_articles_per_feed: int = 20
    ) -> List[Dict]:
        """
        Fetch articles from multiple RSS feeds.

        Args:
            feed_urls: List of RSS/Atom feed URLs
            country: Country code to assign to articles
            max_articles_per_feed: Max articles to fetch per feed

        Returns:
            Combined list of article dictionaries
        """
        all_articles = []

        for feed_url in feed_urls:
            articles = self.fetch_from_feed(feed_url, country, max_articles_per_feed)
            all_articles.extend(articles)

        return all_articles

    def _process_entries(
        self,
        entries: List,
        country: Optional[str],
        feed_url: str
    ) -> List[Dict]:
        """
        Process and normalize RSS feed entries.

        Args:
            entries: Feed entries from feedparser
            country: Country code to assign
            feed_url: Source feed URL

        Returns:
            Processed articles with normalized fields
        """
        processed = []

        # Extract full content from URLs if enabled
        extracted_content = {}
        if self.extractor and entries:
            print(f"Extracting full content from {len(entries)} RSS articles...")
            urls = [e.get('link') or e.get('id') for e in entries if e.get('link') or e.get('id')]
            if urls:
                extracted_content = self.extractor.extract_batch(urls)
                print(f"Successfully extracted {len(extracted_content)} articles from RSS feed")

        for entry in entries:
            # Skip entries without URL or title
            url = entry.get('link') or entry.get('id')
            title = entry.get('title')

            if not url or not title:
                continue

            # Generate URL hash for deduplication
            url_hash = hashlib.sha256(url.encode()).hexdigest()

            # Parse published date
            published_at = None
            if hasattr(entry, 'published_parsed') and entry.published_parsed:
                published_at = datetime.fromtimestamp(mktime(entry.published_parsed))
            elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                published_at = datetime.fromtimestamp(mktime(entry.updated_parsed))
            else:
                published_at = datetime.utcnow()

            # Get extracted content if available
            extracted = extracted_content.get(url)

            # Extract content/description - prefer extracted content over RSS content
            content = None
            description = None
            author = None

            if extracted:
                # Use extracted full article content (highest priority)
                content = extracted.get('text')
                # Use extracted title if RSS title is generic
                if extracted.get('title') and len(extracted.get('title', '')) > len(title):
                    title = extracted['title']
                # Use extracted author
                if extracted.get('authors'):
                    author = extracted['authors']
                # Update published date from extracted if available
                if extracted.get('publish_date'):
                    published_at = extracted['publish_date']
                # Create description from first 500 chars of content
                if content:
                    description = content[:500] + '...' if len(content) > 500 else content
            else:
                # Fallback to RSS feed content
                if hasattr(entry, 'content') and entry.content:
                    # Some feeds provide full content
                    content = entry.content[0].get('value', '') if entry.content else None

                # Get description from RSS
                if hasattr(entry, 'summary'):
                    description = entry.summary
                elif hasattr(entry, 'description'):
                    description = entry.description

                # If we have no description but have content, create one
                if not description and content:
                    # Strip HTML tags for description
                    from bs4 import BeautifulSoup
                    clean_content = BeautifulSoup(content, 'html.parser').get_text()
                    description = clean_content[:500] + '...' if len(clean_content) > 500 else clean_content

            # Extract author from RSS if not already extracted
            if not author:
                if hasattr(entry, 'author'):
                    author = entry.author
                elif hasattr(entry, 'authors') and entry.authors:
                    author = ', '.join([a.get('name', '') for a in entry.authors])

            # Extract source name from feed_url
            source_name = self._extract_source_name(feed_url)

            # Extract tags/categories
            tags = []
            if hasattr(entry, 'tags'):
                tags = [tag.get('term', '') for tag in entry.tags]

            processed_article = {
                'source_id': source_name.lower().replace(' ', ''),
                'source_name': source_name,
                'title': title,
                'author': author,
                'url': url,
                'url_hash': url_hash,
                'content': content,
                'description': description,
                'published_at': published_at,
                'fetched_at': datetime.utcnow(),
                'country': country
            }

            processed.append(processed_article)

        return processed

    def _extract_source_name(self, feed_url: str) -> str:
        """
        Extract a readable source name from feed URL.

        Args:
            feed_url: RSS feed URL

        Returns:
            Source name
        """
        # Try to extract domain name
        try:
            from urllib.parse import urlparse
            domain = urlparse(feed_url).netloc
            # Remove www. and .com/.org etc
            name = domain.replace('www.', '').split('.')[0]
            return name.title()
        except Exception:
            return 'RSS Feed'

    @staticmethod
    def get_major_news_feeds() -> Dict[str, List[Dict]]:
        """
        Get curated list of major international news RSS feeds.

        Returns:
            Dictionary mapping countries to lists of feed dictionaries
        """
        return {
            'international': [
                {'name': 'BBC World News', 'url': 'http://feeds.bbci.co.uk/news/world/rss.xml', 'country': 'gb'},
                {'name': 'Reuters World', 'url': 'http://feeds.reuters.com/reuters/topNews', 'country': 'us'},
                {'name': 'Al Jazeera', 'url': 'http://www.aljazeera.com/xml/rss/all.xml', 'country': 'qa'},
                {'name': 'France 24', 'url': 'http://www.france24.com/en/rss', 'country': 'fr'},
                {'name': 'Deutsche Welle', 'url': 'http://rss.dw.com/rdf/rss-en-all', 'country': 'de'},
                {'name': 'ABC News', 'url': 'http://feeds.abcnews.com/abcnews/topstories', 'country': 'us'},
            ],
            'us': [
                {'name': 'CNN Top Stories', 'url': 'http://rss.cnn.com/rss/cnn_topstories.rss', 'country': 'us'},
                {'name': 'CNN World', 'url': 'http://rss.cnn.com/rss/cnn_world.rss', 'country': 'us'},
                {'name': 'ABC News', 'url': 'http://feeds.abcnews.com/abcnews/topstories', 'country': 'us'},
                {'name': 'CBS News', 'url': 'http://www.cbsnews.com/latest/rss/main', 'country': 'us'},
                {'name': 'Fox News', 'url': 'http://feeds.foxnews.com/foxnews/latest', 'country': 'us'},
            ],
            'gb': [
                {'name': 'BBC News', 'url': 'http://feeds.bbci.co.uk/news/rss.xml', 'country': 'gb'},
                {'name': 'The Guardian', 'url': 'https://www.theguardian.com/world/rss', 'country': 'gb'},
                {'name': 'Financial Times', 'url': 'https://www.ft.com/?format=rss', 'country': 'gb'},
                {'name': 'The Independent', 'url': 'https://www.independent.co.uk/news/world/rss', 'country': 'gb'},
            ],
            'de': [
                {'name': 'Deutsche Welle', 'url': 'https://rss.dw.com/rdf/rss-en-all', 'country': 'de'},
                {'name': 'Der Spiegel', 'url': 'https://www.spiegel.de/international/index.rss', 'country': 'de'},
            ],
            'fr': [
                {'name': 'France 24', 'url': 'https://www.france24.com/en/rss', 'country': 'fr'},
                {'name': 'Le Monde', 'url': 'https://www.lemonde.fr/rss/une.xml', 'country': 'fr'},
            ],
            'jp': [
                {'name': 'Japan Times', 'url': 'https://www.japantimes.co.jp/feed/', 'country': 'jp'},
                {'name': 'NHK World', 'url': 'https://www3.nhk.or.jp/rss/news/cat0.xml', 'country': 'jp'},
            ],
            'cn': [
                {'name': 'China Daily', 'url': 'http://www.chinadaily.com.cn/rss/world_rss.xml', 'country': 'cn'},
                {'name': 'South China Morning Post', 'url': 'https://www.scmp.com/rss/91/feed', 'country': 'cn'},
            ],
            'in': [
                {'name': 'Times of India', 'url': 'https://timesofindia.indiatimes.com/rssfeedstopstories.cms', 'country': 'in'},
                {'name': 'The Hindu', 'url': 'https://www.thehindu.com/news/international/feeder/default.rss', 'country': 'in'},
            ],
            'au': [
                {'name': 'ABC News Australia', 'url': 'https://www.abc.net.au/news/feed/51120/rss.xml', 'country': 'au'},
                {'name': 'The Sydney Morning Herald', 'url': 'https://www.smh.com.au/rss/feed.xml', 'country': 'au'},
            ],
            'br': [
                {'name': 'Folha de S.Paulo', 'url': 'https://www1.folha.uol.com.br/rss/mundo.xml', 'country': 'br'},
            ],
            'ru': [
                {'name': 'RT News', 'url': 'https://www.rt.com/rss/', 'country': 'ru'},
                {'name': 'TASS', 'url': 'https://tass.com/rss/v2.xml', 'country': 'ru'},
            ],
            'ae': [
                {'name': 'Al Jazeera', 'url': 'https://www.aljazeera.com/xml/rss/all.xml', 'country': 'qa'},
                {'name': 'Middle East Eye', 'url': 'https://www.middleeasteye.net/rss', 'country': 'gb'},
            ],
        }

    @staticmethod
    def get_topic_specific_feeds() -> Dict[str, List[Dict]]:
        """
        Get RSS feeds organized by topic.

        Returns:
            Dictionary mapping topics to lists of feed dictionaries
        """
        return {
            'technology': [
                {'name': 'TechCrunch', 'url': 'https://techcrunch.com/feed/', 'country': 'us'},
                {'name': 'Ars Technica', 'url': 'http://feeds.arstechnica.com/arstechnica/index', 'country': 'us'},
                {'name': 'The Verge', 'url': 'https://www.theverge.com/rss/index.xml', 'country': 'us'},
                {'name': 'Wired', 'url': 'https://www.wired.com/feed/rss', 'country': 'us'},
            ],
            'security': [
                {'name': 'Krebs on Security', 'url': 'https://krebsonsecurity.com/feed/', 'country': 'us'},
                {'name': 'Schneier on Security', 'url': 'https://www.schneier.com/feed/atom/', 'country': 'us'},
                {'name': 'The Hacker News', 'url': 'https://feeds.feedburner.com/TheHackersNews', 'country': 'us'},
            ],
            'business': [
                {'name': 'Bloomberg', 'url': 'https://www.bloomberg.com/feed/podcast/etf-report', 'country': 'us'},
                {'name': 'Financial Times', 'url': 'https://www.ft.com/?format=rss', 'country': 'gb'},
                {'name': 'The Economist', 'url': 'https://www.economist.com/international/rss.xml', 'country': 'gb'},
            ],
            'science': [
                {'name': 'Nature News', 'url': 'https://www.nature.com/nature.rss', 'country': 'gb'},
                {'name': 'Science Daily', 'url': 'https://www.sciencedaily.com/rss/all.xml', 'country': 'us'},
                {'name': 'Scientific American', 'url': 'http://rss.sciam.com/ScientificAmerican-Global', 'country': 'us'},
            ],
            'environment': [
                {'name': 'Climate Home News', 'url': 'https://www.climatechangenews.com/feed/', 'country': 'gb'},
                {'name': 'Environmental News Network', 'url': 'https://www.enn.com/rss', 'country': 'us'},
            ],
        }
