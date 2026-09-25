"""Enhanced article content extraction with multiple fallback strategies."""

from newspaper import Article
from typing import Dict, Optional, List
import logging
import requests
from bs4 import BeautifulSoup
from readability import Document
import time
from concurrent.futures import ThreadPoolExecutor, as_completed


class ArticleExtractor:
    """Extracts full article content from URLs with multiple fallback strategies."""

    def __init__(self, max_workers: int = 10):
        """Initialize the article extractor.

        Args:
            max_workers: Maximum number of concurrent extraction threads
        """
        # Suppress verbose logging
        logging.getLogger('newspaper').setLevel(logging.WARNING)
        logging.getLogger('readability').setLevel(logging.WARNING)

        # Configure user agent for better success rates
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        }

        # Success/failure tracking for statistics
        self.stats = {
            'newspaper4k_success': 0,
            'readability_success': 0,
            'beautifulsoup_success': 0,
            'total_attempts': 0,
            'total_failures': 0
        }

        # Thread pool configuration
        self.max_workers = max_workers

        # Create a session for connection pooling
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def extract(self, url: str, language: str = 'en') -> Optional[Dict[str, str]]:
        """
        Extract article content from URL using multiple strategies.

        Tries the following extraction methods in order:
        1. Newspaper4k (best for news articles)
        2. Readability (good for general articles)
        3. BeautifulSoup (fallback with heuristics)

        Args:
            url: Article URL
            language: Article language (2-letter code)

        Returns:
            Dictionary with extracted content or None if all methods fail
        """
        self.stats['total_attempts'] += 1

        # Strategy 1: Try newspaper4k first (upgraded from newspaper3k)
        result = self._extract_with_newspaper(url, language)
        if result:
            self.stats['newspaper4k_success'] += 1
            return result

        # Strategy 2: Try readability
        result = self._extract_with_readability(url)
        if result:
            self.stats['readability_success'] += 1
            return result

        # Strategy 3: Fallback to BeautifulSoup with heuristics
        result = self._extract_with_beautifulsoup(url)
        if result:
            self.stats['beautifulsoup_success'] += 1
            return result

        self.stats['total_failures'] += 1
        return None

    def _extract_with_newspaper(self, url: str, language: str = 'en') -> Optional[Dict[str, str]]:
        """Extract using newspaper4k library."""
        try:
            article = Article(url, language=language)
            article.download()
            article.parse()

            extracted = {
                'title': article.title or '',
                'text': article.text or '',
                'authors': ', '.join(article.authors) if article.authors else None,
                'publish_date': article.publish_date,
                'top_image': article.top_image,
                'summary': None,
                'method': 'newspaper4k'
            }

            if extracted['text'] and len(extracted['text']) > 100:
                return extracted

        except Exception:
            pass

        return None

    def _extract_with_readability(self, url: str) -> Optional[Dict[str, str]]:
        """Extract using readability-lxml library."""
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            doc = Document(response.text)

            # Use BeautifulSoup to extract clean text from HTML
            soup = BeautifulSoup(doc.summary(), 'lxml')
            text = soup.get_text(separator='\n', strip=True)

            if text and len(text) > 100:
                return {
                    'title': doc.title() or '',
                    'text': text,
                    'authors': None,
                    'publish_date': None,
                    'top_image': None,
                    'summary': None,
                    'method': 'readability'
                }

        except Exception:
            pass

        return None

    def _extract_with_beautifulsoup(self, url: str) -> Optional[Dict[str, str]]:
        """Extract using BeautifulSoup with content detection heuristics."""
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'lxml')

            # Try to find title
            title = ''
            if soup.find('h1'):
                title = soup.find('h1').get_text(strip=True)
            elif soup.find('title'):
                title = soup.find('title').get_text(strip=True)

            # Try common article content containers
            content_candidates = [
                soup.find('article'),
                soup.find('div', class_=lambda x: x and 'content' in x.lower()),
                soup.find('div', class_=lambda x: x and 'article' in x.lower()),
                soup.find('div', class_=lambda x: x and 'post' in x.lower()),
                soup.find('main'),
            ]

            # Find the container with the most text
            best_content = None
            max_length = 0

            for candidate in content_candidates:
                if candidate:
                    text = candidate.get_text(separator='\n', strip=True)
                    if len(text) > max_length:
                        max_length = len(text)
                        best_content = text

            # If we found meaningful content
            if best_content and len(best_content) > 100:
                # Try to extract publish date
                publish_date = None
                date_meta = soup.find('meta', property='article:published_time') or \
                           soup.find('meta', {'name': 'publish_date'}) or \
                           soup.find('time')

                # Try to extract author
                authors = None
                author_meta = soup.find('meta', {'name': 'author'}) or \
                            soup.find('meta', property='article:author') or \
                            soup.find('span', class_=lambda x: x and 'author' in x.lower())

                if author_meta:
                    authors = author_meta.get('content') or author_meta.get_text(strip=True)

                return {
                    'title': title,
                    'text': best_content,
                    'authors': authors,
                    'publish_date': publish_date,
                    'top_image': None,
                    'summary': None,
                    'method': 'beautifulsoup'
                }

        except Exception:
            pass

        return None

    def extract_batch(
        self,
        urls: List[str],
        language: str = 'en',
        max_articles: Optional[int] = None,
        delay: float = 0.0
    ) -> Dict[str, Dict[str, str]]:
        """
        Extract content from multiple URLs in parallel.

        Args:
            urls: List of article URLs
            language: Article language
            max_articles: Maximum number of articles to extract (None = all)
            delay: Delay between requests in seconds (deprecated, kept for compatibility)

        Returns:
            Dictionary mapping URLs to extracted content
        """
        results = {}

        # Limit URLs if max_articles is specified
        urls_to_process = urls[:max_articles] if max_articles else urls

        # Extract articles in parallel using ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all extraction tasks
            future_to_url = {
                executor.submit(self.extract, url, language): url
                for url in urls_to_process
            }

            # Collect results as they complete
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    content = future.result()
                    if content:
                        results[url] = content
                except Exception as e:
                    logging.debug(f"Failed to extract {url}: {e}")
                    continue

        return results

    def get_stats(self) -> Dict[str, int]:
        """
        Get extraction statistics.

        Returns:
            Dictionary with extraction success rates by method
        """
        success_rate = 0
        if self.stats['total_attempts'] > 0:
            success_rate = round(
                (self.stats['total_attempts'] - self.stats['total_failures'])
                / self.stats['total_attempts'] * 100,
                1
            )

        return {
            **self.stats,
            'success_rate_percent': success_rate
        }
