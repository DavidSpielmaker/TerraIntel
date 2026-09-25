"""JSON exporter for TerraIntel reports."""

from typing import Dict, Any, List
from .base_exporter import BaseExporter
import json
import os


class JSONExporter(BaseExporter):
    """Export articles and analysis to JSON format."""

    def export(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export data to JSON format.

        Args:
            data: Dictionary containing:
                - articles: List of article objects
                - metadata: Report metadata
                - include_content: Whether to include full article content
                - include_summary: Whether to include summaries
                - include_entities: Whether to include entity mentions
                - include_sentiment: Whether to include sentiment analysis
            output_path: Path to save the JSON file

        Returns:
            True if successful, False otherwise
        """
        try:
            articles = data.get('articles', [])
            metadata = data.get('metadata', {})
            include_content = data.get('include_content', True)
            include_summary = data.get('include_summary', True)
            include_entities = data.get('include_entities', True)
            include_sentiment = data.get('include_sentiment', True)
            pretty = data.get('pretty', True)

            # Build JSON structure
            json_data = self._build_json(
                articles,
                metadata,
                include_content,
                include_summary,
                include_entities,
                include_sentiment
            )

            # Ensure output directory exists
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

            # Write to file
            with open(output_path, 'w', encoding='utf-8') as f:
                if pretty:
                    json.dump(json_data, f, indent=2, ensure_ascii=False)
                else:
                    json.dump(json_data, f, ensure_ascii=False)

            return True

        except Exception as e:
            print(f"Error exporting to JSON: {e}")
            return False

    def _build_json(self, articles: List, metadata: Dict[str, Any],
                   include_content: bool, include_summary: bool,
                   include_entities: bool, include_sentiment: bool) -> Dict[str, Any]:
        """Build the complete JSON structure."""

        # Prepare article data
        articles_data = []
        for article in articles:
            if include_content or include_summary or include_entities or include_sentiment:
                article_data = self.prepare_article_with_analysis(
                    article, include_summary, include_entities, include_sentiment
                )
            else:
                article_data = self.prepare_article_data(article)

            # Remove content if not requested
            if not include_content and 'content' in article_data:
                del article_data['content']

            articles_data.append(article_data)

        return {
            'metadata': metadata,
            'articles': articles_data,
        }

    def export_condensed(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export a condensed version with only essential fields.

        Useful for integrations and APIs.

        Args:
            data: Dictionary containing articles and metadata
            output_path: Path to save the JSON file

        Returns:
            True if successful, False otherwise
        """
        try:
            articles = data.get('articles', [])
            metadata = data.get('metadata', {})

            # Build condensed structure
            condensed_articles = []
            for article in articles:
                condensed_articles.append({
                    'id': article.id,
                    'title': article.title,
                    'source': article.source_name,
                    'url': article.url,
                    'published_at': article.published_at.isoformat() if article.published_at else None,
                    'country': article.country,
                    'topics': json.loads(article.topics) if article.topics else [],
                })

            json_data = {
                'metadata': {
                    'generated_at': metadata.get('generated_at'),
                    'article_count': metadata.get('article_count'),
                    'source_count': metadata.get('source_count'),
                },
                'articles': condensed_articles,
            }

            # Ensure output directory exists
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

            # Write to file
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, indent=2, ensure_ascii=False)

            return True

        except Exception as e:
            print(f"Error exporting condensed JSON: {e}")
            return False
