"""Framing analysis to detect how different sources frame the same story.

This module analyzes how different news sources present the same story differently
through word choice, entity emphasis, sentiment, and framing patterns.
"""

from datetime import datetime
from typing import List, Dict, Tuple, Optional, Set
from collections import Counter
import json
import re
import logging

from sklearn.feature_extraction.text import TfidfVectorizer
import numpy as np

from terraintel.database import DatabaseManager, Article, ArticleCluster, FramingAnalysis
from terraintel.clustering import ArticleClusterer

logger = logging.getLogger(__name__)


class FramingAnalyzer:
    """Analyze how different sources frame stories differently."""

    # Framing categories based on media framing theory
    FRAMING_CATEGORIES = {
        'conflict': ['conflict', 'battle', 'fight', 'clash', 'dispute', 'war', 'attack', 'oppose', 'versus', 'against'],
        'human_interest': ['people', 'family', 'personal', 'individual', 'story', 'life', 'experience', 'emotion', 'feel'],
        'economic': ['economy', 'economic', 'financial', 'market', 'cost', 'price', 'money', 'budget', 'trade', 'business'],
        'morality': ['moral', 'ethics', 'ethical', 'right', 'wrong', 'should', 'ought', 'justice', 'fair', 'unfair'],
        'responsibility': ['responsible', 'accountability', 'blame', 'fault', 'caused', 'consequence', 'action', 'decision']
    }

    # Common stop words (in addition to scikit-learn's)
    STOP_WORDS = {'said', 'say', 'says', 'according', 'also', 'will', 'would', 'could', 'may', 'might', 'can'}

    def __init__(self, db_manager: DatabaseManager):
        """Initialize the framing analyzer.

        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager
        self.clusterer = ArticleClusterer(db_manager)

    def analyze_cluster_framing(self, cluster_id: int) -> List[FramingAnalysis]:
        """Analyze how different sources frame articles in a cluster.

        Args:
            cluster_id: ID of the article cluster

        Returns:
            List of FramingAnalysis objects (one per source)
        """
        # Get articles in cluster
        articles = self.clusterer.get_cluster_articles(cluster_id)

        if len(articles) < 2:
            logger.warning(f"Cluster {cluster_id} has fewer than 2 articles")
            return []

        # Group articles by source
        source_articles = {}
        for article in articles:
            source = article.source_name or 'Unknown'
            if source not in source_articles:
                source_articles[source] = []
            source_articles[source].append(article)

        # Analyze each source's framing
        framing_analyses = []

        for source, source_arts in source_articles.items():
            analysis = self._analyze_source_framing(
                source=source,
                source_articles=source_arts,
                all_articles=articles,
                cluster_id=cluster_id
            )
            framing_analyses.append(analysis)

        # Save to database
        session = self.db.get_session()
        try:
            for analysis in framing_analyses:
                session.add(analysis)
            session.commit()
            logger.info(f"Saved {len(framing_analyses)} framing analyses for cluster {cluster_id}")
        except Exception as e:
            session.rollback()
            logger.error(f"Error saving framing analyses: {e}")
            raise
        finally:
            session.close()

        return framing_analyses

    def _analyze_source_framing(
        self,
        source: str,
        source_articles: List[Article],
        all_articles: List[Article],
        cluster_id: int
    ) -> FramingAnalysis:
        """Analyze framing for a specific source within a cluster.

        Args:
            source: Source name
            source_articles: Articles from this source
            all_articles: All articles in cluster
            cluster_id: Cluster ID

        Returns:
            FramingAnalysis object
        """
        # Extract distinctive word choices
        distinctive_words = self._extract_distinctive_words(source_articles, all_articles)

        # Identify emphasized entities
        emphasized_entities = self._identify_emphasized_entities(source_articles)

        # Calculate sentiment slant
        sentiment_slant = self._calculate_sentiment_slant(source_articles)

        # Determine framing category
        framing_category = self._determine_framing_category(source_articles)

        # Create analysis object
        analysis = FramingAnalysis(
            cluster_id=cluster_id,
            source_name=source,
            word_choices=json.dumps(distinctive_words),
            entities_emphasized=json.dumps(emphasized_entities),
            sentiment_slant=sentiment_slant,
            framing_category=framing_category,
            analyzed_at=datetime.utcnow()
        )

        return analysis

    def _extract_distinctive_words(
        self,
        source_articles: List[Article],
        all_articles: List[Article],
        top_n: int = 10
    ) -> Dict[str, float]:
        """Extract words that are distinctive to this source compared to others.

        Uses TF-IDF to find words that are more common in this source's articles
        compared to all articles in the cluster.

        Args:
            source_articles: Articles from the source
            all_articles: All articles in cluster
            top_n: Number of top distinctive words to return

        Returns:
            Dictionary of {word: distinctiveness_score}
        """
        # Prepare texts
        source_texts = [self._prepare_text(a) for a in source_articles]
        other_articles = [a for a in all_articles if a not in source_articles]
        other_texts = [self._prepare_text(a) for a in other_articles]

        if not other_texts:
            # No other articles to compare against
            return {}

        # Combine source articles into one document
        source_doc = " ".join(source_texts)
        other_doc = " ".join(other_texts)

        # Create TF-IDF vectors
        try:
            vectorizer = TfidfVectorizer(
                max_features=200,
                stop_words='english',
                ngram_range=(1, 2),
                min_df=1
            )

            tfidf_matrix = vectorizer.fit_transform([source_doc, other_doc])
            feature_names = vectorizer.get_feature_names_out()

            # Get TF-IDF scores for source document
            source_scores = tfidf_matrix[0].toarray()[0]
            other_scores = tfidf_matrix[1].toarray()[0]

            # Calculate distinctiveness (higher in source than in others)
            distinctiveness = {}
            for idx, word in enumerate(feature_names):
                if word.lower() in self.STOP_WORDS:
                    continue

                # Distinctiveness = source score - other score (normalized)
                source_score = source_scores[idx]
                other_score = other_scores[idx]

                if source_score > other_score:
                    distinctiveness[word] = float(source_score - other_score)

            # Get top N distinctive words
            sorted_words = sorted(distinctiveness.items(), key=lambda x: x[1], reverse=True)
            return dict(sorted_words[:top_n])

        except Exception as e:
            logger.warning(f"Error extracting distinctive words: {e}")
            return {}

    def _identify_emphasized_entities(
        self,
        articles: List[Article],
        top_n: int = 5
    ) -> Dict[str, int]:
        """Identify which entities are emphasized by this source.

        Args:
            articles: Articles from the source
            top_n: Number of top entities to return

        Returns:
            Dictionary of {entity_name: mention_count}
        """
        entity_mentions = Counter()

        for article in articles:
            # Count entity mentions from the entity_mentions relationship
            if hasattr(article, 'entity_mentions'):
                for mention in article.entity_mentions:
                    if mention.entity and mention.entity.name:
                        # Weight by prominence
                        weight = int(mention.prominence * 10)
                        entity_mentions[mention.entity.name] += weight

        # Get top N entities
        top_entities = dict(entity_mentions.most_common(top_n))
        return top_entities

    def _calculate_sentiment_slant(self, articles: List[Article]) -> float:
        """Calculate overall sentiment slant for articles from a source.

        Args:
            articles: Articles from the source

        Returns:
            Average sentiment score (-1 to 1)
        """
        sentiments = []

        for article in articles:
            if hasattr(article, 'sentiment') and article.sentiment:
                if article.sentiment.sentiment_score is not None:
                    sentiments.append(article.sentiment.sentiment_score)

        if not sentiments:
            return 0.0

        return float(np.mean(sentiments))

    def _determine_framing_category(self, articles: List[Article]) -> str:
        """Determine the primary framing category for these articles.

        Args:
            articles: Articles from the source

        Returns:
            Framing category name
        """
        # Count keywords for each framing category
        category_scores = {category: 0 for category in self.FRAMING_CATEGORIES}

        for article in articles:
            text = self._prepare_text(article).lower()
            words = set(re.findall(r'\b\w+\b', text))

            for category, keywords in self.FRAMING_CATEGORIES.items():
                # Count how many framing keywords appear
                matches = sum(1 for keyword in keywords if keyword in words)
                category_scores[category] += matches

        # Get category with highest score
        if max(category_scores.values()) == 0:
            return 'neutral'

        return max(category_scores.items(), key=lambda x: x[1])[0]

    def _prepare_text(self, article: Article) -> str:
        """Prepare article text for analysis.

        Args:
            article: Article object

        Returns:
            Combined text
        """
        parts = []
        if article.title:
            # Title is most important for framing
            parts.append(article.title * 3)  # Triple weight
        if article.description:
            parts.append(article.description * 2)  # Double weight
        if article.content:
            parts.append(article.content[:1000])  # First 1000 chars

        return " ".join(parts)

    def compare_source_framing(
        self,
        cluster_id: int,
        sources: Optional[List[str]] = None
    ) -> Dict[str, Dict]:
        """Compare how different sources frame the same story.

        Args:
            cluster_id: Cluster ID
            sources: Optional list of specific sources to compare

        Returns:
            Dictionary with comparison data
        """
        session = self.db.get_session()

        try:
            # Get framing analyses for this cluster
            query = session.query(FramingAnalysis).filter(
                FramingAnalysis.cluster_id == cluster_id
            )

            if sources:
                query = query.filter(FramingAnalysis.source_name.in_(sources))

            analyses = query.all()

            if len(analyses) < 2:
                logger.warning(f"Not enough framing analyses to compare for cluster {cluster_id}")
                return {}

            # Build comparison
            comparison = {
                'cluster_id': cluster_id,
                'sources': {},
                'sentiment_comparison': {},
                'framing_categories': {},
                'distinctive_language': {}
            }

            for analysis in analyses:
                source = analysis.source_name

                # Parse JSON fields
                word_choices = json.loads(analysis.word_choices) if analysis.word_choices else {}
                entities = json.loads(analysis.entities_emphasized) if analysis.entities_emphasized else {}

                comparison['sources'][source] = {
                    'sentiment_slant': analysis.sentiment_slant,
                    'framing_category': analysis.framing_category,
                    'distinctive_words': word_choices,
                    'emphasized_entities': entities
                }

                # Aggregate for comparison
                comparison['sentiment_comparison'][source] = analysis.sentiment_slant
                comparison['framing_categories'][source] = analysis.framing_category

            return comparison

        finally:
            session.close()

    def get_framing_summary(self, cluster_id: int) -> str:
        """Generate a human-readable summary of framing differences.

        Args:
            cluster_id: Cluster ID

        Returns:
            Summary text
        """
        comparison = self.compare_source_framing(cluster_id)

        if not comparison or not comparison.get('sources'):
            return "No framing analysis available for this cluster."

        lines = []
        lines.append(f"Framing Analysis for Cluster #{cluster_id}")
        lines.append("=" * 60)
        lines.append("")

        # Sentiment comparison
        lines.append("Sentiment Slant:")
        for source, sentiment in comparison['sentiment_comparison'].items():
            sentiment_label = "positive" if sentiment > 0.2 else "negative" if sentiment < -0.2 else "neutral"
            lines.append(f"  {source}: {sentiment:.2f} ({sentiment_label})")
        lines.append("")

        # Framing categories
        lines.append("Framing Categories:")
        for source, category in comparison['framing_categories'].items():
            lines.append(f"  {source}: {category}")
        lines.append("")

        # Distinctive language
        lines.append("Distinctive Language:")
        for source, data in comparison['sources'].items():
            words = data.get('distinctive_words', {})
            if words:
                top_words = list(words.keys())[:5]
                lines.append(f"  {source}: {', '.join(top_words)}")
        lines.append("")

        # Entity emphasis
        lines.append("Emphasized Entities:")
        for source, data in comparison['sources'].items():
            entities = data.get('emphasized_entities', {})
            if entities:
                top_entities = list(entities.keys())[:3]
                lines.append(f"  {source}: {', '.join(top_entities)}")

        return "\n".join(lines)

    def analyze_source_bias_patterns(
        self,
        source_name: str,
        days: int = 30
    ) -> Dict[str, any]:
        """Analyze long-term framing patterns for a source.

        Args:
            source_name: Source name
            days: Number of days to analyze

        Returns:
            Dictionary with bias pattern data
        """
        session = self.db.get_session()

        try:
            from datetime import timedelta

            cutoff = datetime.utcnow() - timedelta(days=days)

            # Get all framing analyses for this source
            analyses = session.query(FramingAnalysis).filter(
                FramingAnalysis.source_name == source_name,
                FramingAnalysis.analyzed_at >= cutoff
            ).all()

            if not analyses:
                return {
                    'source': source_name,
                    'error': 'No framing data available'
                }

            # Aggregate patterns
            sentiment_scores = [a.sentiment_slant for a in analyses if a.sentiment_slant is not None]
            framing_categories = [a.framing_category for a in analyses if a.framing_category]

            category_counts = Counter(framing_categories)

            return {
                'source': source_name,
                'analysis_count': len(analyses),
                'avg_sentiment': float(np.mean(sentiment_scores)) if sentiment_scores else 0.0,
                'sentiment_range': {
                    'min': float(min(sentiment_scores)) if sentiment_scores else 0.0,
                    'max': float(max(sentiment_scores)) if sentiment_scores else 0.0
                },
                'dominant_framing': category_counts.most_common(1)[0][0] if category_counts else 'unknown',
                'framing_distribution': dict(category_counts),
                'days_analyzed': days
            }

        finally:
            session.close()
