"""Markdown exporter for TerraIntel reports."""

from typing import Dict, Any, List
from .base_exporter import BaseExporter
import os


class MarkdownExporter(BaseExporter):
    """Export articles and analysis to Markdown format."""

    def export(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export data to Markdown format.

        Args:
            data: Dictionary containing:
                - articles: List of article objects
                - metadata: Report metadata
                - include_content: Whether to include full article content
                - include_summary: Whether to include summaries
                - include_entities: Whether to include entity mentions
                - include_sentiment: Whether to include sentiment analysis
            output_path: Path to save the Markdown file

        Returns:
            True if successful, False otherwise
        """
        try:
            articles = data.get('articles', [])
            metadata = data.get('metadata', {})
            include_content = data.get('include_content', False)
            include_summary = data.get('include_summary', True)
            include_entities = data.get('include_entities', True)
            include_sentiment = data.get('include_sentiment', True)

            # Build markdown content
            md_content = self._build_markdown(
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
                f.write(md_content)

            return True

        except Exception as e:
            print(f"Error exporting to Markdown: {e}")
            return False

    def _build_markdown(self, articles: List, metadata: Dict[str, Any],
                       include_content: bool, include_summary: bool,
                       include_entities: bool, include_sentiment: bool) -> str:
        """Build the complete Markdown document."""
        lines = []

        # Title and metadata
        lines.append(f"# {metadata.get('title', 'TerraIntel Intelligence Report')}")
        lines.append("")
        lines.append(f"**Generated:** {self.format_date(metadata.get('generated_at', ''))}")
        lines.append(f"**Articles:** {metadata.get('article_count', 0)}")
        lines.append(f"**Sources:** {metadata.get('source_count', 0)}")
        lines.append("")

        if metadata.get('description'):
            lines.append(metadata['description'])
            lines.append("")

        # Date range
        date_range = metadata.get('date_range', {})
        if date_range.get('earliest') and date_range.get('latest'):
            lines.append(f"**Coverage Period:** {self.format_date(date_range['earliest'])} to {self.format_date(date_range['latest'])}")
            lines.append("")

        # Countries and sources
        if metadata.get('countries'):
            lines.append(f"**Countries:** {', '.join(metadata['countries'])}")
            lines.append("")

        if metadata.get('sources'):
            lines.append(f"**Sources:** {', '.join(metadata['sources'])}")
            lines.append("")

        lines.append("---")
        lines.append("")

        # Table of contents
        lines.append("## Table of Contents")
        lines.append("")
        for idx, article in enumerate(articles, 1):
            title = article.title if hasattr(article, 'title') else 'Untitled'
            # Create anchor from title
            anchor = self._create_anchor(title, idx)
            lines.append(f"{idx}. [{title}](#{anchor})")
        lines.append("")
        lines.append("---")
        lines.append("")

        # Articles
        lines.append("## Articles")
        lines.append("")

        for idx, article in enumerate(articles, 1):
            article_md = self._format_article(
                article, idx, include_content, include_summary,
                include_entities, include_sentiment
            )
            lines.append(article_md)
            lines.append("")

        return '\n'.join(lines)

    def _format_article(self, article, idx: int, include_content: bool,
                       include_summary: bool, include_entities: bool,
                       include_sentiment: bool) -> str:
        """Format a single article as Markdown."""
        lines = []

        # Prepare article data
        data = self.prepare_article_with_analysis(
            article, include_summary, include_entities, include_sentiment
        )

        # Title with anchor
        title = data.get('title', 'Untitled')
        anchor = self._create_anchor(title, idx)
        lines.append(f"### {idx}. {title} {{#{anchor}}}")
        lines.append("")

        # Metadata
        metadata_items = []
        if data.get('source'):
            metadata_items.append(f"**Source:** {data['source']}")
        if data.get('author'):
            metadata_items.append(f"**Author:** {data['author']}")
        if data.get('published_at'):
            metadata_items.append(f"**Published:** {self.format_date(data['published_at'])}")
        if data.get('country'):
            location = data['country']
            if data.get('state'):
                location += f", {data['state']}"
            if data.get('city'):
                location += f", {data['city']}"
            metadata_items.append(f"**Location:** {location}")
        if data.get('topics'):
            topics_str = ', '.join(data['topics'])
            metadata_items.append(f"**Topics:** {topics_str}")

        lines.append(' | '.join(metadata_items))
        lines.append("")

        # URL
        if data.get('url'):
            lines.append(f"**URL:** [{data['url']}]({data['url']})")
            lines.append("")

        # Summary
        if include_summary and data.get('summary'):
            lines.append("#### Summary")
            lines.append("")
            lines.append(data['summary']['text'])
            lines.append("")

        # Description
        elif data.get('description') and not include_content:
            lines.append("#### Description")
            lines.append("")
            lines.append(data['description'])
            lines.append("")

        # Full content
        if include_content and data.get('content'):
            lines.append("#### Content")
            lines.append("")
            # Truncate very long content
            content = data['content']
            if len(content) > 10000:
                content = content[:10000] + "\n\n*[Content truncated for brevity]*"
            lines.append(content)
            lines.append("")

        # Entities
        if include_entities and data.get('entities'):
            lines.append("#### Key Entities")
            lines.append("")
            for entity in data['entities'][:10]:  # Limit to top 10
                entity_type = entity.get('type', 'unknown').upper()
                name = entity.get('name', 'Unknown')
                count = entity.get('count', 0)
                lines.append(f"- **{name}** ({entity_type}) - mentioned {count} time(s)")
            lines.append("")

        # Sentiment
        if include_sentiment and data.get('sentiment'):
            sentiment = data['sentiment']
            lines.append("#### Sentiment Analysis")
            lines.append("")
            overall = sentiment.get('overall', 'neutral').capitalize()
            score = sentiment.get('score') or 0
            confidence = sentiment.get('confidence')
            note = f"Score: {score:.2f}" + (f", Confidence: {confidence:.2f}" if confidence is not None else "")
            lines.append(f"**Overall Sentiment:** {overall} ({note})")

            # Entity-specific sentiments
            if sentiment.get('entity_sentiments'):
                lines.append("")
                lines.append("**Entity Sentiments:**")
                for entity_name, entity_sent in list(sentiment['entity_sentiments'].items())[:5]:
                    if isinstance(entity_sent, dict):
                        sent_label = entity_sent.get('sentiment', 'neutral')
                        sent_score = entity_sent.get('score', 0)
                        lines.append(f"- {entity_name}: {sent_label} ({sent_score:.2f})")
            lines.append("")

        lines.append("---")

        return '\n'.join(lines)

    def _create_anchor(self, title: str, idx: int) -> str:
        """Create a URL-safe anchor from a title."""
        # Simplified anchor creation
        anchor = title.lower()
        anchor = ''.join(c if c.isalnum() or c.isspace() else '' for c in anchor)
        anchor = anchor.replace(' ', '-')
        anchor = f"article-{idx}-{anchor[:50]}"
        return anchor
