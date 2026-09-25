"""Automatic article fetching and database cleanup management."""

import os
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from .database import DatabaseManager, Article, SentimentAnalysis, EntityMention, Translation, Summary
from .config import Config


class AutoManager:
    """Manages automatic article fetching and database cleanup."""

    # API limits per source
    API_LIMITS = {
        'newsapi': 100,      # NewsAPI free tier: 100 requests/day
        'mediastack': 100,   # Mediastack free tier: 100 requests/month
        'guardian': 500,     # Guardian: 500 requests/day (tier 1)
        'gdelt': 1000,       # GDELT: No hard limit, but be respectful
    }

    def __init__(self, db_path: str = 'terraintel.db'):
        """
        Initialize the auto manager.

        Args:
            db_path: Path to database file
        """
        self.db_path = db_path
        self.db = DatabaseManager(db_path)
        self.session = self.db.get_session()
        self.config = Config(self.session)

    def get_database_size_mb(self) -> float:
        """
        Get current database size in megabytes.

        Returns:
            Database size in MB
        """
        if os.path.exists(self.db_path):
            size_bytes = os.path.getsize(self.db_path)
            return size_bytes / (1024 * 1024)  # Convert to MB
        return 0.0

    def get_max_db_size_mb(self) -> int:
        """
        Get maximum database size threshold from config.

        Returns:
            Max size in MB (default: 2048 = 2GB)
        """
        return int(self.config.get_preference('max_db_size_mb', '2048'))

    def set_max_db_size_mb(self, size_mb: int) -> None:
        """
        Set maximum database size threshold.

        Args:
            size_mb: Maximum size in MB
        """
        self.config.set_preference('max_db_size_mb', str(size_mb))

    def get_cleanup_keep_days(self) -> int:
        """
        Get number of days to keep articles.

        Returns:
            Days to keep (default: 90)
        """
        return int(self.config.get_preference('cleanup_keep_days', '90'))

    def set_cleanup_keep_days(self, days: int) -> None:
        """
        Set number of days to keep articles.

        Args:
            days: Days to keep
        """
        self.config.set_preference('cleanup_keep_days', str(days))

    def should_cleanup(self) -> Tuple[bool, float, float]:
        """
        Check if database cleanup is needed.

        Returns:
            Tuple of (should_cleanup, current_size_mb, max_size_mb)
        """
        current_size = self.get_database_size_mb()
        max_size = self.get_max_db_size_mb()
        return (current_size >= max_size, current_size, max_size)

    def cleanup_old_articles(self, dry_run: bool = False) -> Dict[str, int]:
        """
        Delete old articles to free up space.

        Args:
            dry_run: If True, only count what would be deleted

        Returns:
            Dictionary with cleanup statistics
        """
        keep_days = self.get_cleanup_keep_days()
        cutoff_date = datetime.utcnow() - timedelta(days=keep_days)

        # Find old articles
        old_articles = self.session.query(Article).filter(
            Article.published_at < cutoff_date
        ).all()

        article_ids = [a.id for a in old_articles]

        if dry_run:
            # Count related records without deleting
            sentiment_count = self.session.query(SentimentAnalysis).filter(
                SentimentAnalysis.article_id.in_(article_ids)
            ).count() if article_ids else 0

            entity_count = self.session.query(EntityMention).filter(
                EntityMention.article_id.in_(article_ids)
            ).count() if article_ids else 0

            translation_count = self.session.query(Translation).filter(
                Translation.article_id.in_(article_ids)
            ).count() if article_ids else 0

            summary_count = self.session.query(Summary).filter(
                Summary.article_id.in_(article_ids)
            ).count() if article_ids else 0

            return {
                'articles': len(old_articles),
                'sentiments': sentiment_count,
                'entity_mentions': entity_count,
                'translations': translation_count,
                'summaries': summary_count,
                'dry_run': True
            }

        # Delete related records first (to maintain referential integrity)
        sentiment_count = self.session.query(SentimentAnalysis).filter(
            SentimentAnalysis.article_id.in_(article_ids)
        ).delete(synchronize_session=False) if article_ids else 0

        entity_count = self.session.query(EntityMention).filter(
            EntityMention.article_id.in_(article_ids)
        ).delete(synchronize_session=False) if article_ids else 0

        translation_count = self.session.query(Translation).filter(
            Translation.article_id.in_(article_ids)
        ).delete(synchronize_session=False) if article_ids else 0

        summary_count = self.session.query(Summary).filter(
            Summary.article_id.in_(article_ids)
        ).delete(synchronize_session=False) if article_ids else 0

        # Delete articles
        article_count = self.session.query(Article).filter(
            Article.published_at < cutoff_date
        ).delete(synchronize_session=False)

        self.session.commit()

        # Vacuum database to reclaim space
        self.session.execute('VACUUM')

        return {
            'articles': article_count,
            'sentiments': sentiment_count,
            'entity_mentions': entity_count,
            'translations': translation_count,
            'summaries': summary_count,
            'dry_run': False
        }

    def auto_fetch_all_sources(self, max_per_source: int = None) -> Dict[str, any]:
        """
        Automatically fetch articles from all configured sources.

        Args:
            max_per_source: Maximum articles per source (uses config if None)

        Returns:
            Dictionary with fetch statistics
        """
        from .gdelt_fetcher import GDELTFetcher
        from .keyword_fetcher import KeywordFetcher
        from .processor import ArticleProcessor

        if max_per_source is None:
            max_per_source = self.config.get_max_articles_per_fetch()

        topics = self.config.get_topics()
        countries = self.config.get_countries()

        stats = {
            'sources_used': [],
            'total_fetched': 0,
            'total_saved': 0,
            'total_duplicates': 0,
            'errors': []
        }

        # Fetch from GDELT for each topic/country combination
        logging.info("Fetching from GDELT...")
        gdelt_fetcher = GDELTFetcher()

        for country in countries:
            for topic in topics:
                try:
                    # GDELT uses fetch_by_query with topic keywords
                    articles = gdelt_fetcher.fetch_by_query(
                        query=topic,
                        country=country,
                        limit=min(max_per_source, self.API_LIMITS['gdelt'])
                    )

                    if articles:
                        # Process articles
                        processor = ArticleProcessor(
                            self.session,
                            extract_entities=True,
                            analyze_sentiment=True
                        )
                        new_count, dup_count = processor.process_articles(articles)

                        stats['total_fetched'] += len(articles)
                        stats['total_saved'] += new_count
                        stats['total_duplicates'] += dup_count

                        if 'gdelt' not in stats['sources_used']:
                            stats['sources_used'].append('gdelt')

                        logging.info(f"GDELT ({country}/{topic}): {new_count} new, {dup_count} duplicates")

                except Exception as e:
                    error_msg = f"GDELT error ({country}/{topic}): {str(e)}"
                    logging.error(error_msg)
                    stats['errors'].append(error_msg)

        # Fetch from other sources using KeywordFetcher
        keyword_fetcher = KeywordFetcher(self.config)

        for topic in topics:
            try:
                # Fetch from NewsAPI, Mediastack, Guardian
                results = keyword_fetcher.fetch_by_keyword(
                    keyword=topic,
                    sources=['newsapi', 'mediastack', 'guardian'],
                    max_results=max_per_source,
                    days_back=7
                )

                for source, articles in results.items():
                    if articles:
                        # Process articles
                        processor = ArticleProcessor(
                            self.session,
                            extract_entities=True,
                            analyze_sentiment=True
                        )
                        new_count, dup_count = processor.process_articles(articles)

                        stats['total_fetched'] += len(articles)
                        stats['total_saved'] += new_count
                        stats['total_duplicates'] += dup_count

                        if source not in stats['sources_used']:
                            stats['sources_used'].append(source)

                        logging.info(f"{source} ({topic}): {new_count} new, {dup_count} duplicates")

            except Exception as e:
                error_msg = f"Keyword fetch error ({topic}): {str(e)}"
                logging.error(error_msg)
                stats['errors'].append(error_msg)

        return stats

    def auto_manage(self, fetch: bool = True, cleanup_if_needed: bool = True) -> Dict[str, any]:
        """
        Perform automatic management: fetch articles and cleanup if needed.

        Args:
            fetch: Whether to fetch new articles
            cleanup_if_needed: Whether to cleanup if size threshold exceeded

        Returns:
            Dictionary with management statistics
        """
        result = {
            'timestamp': datetime.utcnow().isoformat(),
            'initial_size_mb': self.get_database_size_mb(),
            'fetch_stats': None,
            'cleanup_stats': None,
            'final_size_mb': None
        }

        # Fetch articles
        if fetch:
            logging.info("Starting auto-fetch...")
            result['fetch_stats'] = self.auto_fetch_all_sources()
            result['size_after_fetch_mb'] = self.get_database_size_mb()

        # Check if cleanup is needed
        should_cleanup, current_size, max_size = self.should_cleanup()

        if cleanup_if_needed and should_cleanup:
            logging.info(f"Database size ({current_size:.1f} MB) exceeds limit ({max_size} MB). Starting cleanup...")
            result['cleanup_stats'] = self.cleanup_old_articles(dry_run=False)
            result['final_size_mb'] = self.get_database_size_mb()
        else:
            result['final_size_mb'] = current_size

        return result

    def close(self):
        """Close database session."""
        if self.session:
            self.session.close()
