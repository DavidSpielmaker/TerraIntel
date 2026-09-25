"""Generate highlights from article collections."""

from typing import List, Dict, Optional
from collections import Counter
from datetime import datetime
from .database import Article
from .deduplication import ArticleDeduplicator
import json


class HighlightsGenerator:
    """Generates highlights from a collection of articles."""

    def __init__(self):
        """Initialize highlights generator."""
        self.deduplicator = ArticleDeduplicator(similarity_threshold=0.75)

    def generate_highlights(
        self,
        articles: List[Article],
        max_highlights: int = 5,
        skip_deduplication: bool = False,
        excluded_topics: List[str] = None
    ) -> List[Dict[str, any]]:
        """
        Generate top highlights from articles.

        Args:
            articles: List of articles to analyze
            max_highlights: Maximum number of highlights to return
            skip_deduplication: If True, assumes articles are already deduplicated
            excluded_topics: List of topics to exclude from highlights

        Returns:
            List of highlight dictionaries with topic, count, and sample articles
        """
        if not articles:
            return []

        # Deduplicate articles first (unless already done)
        if skip_deduplication:
            deduplicated_articles = articles
        else:
            deduplicated_articles = self.deduplicator.deduplicate_articles(articles)

        # Group articles by topic and category
        topic_groups = self._group_by_topics(deduplicated_articles)

        # Filter out excluded topics
        if excluded_topics:
            excluded_lower = [topic.lower() for topic in excluded_topics]
            topic_groups = {
                topic: articles_list
                for topic, articles_list in topic_groups.items()
                if topic.lower() not in excluded_lower
            }

        # Score and rank topics
        ranked_topics = self._rank_topics(topic_groups, articles)

        # Generate highlights - ensure no article appears in multiple highlights
        highlights = []
        used_article_ids = set()  # Track articles already shown

        for topic_info in ranked_topics:
            # Filter out articles already used in previous highlights
            available_articles = [
                a for a in topic_info['articles']
                if a.id not in used_article_ids
            ]

            # Skip this topic if no unique articles remain
            if not available_articles:
                continue

            # Take top 3 unique articles for this topic
            highlight_articles = available_articles[:3]

            # Mark these articles as used
            for article in highlight_articles:
                used_article_ids.add(article.id)

            highlight = {
                'topic': topic_info['topic'],
                'article_count': len(available_articles),  # Count of unique articles for this topic
                'articles': highlight_articles,
                'summary': self._generate_topic_summary(highlight_articles)
            }
            highlights.append(highlight)

            # Stop once we have enough highlights
            if len(highlights) >= max_highlights:
                break

        return highlights

    def _group_by_topics(self, articles: List[Article]) -> Dict[str, List[Article]]:
        """
        Group articles by their topics and categories.
        Only creates groups for topics with duplicate/related articles (same story).

        Args:
            articles: List of articles

        Returns:
            Dictionary mapping topics to articles (only topics with related stories)
        """
        topic_groups = {}

        for article in articles:
            # Only group articles that have duplicates (same story from multiple sources)
            # Skip articles without duplicates - they don't belong in highlights
            duplicate_count = getattr(article, 'duplicate_count', 1)
            if duplicate_count <= 1:
                continue

            # Get primary category
            if article.category:
                category = article.category.lower()
                if category not in topic_groups:
                    topic_groups[category] = []
                topic_groups[category].append(article)

            # Get additional topics
            if article.topics:
                try:
                    topics = json.loads(article.topics)
                    for topic in topics:
                        topic_lower = topic.lower()
                        if topic_lower not in topic_groups:
                            topic_groups[topic_lower] = []
                        if article not in topic_groups[topic_lower]:
                            topic_groups[topic_lower].append(article)
                except (json.JSONDecodeError, TypeError):
                    pass

        return topic_groups

    def _rank_topics(
        self,
        topic_groups: Dict[str, List[Article]],
        all_articles: List[Article]
    ) -> List[Dict[str, any]]:
        """
        Rank topics by relevance and recency.

        Args:
            topic_groups: Dictionary of topics to articles
            all_articles: All articles for context

        Returns:
            Sorted list of topic information dictionaries
        """
        ranked = []

        for topic, articles in topic_groups.items():
            # Calculate score based on:
            # 1. Number of articles (volume)
            # 2. Recency (how fresh the articles are)
            # 3. Diversity of sources

            volume_score = len(articles)

            # Recency score - average hours old
            now = datetime.utcnow()
            total_hours = 0
            for article in articles:
                if article.published_at:
                    hours_old = (now - article.published_at).total_seconds() / 3600
                    total_hours += hours_old

            avg_hours_old = total_hours / len(articles) if articles else 100
            recency_score = max(0, 100 - avg_hours_old)  # Newer = higher score

            # Source diversity score
            sources = set(article.source_name for article in articles if article.source_name)
            diversity_score = len(sources)

            # Combined score
            score = (volume_score * 2) + recency_score + (diversity_score * 3)

            ranked.append({
                'topic': topic,
                'count': len(articles),
                'articles': sorted(articles, key=lambda x: x.published_at or datetime.min, reverse=True),
                'score': score
            })

        # Sort by score descending
        ranked.sort(key=lambda x: x['score'], reverse=True)

        return ranked

    def _generate_topic_summary(self, articles: List[Article]) -> str:
        """
        Generate a brief summary of what's happening for this topic.

        Args:
            articles: List of articles for this topic

        Returns:
            Summary string
        """
        if not articles:
            return ""

        # Get the most recent article title as the main event
        recent_articles = sorted(
            articles,
            key=lambda x: x.published_at or datetime.min,
            reverse=True
        )[:3]

        # Extract key themes from titles
        titles = [a.title for a in recent_articles if a.title]

        if not titles:
            return ""

        # Use the most recent title as the summary
        # In a more advanced version, this could use NLP to extract common themes
        main_event = titles[0]

        # If multiple articles, mention there are more
        if len(articles) > 1:
            return f"{main_event} (and {len(articles) - 1} more related articles)"
        else:
            return main_event

    def get_trending_keywords(
        self,
        articles: List[Article],
        max_keywords: int = 10
    ) -> List[tuple]:
        """
        Extract trending keywords from article titles.

        Args:
            articles: List of articles
            max_keywords: Maximum keywords to return

        Returns:
            List of (keyword, count) tuples
        """
        # Common stop words to filter out
        stop_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'been',
            'be', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
            'could', 'should', 'may', 'might', 'must', 'can', 'this', 'that',
            'these', 'those', 'it', 'its', "it's", 'they', 'them', 'their',
            'what', 'which', 'who', 'when', 'where', 'why', 'how'
        }

        word_counts = Counter()

        for article in articles:
            if article.title:
                # Simple word extraction (lowercase, split on non-alphanumeric)
                import re
                words = re.findall(r'\b[a-z]{3,}\b', article.title.lower())

                # Filter stop words and count
                for word in words:
                    if word not in stop_words:
                        word_counts[word] += 1

        return word_counts.most_common(max_keywords)

    def get_location_breakdown(
        self,
        articles: List[Article]
    ) -> Dict[str, int]:
        """
        Get breakdown of articles by location.

        Args:
            articles: List of articles

        Returns:
            Dictionary mapping locations to article counts
        """
        location_counts = Counter()

        for article in articles:
            if article.city and article.state:
                location = f"{article.city}, {article.state}"
            elif article.city:
                location = article.city
            elif article.state:
                location = article.state
            elif article.country:
                location = article.country.upper()
            else:
                continue

            location_counts[location] += 1

        return dict(location_counts)
