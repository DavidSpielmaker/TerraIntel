"""CSV exporter for TerraIntel reports."""

from typing import Dict, Any, List
from .base_exporter import BaseExporter
import pandas as pd
import json
import os
import re

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


def _plain(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep web text from acting as a spreadsheet formula, and drop characters Excel rejects."""
    def fix(value):
        if not isinstance(value, str):
            return value
        value = _CONTROL.sub('', value)
        return "'" + value if value[:1] in ('=', '+', '-', '@') else value
    return frame.map(fix)


class CSVExporter(BaseExporter):
    """Export articles and analysis to CSV format."""

    def export(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export data to CSV format.

        Args:
            data: Dictionary containing:
                - articles: List of article objects
                - metadata: Report metadata
                - include_content: Whether to include full article content
                - include_summary: Whether to include summaries
                - include_entities: Whether to include entity data
                - include_sentiment: Whether to include sentiment analysis
            output_path: Path to save the CSV file

        Returns:
            True if successful, False otherwise
        """
        try:
            articles = data.get('articles', [])
            include_content = data.get('include_content', False)
            include_summary = data.get('include_summary', True)
            include_entities = data.get('include_entities', True)
            include_sentiment = data.get('include_sentiment', True)

            # Build DataFrame
            df = self._build_dataframe(
                articles,
                include_content,
                include_summary,
                include_entities,
                include_sentiment
            )

            # Ensure output directory exists
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

            # Write to CSV
            _plain(df).to_csv(output_path, index=False, encoding='utf-8')

            return True

        except Exception as e:
            print(f"Error exporting to CSV: {e}")
            return False

    def _build_dataframe(self, articles: List, include_content: bool,
                        include_summary: bool, include_entities: bool,
                        include_sentiment: bool) -> pd.DataFrame:
        """Build a pandas DataFrame from articles."""

        rows = []

        for article in articles:
            data = self.prepare_article_with_analysis(
                article, include_summary, include_entities, include_sentiment
            )

            # Base row data
            row = {
                'id': data.get('id'),
                'title': data.get('title'),
                'source': data.get('source'),
                'author': data.get('author'),
                'url': data.get('url'),
                'published_at': data.get('published_at'),
                'country': data.get('country'),
                'state': data.get('state'),
                'city': data.get('city'),
                'category': data.get('category'),
                'topics': ', '.join(data.get('topics', [])),
                'language': data.get('language'),
            }

            # Add description/content
            if include_content and data.get('content'):
                row['content'] = data['content'][:1000]  # Truncate for CSV
            elif data.get('description'):
                row['description'] = data['description']

            # Add summary
            if include_summary and data.get('summary'):
                row['summary'] = data['summary']['text']
                row['summary_method'] = data['summary']['method']

            # Add entity data
            if include_entities and data.get('entities'):
                # Flatten entity data
                entity_names = [e['name'] for e in data['entities'][:5]]
                entity_types = [e['type'] for e in data['entities'][:5]]
                row['top_entities'] = ', '.join(entity_names)
                row['entity_types'] = ', '.join(entity_types)

            # Add sentiment data
            if include_sentiment and data.get('sentiment'):
                sentiment = data['sentiment']
                row['sentiment_overall'] = sentiment.get('overall')
                row['sentiment_score'] = sentiment.get('score')
                row['sentiment_confidence'] = sentiment.get('confidence')

            rows.append(row)

        return pd.DataFrame(rows)

    def export_multi_sheet(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export to Excel format with multiple sheets for complex data.

        Args:
            data: Dictionary containing articles and metadata
            output_path: Path to save the Excel file (.xlsx)

        Returns:
            True if successful, False otherwise
        """
        try:
            articles = data.get('articles', [])
            metadata = data.get('metadata', {})

            # Ensure output directory exists
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

            with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
                # Sheet 1: Main article data
                df_articles = self._build_dataframe(articles, False, True, False, False)
                _plain(df_articles).to_excel(writer, sheet_name='Articles', index=False)

                # Sheet 2: Entity mentions
                df_entities = self._build_entities_dataframe(articles)
                if not df_entities.empty:
                    _plain(df_entities).to_excel(writer, sheet_name='Entities', index=False)

                # Sheet 3: Sentiment analysis
                df_sentiment = self._build_sentiment_dataframe(articles)
                if not df_sentiment.empty:
                    _plain(df_sentiment).to_excel(writer, sheet_name='Sentiment', index=False)

                # Sheet 4: Metadata
                df_metadata = pd.DataFrame([metadata])
                df_metadata.to_excel(writer, sheet_name='Metadata', index=False)

            return True

        except Exception as e:
            print(f"Error exporting multi-sheet Excel: {e}")
            return False

    def _build_entities_dataframe(self, articles: List) -> pd.DataFrame:
        """Build a DataFrame of entity mentions across articles."""
        rows = []

        for article in articles:
            for mention in getattr(article, 'current_mentions', article.entity_mentions):
                rows.append({
                    'article_id': article.id,
                    'article_title': article.title[:100],
                    'entity_name': mention.entity.name,
                    'entity_type': mention.entity.entity_type,
                    'mention_count': mention.mention_count,
                    'prominence': mention.prominence,
                })

        return pd.DataFrame(rows) if rows else pd.DataFrame()

    def _build_sentiment_dataframe(self, articles: List) -> pd.DataFrame:
        """Build a DataFrame of sentiment analysis results."""
        rows = []

        for article in articles:
            if not article.sentiment:
                continue

            sentiment = article.sentiment
            rows.append({
                'article_id': article.id,
                'article_title': article.title[:100],
                'source': article.source_name,
                'published_at': article.published_at.isoformat() if article.published_at else None,
                'overall_sentiment': sentiment.overall_sentiment,
                'sentiment_score': sentiment.sentiment_score,
                'confidence': sentiment.confidence,
                'analysis_method': sentiment.analysis_method,
            })

        return pd.DataFrame(rows) if rows else pd.DataFrame()
