"""Article deduplication and similarity detection."""

from typing import List, Dict, Set, Tuple
from difflib import SequenceMatcher
from .database import Article
import re


class ArticleDeduplicator:
    """Detects and handles duplicate or highly similar articles."""

    def __init__(self, similarity_threshold: float = 0.8):
        """
        Initialize deduplicator.

        Args:
            similarity_threshold: Minimum similarity (0-1) to consider articles duplicates
        """
        self.similarity_threshold = similarity_threshold

    def deduplicate_articles(
        self,
        articles: List[Article],
        keep_duplicates: bool = False
    ) -> List[Article]:
        """
        Remove duplicate articles, keeping only one representative per story.

        Args:
            articles: List of articles to deduplicate
            keep_duplicates: If True, mark duplicates but keep them

        Returns:
            Deduplicated list of articles
        """
        if not articles:
            return []

        # Group similar articles together
        groups = self._group_similar_articles(articles)

        deduplicated = []

        for group in groups:
            # Pick the best representative from each group
            representative = self._select_best_representative(group)

            # Add duplicate count as metadata
            representative.duplicate_count = len(group)
            representative.duplicate_ids = [a.id for a in group if a.id != representative.id]

            deduplicated.append(representative)

            # Optionally keep duplicates with a marker
            if keep_duplicates:
                for article in group:
                    if article.id != representative.id:
                        article.is_duplicate = True
                        article.duplicate_of = representative.id
                        deduplicated.append(article)

        return deduplicated

    def _group_similar_articles(self, articles: List[Article]) -> List[List[Article]]:
        """
        Group articles by similarity.

        Args:
            articles: List of articles to group

        Returns:
            List of article groups (each group contains similar articles)
        """
        groups = []
        processed = set()

        for i, article1 in enumerate(articles):
            if article1.id in processed:
                continue

            # Start a new group with this article
            group = [article1]
            processed.add(article1.id)

            # Find similar articles
            for j, article2 in enumerate(articles[i + 1:], start=i + 1):
                if article2.id in processed:
                    continue

                if self._are_similar(article1, article2):
                    group.append(article2)
                    processed.add(article2.id)

            groups.append(group)

        return groups

    def _are_similar(self, article1: Article, article2: Article) -> bool:
        """
        Check if two articles are about the same story.

        Args:
            article1: First article
            article2: Second article

        Returns:
            True if articles are similar
        """
        # Compare titles
        if article1.title and article2.title:
            title_similarity = self._calculate_similarity(
                self._normalize_text(article1.title),
                self._normalize_text(article2.title)
            )

            if title_similarity >= self.similarity_threshold:
                return True

            # For borderline cases, also check description/content
            if title_similarity >= 0.6:
                # Check if they share significant content
                if self._share_key_phrases(article1, article2):
                    return True

        return False

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate similarity ratio between two texts.

        Args:
            text1: First text
            text2: Second text

        Returns:
            Similarity ratio (0-1)
        """
        if not text1 or not text2:
            return 0.0

        return SequenceMatcher(None, text1, text2).ratio()

    def _normalize_text(self, text: str) -> str:
        """
        Normalize text for comparison.

        Args:
            text: Text to normalize

        Returns:
            Normalized text
        """
        if not text:
            return ""

        # Convert to lowercase
        text = text.lower()

        # Remove punctuation and extra whitespace
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text)

        # Remove common filler words that don't affect story identity
        filler_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'been'
        }

        words = text.split()
        words = [w for w in words if w not in filler_words]

        return ' '.join(words)

    def _share_key_phrases(self, article1: Article, article2: Article) -> bool:
        """
        Check if articles share key phrases indicating same story.

        Args:
            article1: First article
            article2: Second article

        Returns:
            True if articles share significant phrases
        """
        # Extract key phrases from titles (4+ consecutive words)
        def extract_key_phrases(text: str, min_length: int = 4) -> Set[str]:
            if not text:
                return set()

            normalized = self._normalize_text(text)
            words = normalized.split()

            phrases = set()
            for i in range(len(words) - min_length + 1):
                phrase = ' '.join(words[i:i + min_length])
                phrases.add(phrase)

            return phrases

        phrases1 = extract_key_phrases(article1.title, min_length=3)
        phrases2 = extract_key_phrases(article2.title, min_length=3)

        if not phrases1 or not phrases2:
            return False

        # Check for overlap
        overlap = phrases1.intersection(phrases2)

        # If they share 30% or more of phrases, likely same story
        overlap_ratio = len(overlap) / min(len(phrases1), len(phrases2))

        return overlap_ratio >= 0.3

    def _select_best_representative(self, group: List[Article]) -> Article:
        """
        Select the best article to represent a group of duplicates.

        Args:
            group: List of similar articles

        Returns:
            Best representative article
        """
        if len(group) == 1:
            return group[0]

        # Score each article
        scored = []

        for article in group:
            score = 0

            # Prefer articles with content
            if article.content and len(article.content) > 500:
                score += 10

            # Prefer more recent articles
            if article.published_at:
                from datetime import datetime
                hours_old = (datetime.utcnow() - article.published_at).total_seconds() / 3600
                score += max(0, 10 - hours_old)

            # Prefer articles with summaries
            if article.summaries:
                score += 5

            # Prefer articles with more complete metadata
            if article.author:
                score += 2
            if article.description:
                score += 2

            # Prefer longer, more detailed titles
            if article.title:
                score += min(5, len(article.title) / 20)

            scored.append((score, article))

        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)

        return scored[0][1]

    def get_duplicate_stats(self, articles: List[Article]) -> Dict[str, int]:
        """
        Get statistics about duplicates in article list.

        Args:
            articles: List of articles

        Returns:
            Dictionary with duplicate statistics
        """
        groups = self._group_similar_articles(articles)

        total_articles = len(articles)
        unique_stories = len(groups)
        duplicate_articles = total_articles - unique_stories

        # Find the most duplicated story
        max_duplicates = max(len(group) for group in groups) if groups else 0

        return {
            'total_articles': total_articles,
            'unique_stories': unique_stories,
            'duplicate_articles': duplicate_articles,
            'max_duplicates': max_duplicates,
            'duplicate_groups': len([g for g in groups if len(g) > 1])
        }
