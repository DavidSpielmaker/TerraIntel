"""Brief generation and formatting for terminal display."""

import json
from typing import List, Optional
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from .database import Article, Summary
from .processor import ArticleProcessor
from .highlights import HighlightsGenerator
from .translator import LanguageService


class BriefGenerator:
    """Generates formatted news briefs for terminal display."""

    def __init__(self):
        """Initialize brief generator."""
        self.console = Console()
        self.highlights_gen = HighlightsGenerator()
        self.lang_service = LanguageService()

    def generate_brief(
        self,
        articles: List[Article],
        title: str = "Daily TerraIntel Brief",
        show_summaries: bool = True,
        show_highlights: bool = True,
        language: str = 'en',
        excluded_topics: List[str] = None
    ) -> None:
        """
        Generate and display a formatted brief.

        Args:
            articles: List of articles to include
            title: Brief title
            show_summaries: Whether to show article summaries
            show_highlights: Whether to show highlights section
            language: Language for display
            excluded_topics: List of topics to exclude from highlights
        """
        if not articles:
            self.console.print("[yellow]No articles found for your brief.[/yellow]")
            return

        # Header
        self._print_header(title, len(articles))

        # Highlights (if enabled and enough articles)
        if show_highlights and len(articles) >= 3:
            self._print_highlights(articles, language, excluded_topics)

        # Articles
        for idx, article in enumerate(articles, 1):
            self._print_article(idx, article, show_summaries, language)

        # Footer
        self._print_footer()

    def _get_translated_text(self, article: Article, field: str, target_language: str) -> str:
        """
        Get translated text for an article field, translating on-demand if needed.

        Args:
            article: Article object
            field: Field name ('title', 'description', 'content')
            target_language: Target language code

        Returns:
            Translated text or original text
        """
        # If article is already in target language, return original
        if article.detected_language == target_language:
            return getattr(article, field, '')

        # Check if translation exists in database
        if article.translations:
            for trans in article.translations:
                if trans.target_language == target_language:
                    translated_field = f"{field}_translated"
                    translated_text = getattr(trans, translated_field, None)
                    if translated_text:
                        return translated_text

        # On-demand translation
        original_text = getattr(article, field, '')
        if original_text and article.detected_language and article.detected_language != target_language:
            try:
                translated = self.lang_service.translate(
                    original_text,
                    target_lang=target_language,
                    source_lang=article.detected_language
                )
                return translated if translated else original_text
            except Exception:
                # Fall back to original if translation fails
                return original_text

        return original_text

    def _print_header(self, title: str, count: int) -> None:
        """Print brief header."""
        header_text = Text()
        header_text.append(f"\n{title}\n", style="bold cyan")
        header_text.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n", style="dim")
        header_text.append(f"Total Articles: {count}\n", style="green")

        panel = Panel(
            header_text,
            box=box.DOUBLE,
            border_style="cyan",
            padding=(1, 2)
        )
        self.console.print(panel)

    def _print_highlights(self, articles: List[Article], language: str = 'en', excluded_topics: List[str] = None) -> None:
        """Print highlights section showing top topics/events."""
        # Articles are already deduplicated by rank_by_relevance, so skip dedup
        highlights = self.highlights_gen.generate_highlights(
            articles,
            max_highlights=5,
            skip_deduplication=True,
            excluded_topics=excluded_topics
        )

        if not highlights:
            return

        self.console.print("\n[bold yellow]📌 TOP HIGHLIGHTS[/bold yellow]\n")

        for idx, highlight in enumerate(highlights, 1):
            # Topic name and article count
            topic_name = highlight['topic'].title()
            count = highlight['article_count']

            # Get the top story for this topic
            top_article = highlight['articles'][0] if highlight['articles'] else None
            duplicate_count = getattr(top_article, 'duplicate_count', 1) if top_article else 1

            # Show article count and source count if different
            if duplicate_count > 1:
                self.console.print(
                    f"[bold cyan]{idx}. {topic_name}[/bold cyan] "
                    f"[dim]({count} unique stories, {duplicate_count} sources for top story)[/dim]"
                )
            else:
                self.console.print(f"[bold cyan]{idx}. {topic_name}[/bold cyan] [dim]({count} articles)[/dim]")

            # Main event/summary (translate if needed)
            summary = highlight['summary']
            if summary and top_article:
                # Try to get translated title for the summary
                translated_title = self._get_translated_text(top_article, 'title', language)
                if translated_title:
                    # Truncate if too long
                    if len(translated_title) > 120:
                        translated_title = translated_title[:117] + "..."
                    self.console.print(f"   {translated_title}")

            # Show sample article IDs for reference
            article_ids = [str(a.id) for a in highlight['articles'][:3]]
            if article_ids:
                self.console.print(f"   [dim]Articles: {', '.join(article_ids)}[/dim]")

            self.console.print()

        self.console.print("[dim]" + "─" * 80 + "[/dim]\n")

    def _print_article(
        self,
        index: int,
        article: Article,
        show_summary: bool,
        language: str
    ) -> None:
        """Print individual article."""
        # Article header with index and ID
        self.console.print(f"\n[bold cyan]{index}.[/bold cyan] ", end="")

        # Get translated title and description
        title = self._get_translated_text(article, 'title', language)
        description = self._get_translated_text(article, 'description', language)

        # Print title
        self.console.print(f"[bold white]{title}[/bold white]")

        # Metadata line with flag
        metadata_parts = []

        # Add article ID for reference (compact format)
        metadata_parts.append(f"[dim]#{article.id}[/dim]")

        # Add duplicate count if this story has multiple sources
        duplicate_count = getattr(article, 'duplicate_count', 1)
        if duplicate_count > 1:
            metadata_parts.append(f"[yellow]📰 {duplicate_count} sources[/yellow]")

        # Add country with flag emoji
        if article.country:
            flag = self._get_country_flag(article.country)
            location_str = article.country.upper()

            # Add city and state if available
            location_details = []
            if article.city:
                location_details.append(article.city)
            if article.state:
                location_details.append(article.state)

            if location_details:
                location_str = f"{', '.join(location_details)} ({location_str})"

            metadata_parts.append(f"{flag} [blue]{location_str}[/blue]")

        if article.source_name:
            metadata_parts.append(f"[dim]{article.source_name}[/dim]")

        if article.published_at:
            time_ago = self._format_time_ago(article.published_at)
            metadata_parts.append(f"[dim]{time_ago}[/dim]")

        if metadata_parts:
            self.console.print(" ".join(metadata_parts))

        # Topics/Category line (compact)
        topic_parts = []

        if article.category:
            topic_parts.append(f"[yellow]{article.category.title()}[/yellow]")

        # Get additional topics
        if article.topics:
            try:
                topics = json.loads(article.topics)
                if topics:
                    # Show topics other than the primary category
                    other_topics = [t for t in topics if t != article.category]
                    if other_topics:
                        topic_tags = ", ".join([f"[magenta]{t.title()}[/magenta]" for t in other_topics])
                        topic_parts.append(topic_tags)
            except (json.JSONDecodeError, TypeError):
                pass

        if topic_parts:
            self.console.print(f"[dim][[/dim]{' • '.join(topic_parts)}[dim]][/dim]")

        # Summary or description
        if show_summary and article.summaries:
            # Find summary in the target language
            summary_text = None
            for summary in article.summaries:
                if summary.language == language:
                    summary_text = summary.summary_text
                    break

            if summary_text:
                self.console.print(f"[white]{summary_text}[/white]")
        elif description:
            self.console.print(f"[white]{description}[/white]")

        # URL only (no view command hint to keep brief compact)
        if article.url:
            self.console.print(f"[link={article.url}][dim cyan]→ Read more[/dim cyan][/link]")

    def _print_footer(self) -> None:
        """Print brief footer."""
        footer = Text("\n" + "─" * 80 + "\n", style="dim")
        footer.append("TerraIntel • Powered by licensed news APIs\n", style="dim italic")
        self.console.print(footer)

    def _format_time_ago(self, dt: datetime) -> str:
        """
        Format datetime as relative time.

        Args:
            dt: Datetime to format

        Returns:
            Relative time string (e.g., "2 hours ago")
        """
        now = datetime.utcnow()
        diff = now - dt

        seconds = diff.total_seconds()
        minutes = seconds / 60
        hours = minutes / 60
        days = hours / 24

        if days >= 1:
            return f"{int(days)} day{'s' if int(days) != 1 else ''} ago"
        elif hours >= 1:
            return f"{int(hours)} hour{'s' if int(hours) != 1 else ''} ago"
        elif minutes >= 1:
            return f"{int(minutes)} minute{'s' if int(minutes) != 1 else ''} ago"
        else:
            return "just now"

    def _get_country_flag(self, country_code: str) -> str:
        """
        Get flag emoji for country code.

        Args:
            country_code: 2-letter country code

        Returns:
            Flag emoji or empty string
        """
        # Map of country codes to flag emojis
        flags = {
            'us': '🇺🇸', 'gb': '🇬🇧', 'de': '🇩🇪', 'fr': '🇫🇷', 'jp': '🇯🇵',
            'cn': '🇨🇳', 'ca': '🇨🇦', 'au': '🇦🇺', 'in': '🇮🇳', 'br': '🇧🇷',
            'mx': '🇲🇽', 'it': '🇮🇹', 'es': '🇪🇸', 'ru': '🇷🇺', 'kr': '🇰🇷',
            'nl': '🇳🇱', 'se': '🇸🇪', 'no': '🇳🇴', 'dk': '🇩🇰', 'fi': '🇫🇮',
            'pl': '🇵🇱', 'tr': '🇹🇷', 'za': '🇿🇦', 'ar': '🇦🇷', 'at': '🇦🇹',
            'be': '🇧🇪', 'ch': '🇨🇭', 'cz': '🇨🇿', 'eg': '🇪🇬', 'gr': '🇬🇷',
            'hu': '🇭🇺', 'id': '🇮🇩', 'ie': '🇮🇪', 'il': '🇮🇱', 'my': '🇲🇾',
            'ng': '🇳🇬', 'nz': '🇳🇿', 'ph': '🇵🇭', 'pt': '🇵🇹', 'ro': '🇷🇴',
            'sa': '🇸🇦', 'sg': '🇸🇬', 'th': '🇹🇭', 'ua': '🇺🇦', 'ae': '🇦🇪',
            've': '🇻🇪', 'vn': '🇻🇳', 'cl': '🇨🇱', 'co': '🇨🇴', 'pe': '🇵🇪'
        }
        return flags.get(country_code.lower(), '🌐')

    def print_stats(self, stats: dict) -> None:
        """
        Print statistics table.

        Args:
            stats: Dictionary of statistics
        """
        table = Table(title="TerraIntel Statistics", box=box.ROUNDED)

        table.add_column("Metric", style="cyan", no_wrap=True)
        table.add_column("Value", style="green")

        for key, value in stats.items():
            table.add_row(key, str(value))

        self.console.print(table)

    def print_sources(self, sources: List[dict]) -> None:
        """
        Print configured sources table.

        Args:
            sources: List of source dictionaries
        """
        if not sources:
            self.console.print("[yellow]No sources configured.[/yellow]")
            return

        table = Table(title="Configured Sources", box=box.ROUNDED)

        table.add_column("ID", style="cyan")
        table.add_column("Name", style="white")
        table.add_column("Country", style="blue")
        table.add_column("Category", style="green")
        table.add_column("Active", style="yellow")

        for source in sources:
            table.add_row(
                str(source.get('id', '')),
                source.get('name', ''),
                source.get('country', '').upper() if source.get('country') else '-',
                source.get('category', '-'),
                "✓" if source.get('is_active', True) else "✗"
            )

        self.console.print(table)

    def print_preferences(self, prefs: dict) -> None:
        """
        Print user preferences.

        Args:
            prefs: Dictionary of preferences
        """
        table = Table(title="User Preferences", box=box.ROUNDED)

        table.add_column("Setting", style="cyan", no_wrap=True)
        table.add_column("Value", style="green")

        for key, value in prefs.items():
            # Format key nicely
            display_key = key.replace('_', ' ').title()
            table.add_row(display_key, str(value))

        self.console.print(table)

    def print_success(self, message: str) -> None:
        """Print success message."""
        self.console.print(f"[green]✓[/green] {message}")

    def print_error(self, message: str) -> None:
        """Print error message."""
        self.console.print(f"[red]✗[/red] {message}")

    def print_warning(self, message: str) -> None:
        """Print warning message."""
        self.console.print(f"[yellow]⚠[/yellow] {message}")

    def print_info(self, message: str) -> None:
        """Print info message."""
        self.console.print(f"[cyan]ℹ[/cyan] {message}")

    def display_article_detail(self, article: Article, language: str = 'en') -> None:
        """
        Display detailed view of a single article.

        Args:
            article: Article object to display
            language: Target language for translations
        """
        if not article:
            self.console.print("[yellow]Article not found.[/yellow]")
            return

        # Get translated content if available
        title = article.title
        description = article.description
        content = article.content

        translation_available = False
        if article.translations:
            for trans in article.translations:
                if trans.target_language == language:
                    title = trans.title_translated or title
                    description = trans.description_translated or description
                    content = trans.content_translated or content
                    translation_available = True
                    break

        # Build detailed panel content
        content_text = Text()

        # Title
        content_text.append(f"{title}\n\n", style="bold white")

        # Metadata section
        content_text.append("📰 METADATA\n", style="bold cyan")
        content_text.append("─" * 60 + "\n", style="dim")

        if article.source_name:
            content_text.append(f"Source: ", style="dim")
            content_text.append(f"{article.source_name}\n", style="white")

        if article.author:
            content_text.append(f"Author: ", style="dim")
            content_text.append(f"{article.author}\n", style="white")

        if article.country:
            location_parts = [article.country.upper()]
            if article.state:
                location_parts.append(article.state)
            if article.city:
                location_parts.append(article.city)
            content_text.append(f"Location: ", style="dim")
            content_text.append(f"{', '.join(location_parts)}\n", style="blue")

        if article.published_at:
            time_ago = self._format_time_ago(article.published_at)
            content_text.append(f"Published: ", style="dim")
            content_text.append(f"{article.published_at.strftime('%Y-%m-%d %H:%M UTC')} ({time_ago})\n", style="white")

        if article.detected_language:
            content_text.append(f"Language: ", style="dim")
            content_text.append(f"{article.detected_language.upper()}", style="white")
            if translation_available:
                content_text.append(f" → Translated to {language.upper()}", style="green")
            content_text.append("\n")

        if article.category:
            content_text.append(f"Category: ", style="dim")
            content_text.append(f"{article.category.title()}\n", style="yellow")

        # Additional topics
        if article.topics:
            try:
                topics = json.loads(article.topics)
                if topics:
                    content_text.append(f"Topics: ", style="dim")
                    content_text.append(f"{', '.join([t.title() for t in topics])}\n", style="magenta")
            except (json.JSONDecodeError, TypeError):
                pass

        # Summary section (if available) - replaces description
        has_summary = False
        if article.summaries:
            summary_text = None
            for summary in article.summaries:
                if summary.language == language:
                    summary_text = summary.summary_text
                    break

            if summary_text:
                content_text.append("\n📝 SUMMARY\n", style="bold cyan")
                content_text.append("─" * 60 + "\n", style="dim")
                content_text.append(f"{summary_text}\n", style="white")
                has_summary = True

        # Description section (only show if no summary available)
        if description and not has_summary:
            content_text.append("\n📄 DESCRIPTION\n", style="bold cyan")
            content_text.append("─" * 60 + "\n", style="dim")
            content_text.append(f"{description}\n", style="white")

        # Full content section (if available)
        if content and content != description:
            content_text.append("\n📖 FULL CONTENT\n", style="bold cyan")
            content_text.append("─" * 60 + "\n", style="dim")
            # Limit content display to avoid overwhelming output
            if len(content) > 2000:
                content_text.append(f"{content[:2000]}...\n", style="white")
                content_text.append("[Content truncated - visit URL for full article]\n", style="dim italic")
            else:
                content_text.append(f"{content}\n", style="white")

        # URL section
        if article.url:
            content_text.append("\n🔗 ORIGINAL ARTICLE\n", style="bold cyan")
            content_text.append("─" * 60 + "\n", style="dim")
            content_text.append(f"{article.url}\n", style="link")

        # Display the panel
        panel = Panel(
            content_text,
            title=f"[bold]Article #{article.id}[/bold]",
            border_style="cyan",
            box=box.ROUNDED,
            padding=(1, 2)
        )
        self.console.print(panel)
