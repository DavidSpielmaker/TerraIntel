"""PDF exporter for TerraIntel reports."""

from typing import Dict, Any, List
from .base_exporter import BaseExporter
from jinja2 import Template
import os
from weasyprint import HTML, CSS


class PDFExporter(BaseExporter):
    """Export articles and analysis to PDF format."""

    def export(self, data: Dict[str, Any], output_path: str) -> bool:
        """
        Export data to PDF format.

        Args:
            data: Dictionary containing:
                - articles: List of article objects
                - metadata: Report metadata
                - include_content: Whether to include full article content
                - include_summary: Whether to include summaries
                - include_entities: Whether to include entity mentions
                - include_sentiment: Whether to include sentiment analysis
                - template: Template style ('default', 'executive', 'analyst')
            output_path: Path to save the PDF file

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
            template_style = data.get('template', 'default')

            # Build HTML content
            html_content = self._build_html(
                articles,
                metadata,
                include_content,
                include_summary,
                include_entities,
                include_sentiment,
                template_style
            )

            # Ensure output directory exists
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

            # Convert HTML to PDF
            HTML(string=html_content).write_pdf(output_path, stylesheets=[CSS(string=self._get_css())])

            return True

        except Exception as e:
            print(f"Error exporting to PDF: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _build_html(self, articles: List, metadata: Dict[str, Any],
                   include_content: bool, include_summary: bool,
                   include_entities: bool, include_sentiment: bool,
                   template_style: str) -> str:
        """Build HTML content for PDF generation."""

        # Prepare article data
        articles_data = []
        for article in articles:
            article_data = self.prepare_article_with_analysis(
                article, include_summary, include_entities, include_sentiment
            )
            if not include_content and 'content' in article_data:
                article_data['content'] = None
            articles_data.append(article_data)

        # Select template
        if template_style == 'executive':
            template_html = self._get_executive_template()
        elif template_style == 'analyst':
            template_html = self._get_analyst_template()
        else:
            template_html = self._get_default_template()

        # Render template
        template = Template(template_html, autoescape=True)  # headlines come from the open web
        return template.render(
            metadata=metadata,
            articles=articles_data,
            include_content=include_content,
            include_summary=include_summary,
            include_entities=include_entities,
            include_sentiment=include_sentiment,
            format_date=self.format_date
        )

    def _get_default_template(self) -> str:
        """Get the default PDF template."""
        return '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{{ metadata.title }}</title>
</head>
<body>
    <div class="cover-page">
        <h1>{{ metadata.title }}</h1>
        <p class="subtitle">{{ metadata.description }}</p>
        <div class="cover-metadata">
            <p><strong>Generated:</strong> {{ format_date(metadata.generated_at) }}</p>
            <p><strong>Articles:</strong> {{ metadata.article_count }}</p>
            <p><strong>Sources:</strong> {{ metadata.source_count }}</p>
            {% if metadata.date_range.earliest %}
            <p><strong>Coverage Period:</strong> {{ format_date(metadata.date_range.earliest) }} to {{ format_date(metadata.date_range.latest) }}</p>
            {% endif %}
        </div>
    </div>

    <div class="page-break"></div>

    <h2>Articles</h2>

    {% for article in articles %}
    <div class="article">
        <h3>{{ loop.index }}. {{ article.title }}</h3>

        <div class="article-metadata">
            {% if article.source %}<span class="meta-item"><strong>Source:</strong> {{ article.source }}</span>{% endif %}
            {% if article.author %}<span class="meta-item"><strong>Author:</strong> {{ article.author }}</span>{% endif %}
            {% if article.published_at %}<span class="meta-item"><strong>Published:</strong> {{ format_date(article.published_at) }}</span>{% endif %}
            {% if article.country %}
                <span class="meta-item"><strong>Location:</strong>
                {{ article.country }}{% if article.state %}, {{ article.state }}{% endif %}{% if article.city %}, {{ article.city }}{% endif %}
                </span>
            {% endif %}
        </div>

        {% if article.topics %}
        <div class="topics">
            <strong>Topics:</strong> {{ article.topics | join(', ') }}
        </div>
        {% endif %}

        {% if article.url %}
        <div class="url">
            <strong>URL:</strong> <a href="{{ article.url }}">{{ article.url }}</a>
        </div>
        {% endif %}

        {% if include_summary and article.summary %}
        <div class="summary">
            <h4>Summary</h4>
            <p>{{ article.summary.text }}</p>
        </div>
        {% endif %}

        {% if not include_summary and article.description %}
        <div class="description">
            <p>{{ article.description }}</p>
        </div>
        {% endif %}

        {% if include_content and article.content %}
        <div class="content">
            <h4>Content</h4>
            <p>{{ article.content[:5000] }}{% if article.content|length > 5000 %}...{% endif %}</p>
        </div>
        {% endif %}

        {% if include_entities and article.entities %}
        <div class="entities">
            <h4>Key Entities</h4>
            <ul>
            {% for entity in article.entities[:10] %}
                <li><strong>{{ entity.name }}</strong> ({{ entity.type }}) - {{ entity.count }} mention(s)</li>
            {% endfor %}
            </ul>
        </div>
        {% endif %}

        {% if include_sentiment and article.sentiment %}
        <div class="sentiment">
            <h4>Sentiment Analysis</h4>
            <p><strong>Overall:</strong> {{ article.sentiment.overall|capitalize }}
               (Score: {{ "%.2f"|format(article.sentiment.score or 0) }}{% if article.sentiment.confidence is not none %},
               Confidence: {{ "%.2f"|format(article.sentiment.confidence) }}{% endif %})</p>
        </div>
        {% endif %}
    </div>

    {% if not loop.last %}<div class="article-divider"></div>{% endif %}
    {% endfor %}
</body>
</html>
'''

    def _get_executive_template(self) -> str:
        """Get the executive brief template (high-level summary)."""
        return '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{{ metadata.title }}</title>
</head>
<body>
    <div class="cover-page executive">
        <h1>{{ metadata.title }}</h1>
        <p class="subtitle">Executive Intelligence Brief</p>
        <div class="cover-metadata">
            <p><strong>Generated:</strong> {{ format_date(metadata.generated_at) }}</p>
            <p><strong>Articles Analyzed:</strong> {{ metadata.article_count }}</p>
            <p><strong>Sources Monitored:</strong> {{ metadata.source_count }}</p>
        </div>
    </div>

    <div class="page-break"></div>

    <h2>Key Developments</h2>

    {% for article in articles %}
    <div class="article executive">
        <h3>{{ article.title }}</h3>

        <div class="exec-meta">
            <strong>{{ article.source }}</strong> | {{ format_date(article.published_at, '%B %d, %Y') }}
        </div>

        {% if article.summary %}
        <p class="exec-summary">{{ article.summary.text }}</p>
        {% elif article.description %}
        <p class="exec-summary">{{ article.description }}</p>
        {% endif %}

        {% if include_sentiment and article.sentiment %}
        <div class="sentiment-badge {{ article.sentiment.overall }}">
            {{ article.sentiment.overall|upper }}
        </div>
        {% endif %}
    </div>
    {% endfor %}
</body>
</html>
'''

    def _get_analyst_template(self) -> str:
        """Get the analyst report template (detailed analysis)."""
        return self._get_default_template()  # Use default for now, can be customized later

    def _get_css(self) -> str:
        """Get CSS styling for PDF."""
        return '''
        @page {
            size: A4;
            margin: 2cm;
            @bottom-center {
                content: "Page " counter(page) " of " counter(pages);
                font-size: 10pt;
                color: #666;
            }
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
            font-size: 11pt;
            line-height: 1.6;
            color: #333;
        }

        .cover-page {
            text-align: center;
            padding-top: 5cm;
        }

        .cover-page h1 {
            font-size: 32pt;
            margin-bottom: 20px;
            color: #1a1a1a;
        }

        .cover-page.executive h1 {
            color: #2563eb;
        }

        .cover-page .subtitle {
            font-size: 14pt;
            color: #666;
            margin-bottom: 40px;
        }

        .cover-metadata {
            margin-top: 60px;
            text-align: left;
            display: inline-block;
        }

        .cover-metadata p {
            margin: 10px 0;
        }

        .page-break {
            page-break-after: always;
        }

        h2 {
            font-size: 20pt;
            color: #1a1a1a;
            border-bottom: 2px solid #2563eb;
            padding-bottom: 10px;
            margin-top: 30px;
        }

        h3 {
            font-size: 16pt;
            color: #1a1a1a;
            margin-top: 25px;
            margin-bottom: 10px;
        }

        h4 {
            font-size: 12pt;
            color: #444;
            margin-top: 15px;
            margin-bottom: 8px;
        }

        .article {
            margin-bottom: 30px;
        }

        .article-metadata {
            font-size: 10pt;
            color: #666;
            margin: 10px 0;
        }

        .article-metadata .meta-item {
            display: inline-block;
            margin-right: 20px;
        }

        .topics {
            font-size: 10pt;
            color: #2563eb;
            margin: 8px 0;
        }

        .url {
            font-size: 9pt;
            color: #666;
            margin: 8px 0;
            word-break: break-all;
        }

        .url a {
            color: #2563eb;
            text-decoration: none;
        }

        .summary, .description, .content {
            margin: 15px 0;
            padding: 15px;
            background-color: #f8f9fa;
            border-left: 3px solid #2563eb;
        }

        .entities ul {
            list-style-type: none;
            padding-left: 0;
        }

        .entities li {
            padding: 5px 0;
            border-bottom: 1px solid #eee;
        }

        .sentiment {
            margin: 15px 0;
            padding: 10px;
            background-color: #f0f9ff;
            border-left: 3px solid #0ea5e9;
        }

        .article-divider {
            border-top: 1px solid #ddd;
            margin: 30px 0;
        }

        /* Executive template specific */
        .article.executive {
            padding: 20px;
            border: 1px solid #e5e7eb;
            border-radius: 8px;
            margin-bottom: 20px;
        }

        .exec-meta {
            font-size: 10pt;
            color: #666;
            margin-bottom: 12px;
        }

        .exec-summary {
            font-size: 11pt;
            line-height: 1.7;
        }

        .sentiment-badge {
            display: inline-block;
            padding: 5px 15px;
            border-radius: 20px;
            font-size: 9pt;
            font-weight: bold;
            margin-top: 10px;
        }

        .sentiment-badge.positive {
            background-color: #dcfce7;
            color: #166534;
        }

        .sentiment-badge.negative {
            background-color: #fee2e2;
            color: #991b1b;
        }

        .sentiment-badge.neutral {
            background-color: #f3f4f6;
            color: #374151;
        }
        '''
