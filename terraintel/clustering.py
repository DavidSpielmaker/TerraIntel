"""Article clustering and similarity detection for cross-source comparison.

This module implements semantic clustering of articles to identify the same story
covered by different news sources. It uses both TF-IDF and embedding-based approaches
for accurate story identification.
"""

from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.cluster import DBSCAN
from sentence_transformers import SentenceTransformer
import logging

from terraintel.database import DatabaseManager, Article, ArticleCluster, ArticleClusterMember

logger = logging.getLogger(__name__)


class ArticleClusterer:
    """Cluster articles by semantic similarity to identify stories covered by multiple sources."""

    def __init__(self, db_manager: DatabaseManager):
        """Initialize the article clusterer.

        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager
        self.tfidf_vectorizer = None
        self.embedding_model = None

    def _init_embedding_model(self):
        """Lazy-load the sentence transformer model."""
        if self.embedding_model is None:
            logger.info("Loading sentence transformer model...")
            # Use a lightweight but accurate model
            self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
            logger.info("Sentence transformer model loaded")

    def _prepare_article_text(self, article: Article) -> str:
        """Prepare article text for clustering.

        Args:
            article: Article object

        Returns:
            Combined text from title, description, and content
        """
        parts = []
        if article.title:
            parts.append(article.title)
        if article.description:
            parts.append(article.description)
        if article.content:
            # Use first 500 chars of content to avoid overwhelming the model
            parts.append(article.content[:500])

        return " ".join(parts)

    def cluster_articles_tfidf(
        self,
        articles: List[Article],
        min_similarity: float = 0.3,
        eps: float = 0.5,
        min_samples: int = 2
    ) -> List[List[Article]]:
        """Cluster articles using TF-IDF and DBSCAN.

        Args:
            articles: List of articles to cluster
            min_similarity: Minimum cosine similarity threshold (0-1)
            eps: DBSCAN epsilon parameter (max distance between samples)
            min_samples: Minimum samples in a cluster

        Returns:
            List of article clusters (each cluster is a list of articles)
        """
        if len(articles) < 2:
            return [[article] for article in articles]

        # Prepare texts
        texts = [self._prepare_article_text(article) for article in articles]

        # Create TF-IDF vectors
        self.tfidf_vectorizer = TfidfVectorizer(
            max_features=1000,
            min_df=1,
            max_df=0.8,
            stop_words='english',
            ngram_range=(1, 2)
        )

        try:
            tfidf_matrix = self.tfidf_vectorizer.fit_transform(texts)
        except ValueError as e:
            logger.warning(f"TF-IDF vectorization failed: {e}")
            return [[article] for article in articles]

        # Compute pairwise similarities
        similarity_matrix = cosine_similarity(tfidf_matrix)

        # Convert similarity to distance for DBSCAN
        distance_matrix = 1 - similarity_matrix

        # Ensure no negative values due to floating point errors
        distance_matrix = np.maximum(distance_matrix, 0.0)

        # Cluster with DBSCAN
        clustering = DBSCAN(
            eps=eps,
            min_samples=min_samples,
            metric='precomputed'
        )
        labels = clustering.fit_predict(distance_matrix)

        # Group articles by cluster label
        clusters = {}
        for idx, label in enumerate(labels):
            if label not in clusters:
                clusters[label] = []
            clusters[label].append(articles[idx])

        # Return clusters (excluding noise points with label -1 if desired)
        result = []
        for label, cluster_articles in clusters.items():
            if label == -1:
                # Noise points - each becomes its own cluster
                for article in cluster_articles:
                    result.append([article])
            else:
                result.append(cluster_articles)

        return result

    def cluster_articles_embeddings(
        self,
        articles: List[Article],
        eps: float = 0.4,
        min_samples: int = 2
    ) -> List[List[Article]]:
        """Cluster articles using sentence embeddings and DBSCAN.

        This method is more accurate than TF-IDF but slower and requires more memory.

        Args:
            articles: List of articles to cluster
            eps: DBSCAN epsilon parameter (max distance between samples)
            min_samples: Minimum samples in a cluster

        Returns:
            List of article clusters
        """
        if len(articles) < 2:
            return [[article] for article in articles]

        # Initialize embedding model
        self._init_embedding_model()

        # Prepare texts
        texts = [self._prepare_article_text(article) for article in articles]

        # Generate embeddings
        logger.info(f"Generating embeddings for {len(texts)} articles...")
        embeddings = self.embedding_model.encode(texts, show_progress_bar=False)

        # Cluster with DBSCAN
        clustering = DBSCAN(
            eps=eps,
            min_samples=min_samples,
            metric='cosine'
        )
        labels = clustering.fit_predict(embeddings)

        # Group articles by cluster label
        clusters = {}
        for idx, label in enumerate(labels):
            if label not in clusters:
                clusters[label] = []
            clusters[label].append(articles[idx])

        # Return clusters
        result = []
        for label, cluster_articles in clusters.items():
            if label == -1:
                # Noise points
                for article in cluster_articles:
                    result.append([article])
            else:
                result.append(cluster_articles)

        return result

    def calculate_source_diversity(self, articles: List[Article]) -> float:
        """Calculate source diversity score for a cluster.

        Args:
            articles: List of articles in cluster

        Returns:
            Diversity score (0-1, where 1 = all different sources)
        """
        if not articles:
            return 0.0

        unique_sources = set(article.source_name for article in articles if article.source_name)
        return len(unique_sources) / len(articles)

    def save_clusters(
        self,
        clusters: List[List[Article]],
        method: str = 'tfidf'
    ) -> List[ArticleCluster]:
        """Save clusters to database.

        Args:
            clusters: List of article clusters
            method: Clustering method used ('tfidf' or 'embeddings')

        Returns:
            List of saved ArticleCluster objects
        """
        session = self.db.get_session()
        saved_clusters = []

        try:
            for cluster_articles in clusters:
                if len(cluster_articles) < 2:
                    continue  # Skip single-article clusters

                # Extract main topic from most common words in titles
                titles = [a.title for a in cluster_articles if a.title]
                topic = self._extract_cluster_topic(titles)

                # Get date range
                dates = [a.published_at for a in cluster_articles if a.published_at]
                earliest = min(dates) if dates else None
                latest = max(dates) if dates else None

                # Calculate source diversity
                diversity = self.calculate_source_diversity(cluster_articles)

                # Create cluster
                cluster = ArticleCluster(
                    topic=topic,
                    earliest_article=earliest,
                    latest_article=latest,
                    article_count=len(cluster_articles),
                    source_diversity=diversity,
                    created_at=datetime.utcnow()
                )
                session.add(cluster)
                session.flush()  # Get cluster ID

                # Add cluster members
                for article in cluster_articles:
                    member = ArticleClusterMember(
                        cluster_id=cluster.id,
                        article_id=article.id,
                        similarity_score=1.0  # TODO: Calculate actual similarity to centroid
                    )
                    session.add(member)

                saved_clusters.append(cluster)

            session.commit()
            logger.info(f"Saved {len(saved_clusters)} clusters to database")
            return saved_clusters

        except Exception as e:
            session.rollback()
            logger.error(f"Error saving clusters: {e}")
            raise
        finally:
            session.close()

    def _extract_cluster_topic(self, titles: List[str], max_words: int = 5) -> str:
        """Extract a representative topic from cluster titles.

        Args:
            titles: List of article titles
            max_words: Maximum words in topic

        Returns:
            Topic string
        """
        if not titles:
            return "Unknown Topic"

        # Simple approach: find most common meaningful words
        from collections import Counter
        import re

        # Combine all titles
        all_text = " ".join(titles).lower()

        # Extract words (exclude common stop words)
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'be', 'been', 'being'}
        words = re.findall(r'\b[a-z]{3,}\b', all_text)
        words = [w for w in words if w not in stop_words]

        # Get most common words
        common_words = Counter(words).most_common(max_words)

        if not common_words:
            return titles[0][:50]  # Fallback to first title

        # Create topic from common words
        topic_words = [word for word, count in common_words if count >= 2]

        if topic_words:
            return " ".join(topic_words[:max_words]).title()
        else:
            return titles[0][:50]

    def cluster_recent_articles(
        self,
        hours: int = 24,
        method: str = 'embeddings',
        min_sources: int = 2,
        country: Optional[str] = None,
        topics: Optional[List[str]] = None
    ) -> List[ArticleCluster]:
        """Cluster recently fetched articles.

        Args:
            hours: Look back this many hours
            method: 'tfidf' or 'embeddings'
            min_sources: Minimum number of different sources in a cluster
            country: Filter by country (optional)
            topics: Filter by topics (optional)

        Returns:
            List of saved article clusters
        """
        session = self.db.get_session()

        try:
            # Query recent articles
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            query = session.query(Article).filter(Article.fetched_at >= cutoff_time)

            if country:
                query = query.filter(Article.country == country)

            articles = query.all()

            if len(articles) < 2:
                logger.info(f"Not enough articles to cluster (found {len(articles)})")
                return []

            logger.info(f"Clustering {len(articles)} articles from last {hours} hours")

            # Cluster articles
            if method == 'embeddings':
                clusters = self.cluster_articles_embeddings(articles)
            else:
                clusters = self.cluster_articles_tfidf(articles)

            logger.info(f"Found {len(clusters)} clusters")

            # Filter clusters by minimum sources
            if min_sources > 1:
                filtered_clusters = []
                for cluster in clusters:
                    unique_sources = len(set(a.source_name for a in cluster if a.source_name))
                    if unique_sources >= min_sources:
                        filtered_clusters.append(cluster)
                clusters = filtered_clusters
                logger.info(f"After filtering by min_sources={min_sources}: {len(clusters)} clusters")

            # Save to database
            saved_clusters = self.save_clusters(clusters, method=method)

            return saved_clusters

        finally:
            session.close()

    def get_cluster_by_id(self, cluster_id: int) -> Optional[ArticleCluster]:
        """Get a cluster by ID with all its articles.

        Args:
            cluster_id: Cluster ID

        Returns:
            ArticleCluster object or None
        """
        session = self.db.get_session()
        try:
            cluster = session.query(ArticleCluster).filter(ArticleCluster.id == cluster_id).first()
            return cluster
        finally:
            session.close()

    def get_recent_clusters(
        self,
        hours: int = 24,
        min_articles: int = 2
    ) -> List[ArticleCluster]:
        """Get recently created clusters.

        Args:
            hours: Look back this many hours
            min_articles: Minimum articles per cluster

        Returns:
            List of article clusters
        """
        session = self.db.get_session()
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            clusters = session.query(ArticleCluster).filter(
                ArticleCluster.created_at >= cutoff_time,
                ArticleCluster.article_count >= min_articles
            ).order_by(ArticleCluster.created_at.desc()).all()

            return clusters
        finally:
            session.close()

    def get_cluster_articles(self, cluster_id: int) -> List[Article]:
        """Get all articles in a cluster.

        Args:
            cluster_id: Cluster ID

        Returns:
            List of articles
        """
        session = self.db.get_session()
        try:
            members = session.query(ArticleClusterMember).filter(
                ArticleClusterMember.cluster_id == cluster_id
            ).all()

            article_ids = [m.article_id for m in members]
            articles = session.query(Article).filter(Article.id.in_(article_ids)).all()

            return articles
        finally:
            session.close()


def calculate_article_similarity(article1: Article, article2: Article, method: str = 'tfidf') -> float:
    """Calculate similarity between two articles.

    Args:
        article1: First article
        article2: Second article
        method: 'tfidf' or 'embeddings'

    Returns:
        Similarity score (0-1)
    """
    if method == 'tfidf':
        # Simple TF-IDF similarity
        vectorizer = TfidfVectorizer(max_features=500, stop_words='english')

        text1 = f"{article1.title} {article1.description or ''}"
        text2 = f"{article2.title} {article2.description or ''}"

        try:
            tfidf_matrix = vectorizer.fit_transform([text1, text2])
            similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
            return float(similarity)
        except:
            return 0.0

    elif method == 'embeddings':
        # Sentence transformer embeddings
        model = SentenceTransformer('all-MiniLM-L6-v2')

        text1 = f"{article1.title} {article1.description or ''}"
        text2 = f"{article2.title} {article2.description or ''}"

        embeddings = model.encode([text1, text2])
        similarity = cosine_similarity([embeddings[0]], [embeddings[1]])[0][0]

        return float(similarity)

    else:
        raise ValueError(f"Unknown method: {method}")
