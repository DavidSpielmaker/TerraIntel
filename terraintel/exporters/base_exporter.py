"""Base exporter class for TerraIntel export system."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from datetime import datetime
import json

from ..textutil import utcnow


class BaseExporter(ABC):
    """
    Abstract base class for all exporters.

    Provides common functionality for exporting articles, briefs, and analysis
    to different formats (Markdown, PDF, JSON, CSV).
    """

    def __init__(self, template_name: Optional[str] = None):
        """
        Initialize the exporter.

        Args:
            template_name: Name of template to use (if applicable)
        """
        self.template_name = template_name or 'default'

    @abstractmethod
    def export(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export data to the specified format.

        Args:
            data: Dictionary containing articles and metadata to export
            output_path: Path where the exported file should be saved

        Returns:
            True if export was successful, False otherwise
        """
        pass

    def prepare_article_data(self, article) -> Dict[str, Any]:
        """
        Prepare article data for export.

        Args:
            article: Article database object

        Returns:
            Dictionary with article data
        """
        # Parse topics if they're stored as JSON string
        topics = []
        if article.topics:
            try:
                topics = json.loads(article.topics) if isinstance(article.topics, str) else article.topics
            except (json.JSONDecodeError, TypeError):
                topics = []

        return {
            'id': article.id,
            'title': article.title,
            'source': article.source_name,
            'author': article.author,
            'url': article.url,
            'published_at': article.published_at.isoformat() if article.published_at else None,
            'fetched_at': article.fetched_at.isoformat() if article.fetched_at else None,
            'description': article.description,
            'content': article.content,
            'country': article.country,
            'state': article.state,
            'city': article.city,
            'category': article.category,
            'topics': topics,
            'language': article.detected_language,
        }

    def prepare_article_with_analysis(self, article, include_summary: bool = True,
                                     include_entities: bool = True,
                                     include_sentiment: bool = True) -> Dict[str, Any]:
        """
        Prepare article data with all available analysis.

        Args:
            article: Article database object with relationships loaded
            include_summary: Include summary if available
            include_entities: Include entity mentions if available
            include_sentiment: Include sentiment analysis if available

        Returns:
            Dictionary with article and analysis data
        """
        data = self.prepare_article_data(article)

        # Add summary
        if include_summary and article.summaries:
            summary = article.summaries[0]  # Get the most recent summary
            data['summary'] = {
                'text': summary.summary_text,
                'method': summary.summary_method,
                'language': summary.language,
            }

        # Add entities
        mentions = getattr(article, 'current_mentions', None) or article.entity_mentions
        if include_entities and mentions:
            data['entities'] = []
            for mention in mentions:
                data['entities'].append({
                    'name': mention.entity.name,
                    'type': mention.entity.entity_type,
                    'count': mention.mention_count,
                    'prominence': mention.prominence,
                })

        # Add sentiment
        if include_sentiment and article.sentiment:
            sentiment = article.sentiment
            entity_sentiments = {}
            if sentiment.entity_sentiments:
                try:
                    entity_sentiments = json.loads(sentiment.entity_sentiments) if isinstance(
                        sentiment.entity_sentiments, str) else sentiment.entity_sentiments
                except (json.JSONDecodeError, TypeError):
                    entity_sentiments = {}

            data['sentiment'] = {
                'overall': sentiment.overall_sentiment,
                'score': sentiment.sentiment_score,
                'confidence': sentiment.confidence,
                'entity_sentiments': entity_sentiments,
            }

        return data

    def prepare_metadata(self, articles: List, title: str = None,
                        description: str = None) -> Dict[str, Any]:
        """
        Prepare metadata for the export.

        Args:
            articles: List of articles being exported
            title: Optional title for the report
            description: Optional description

        Returns:
            Dictionary with metadata
        """
        # Calculate date range
        if articles:
            dates = [a.published_at for a in articles if a.published_at]
            earliest = min(dates) if dates else None
            latest = max(dates) if dates else None
        else:
            earliest = latest = None

        # Count sources and countries
        sources = set(a.source_name for a in articles if a.source_name)
        countries = set(a.country for a in articles if a.country)

        return {
            'title': title or 'TerraIntel Intelligence Report',
            'description': description or 'Generated intelligence report from TerraIntel',
            'generated_at': utcnow().isoformat(),
            'article_count': len(articles),
            'source_count': len(sources),
            'sources': sorted(list(sources)),
            'countries': sorted(list(countries)),
            'date_range': {
                'earliest': earliest.isoformat() if earliest else None,
                'latest': latest.isoformat() if latest else None,
            }
        }

    def validate_output_path(self, output_path: str, expected_extension: str) -> bool:
        """
        Validate the output path has the correct extension.

        Args:
            output_path: Path to validate
            expected_extension: Expected file extension (e.g., '.pdf', '.md')

        Returns:
            True if valid, False otherwise
        """
        return output_path.endswith(expected_extension)

    def format_date(self, date_str: str, format: str = '%B %d, %Y %I:%M %p UTC') -> str:
        """
        Format an ISO date string for display.

        Args:
            date_str: ISO format date string
            format: strftime format string

        Returns:
            Formatted date string
        """
        if not date_str:
            return 'N/A'

        try:
            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            return dt.strftime(format)
        except (ValueError, AttributeError):
            return date_str
