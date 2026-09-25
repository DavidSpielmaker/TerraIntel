"""Sentiment analysis for articles with entity-specific sentiment extraction."""

from typing import Dict, List, Optional, Tuple
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from textblob import TextBlob
import json
import re
from datetime import datetime
from sqlalchemy.orm import Session

from .database import Article, SentimentAnalysis, Entity, EntityMention


class SentimentAnalyzer:
    """Analyze sentiment of articles using multiple strategies."""

    # Sentiment thresholds for classification
    POSITIVE_THRESHOLD = 0.05
    NEGATIVE_THRESHOLD = -0.05

    def __init__(self, method: str = 'vader'):
        """
        Initialize sentiment analyzer.

        Args:
            method: Analysis method ('vader', 'textblob', 'hybrid')
        """
        self.method = method

        # Initialize VADER (fast, good for social media and news)
        if method in ['vader', 'hybrid']:
            self.vader = SentimentIntensityAnalyzer()

    def analyze_text(self, text: str) -> Dict:
        """
        Analyze sentiment of text.

        Args:
            text: Text to analyze

        Returns:
            Dictionary with sentiment scores and classification
        """
        if not text or len(text.strip()) < 10:
            return {
                'sentiment': 'neutral',
                'score': 0.0,
                'confidence': 0.0,
                'subjectivity': 0.0
            }

        if self.method == 'vader':
            return self._analyze_vader(text)
        elif self.method == 'textblob':
            return self._analyze_textblob(text)
        elif self.method == 'hybrid':
            return self._analyze_hybrid(text)
        else:
            raise ValueError(f"Unknown method: {self.method}")

    def _analyze_vader(self, text: str) -> Dict:
        """
        Analyze using VADER (Valence Aware Dictionary and sEntiment Reasoner).

        Great for social media and news text.

        Args:
            text: Text to analyze

        Returns:
            Sentiment analysis results
        """
        scores = self.vader.polarity_scores(text)

        # Compound score ranges from -1 to 1
        compound = scores['compound']

        # Classify sentiment
        if compound >= self.POSITIVE_THRESHOLD:
            sentiment = 'positive'
        elif compound <= self.NEGATIVE_THRESHOLD:
            sentiment = 'negative'
        else:
            sentiment = 'neutral'

        # Confidence is based on how far from neutral
        confidence = abs(compound)

        return {
            'sentiment': sentiment,
            'score': compound,
            'confidence': confidence,
            'positive': scores['pos'],
            'negative': scores['neg'],
            'neutral': scores['neu'],
            'subjectivity': None,  # VADER doesn't provide this
            'method': 'vader'
        }

    def _analyze_textblob(self, text: str) -> Dict:
        """
        Analyze using TextBlob.

        Provides polarity and subjectivity scores.

        Args:
            text: Text to analyze

        Returns:
            Sentiment analysis results
        """
        try:
            blob = TextBlob(text)
            polarity = blob.sentiment.polarity  # -1 to 1
            subjectivity = blob.sentiment.subjectivity  # 0 to 1

            # Classify sentiment
            if polarity >= self.POSITIVE_THRESHOLD:
                sentiment = 'positive'
            elif polarity <= self.NEGATIVE_THRESHOLD:
                sentiment = 'negative'
            else:
                sentiment = 'neutral'

            confidence = abs(polarity)

            return {
                'sentiment': sentiment,
                'score': polarity,
                'confidence': confidence,
                'subjectivity': subjectivity,
                'method': 'textblob'
            }
        except Exception as e:
            # Fallback to neutral if analysis fails
            return {
                'sentiment': 'neutral',
                'score': 0.0,
                'confidence': 0.0,
                'subjectivity': 0.5,
                'method': 'textblob',
                'error': str(e)
            }

    def _analyze_hybrid(self, text: str) -> Dict:
        """
        Use hybrid approach combining VADER and TextBlob.

        Args:
            text: Text to analyze

        Returns:
            Combined sentiment analysis results
        """
        vader_result = self._analyze_vader(text)
        textblob_result = self._analyze_textblob(text)

        # Average the scores
        combined_score = (vader_result['score'] + textblob_result['score']) / 2

        # Classify based on combined score
        if combined_score >= self.POSITIVE_THRESHOLD:
            sentiment = 'positive'
        elif combined_score <= self.NEGATIVE_THRESHOLD:
            sentiment = 'negative'
        else:
            sentiment = 'neutral'

        return {
            'sentiment': sentiment,
            'score': combined_score,
            'confidence': (vader_result['confidence'] + textblob_result['confidence']) / 2,
            'subjectivity': textblob_result['subjectivity'],
            'vader_score': vader_result['score'],
            'textblob_score': textblob_result['score'],
            'method': 'hybrid'
        }

    def analyze_article(
        self,
        title: str,
        description: Optional[str] = None,
        content: Optional[str] = None
    ) -> Dict:
        """
        Analyze sentiment of an article.

        Combines title, description, and content with different weights.

        Args:
            title: Article title (highest weight)
            description: Article description (medium weight)
            content: Article content (lower weight)

        Returns:
            Overall sentiment analysis
        """
        # Combine text with weights
        text_parts = []

        if title:
            # Title appears 3 times for higher weight
            text_parts.extend([title] * 3)

        if description:
            # Description appears 2 times
            text_parts.extend([description] * 2)

        if content:
            # Use first 1000 chars of content for performance
            content_sample = content[:1000] if len(content) > 1000 else content
            text_parts.append(content_sample)

        if not text_parts:
            return {
                'sentiment': 'neutral',
                'score': 0.0,
                'confidence': 0.0
            }

        # Analyze combined text
        combined_text = ' '.join(text_parts)
        result = self.analyze_text(combined_text)

        return result

    def extract_entity_sentiment(
        self,
        text: str,
        entities: List[str],
        context_window: int = 100
    ) -> Dict[str, Dict]:
        """
        Extract sentiment about specific entities mentioned in text.

        Args:
            text: Full text
            entities: List of entity names to analyze
            context_window: Characters before/after entity mention

        Returns:
            Dictionary mapping entity names to sentiment scores
        """
        entity_sentiments = {}

        for entity_name in entities:
            # Find all mentions of this entity
            pattern = re.compile(r'\b' + re.escape(entity_name) + r'\b', re.IGNORECASE)
            matches = list(pattern.finditer(text))

            if not matches:
                continue

            # Extract contexts around mentions
            contexts = []
            for match in matches:
                start = max(0, match.start() - context_window)
                end = min(len(text), match.end() + context_window)
                context = text[start:end]
                contexts.append(context)

            # Analyze sentiment of combined contexts
            if contexts:
                combined_context = ' '.join(contexts)
                sentiment_result = self.analyze_text(combined_context)

                entity_sentiments[entity_name] = {
                    'sentiment': sentiment_result['sentiment'],
                    'score': sentiment_result['score'],
                    'confidence': sentiment_result['confidence'],
                    'mention_count': len(matches)
                }

        return entity_sentiments

    def analyze_article_with_entities(
        self,
        article_id: int,
        session: Session,
        title: str,
        description: Optional[str] = None,
        content: Optional[str] = None
    ) -> Dict:
        """
        Analyze article sentiment including entity-specific sentiment.

        Args:
            article_id: Article database ID
            session: Database session
            title: Article title
            description: Article description
            content: Article content

        Returns:
            Complete sentiment analysis with entity sentiments
        """
        # Overall sentiment
        overall = self.analyze_article(title, description, content)

        # Get entities mentioned in this article
        entity_mentions = session.query(EntityMention, Entity).join(
            Entity
        ).filter(
            EntityMention.article_id == article_id
        ).all()

        # Extract entity-specific sentiment
        entity_sentiments = {}
        if entity_mentions and content:
            entity_names = [entity.name for _, entity in entity_mentions]
            entity_sentiments = self.extract_entity_sentiment(
                content,
                entity_names,
                context_window=150
            )

        return {
            'overall': overall,
            'entity_sentiments': entity_sentiments
        }

    def store_sentiment_analysis(
        self,
        session: Session,
        article_id: int,
        sentiment_data: Dict
    ) -> SentimentAnalysis:
        """
        Store sentiment analysis results in database.

        Args:
            session: Database session
            article_id: Article ID
            sentiment_data: Sentiment analysis results

        Returns:
            SentimentAnalysis object
        """
        overall = sentiment_data['overall']
        entity_sentiments = sentiment_data.get('entity_sentiments', {})

        # Check if analysis already exists
        existing = session.query(SentimentAnalysis).filter_by(
            article_id=article_id
        ).first()

        if existing:
            # Update existing
            existing.overall_sentiment = overall['sentiment']
            existing.sentiment_score = overall['score']
            existing.confidence = overall['confidence']
            existing.subjectivity = overall.get('subjectivity')
            existing.entity_sentiments = json.dumps(entity_sentiments) if entity_sentiments else None
            existing.analysis_method = overall.get('method', self.method)
            existing.analyzed_at = datetime.utcnow()
            sentiment_obj = existing
        else:
            # Create new
            sentiment_obj = SentimentAnalysis(
                article_id=article_id,
                overall_sentiment=overall['sentiment'],
                sentiment_score=overall['score'],
                confidence=overall['confidence'],
                subjectivity=overall.get('subjectivity'),
                entity_sentiments=json.dumps(entity_sentiments) if entity_sentiments else None,
                analysis_method=overall.get('method', self.method),
                analyzed_at=datetime.utcnow()
            )
            session.add(sentiment_obj)

        session.commit()
        return sentiment_obj

    def get_sentiment_timeline(
        self,
        session: Session,
        topic: Optional[str] = None,
        entity: Optional[str] = None,
        country: Optional[str] = None,
        days: int = 30,
        limit: int = 100
    ) -> List[Dict]:
        """
        Get sentiment timeline for articles matching criteria.

        Args:
            session: Database session
            topic: Filter by topic
            entity: Filter by entity
            country: Filter by country
            days: Number of days to look back
            limit: Maximum results

        Returns:
            List of sentiment data points over time
        """
        from datetime import timedelta

        cutoff = datetime.utcnow() - timedelta(days=days)

        # Build query
        query = session.query(Article, SentimentAnalysis).join(
            SentimentAnalysis
        ).filter(
            Article.published_at >= cutoff
        )

        if country:
            query = query.filter(Article.country == country.lower())

        if topic:
            # Search in title, description, or content
            from sqlalchemy import or_
            query = query.filter(
                or_(
                    Article.title.ilike(f'%{topic}%'),
                    Article.description.ilike(f'%{topic}%'),
                    Article.content.ilike(f'%{topic}%')
                )
            )

        if entity:
            # Filter by entity mentions
            from .database import EntityMention, Entity
            query = query.join(EntityMention).join(Entity).filter(
                Entity.name.ilike(f'%{entity}%')
            )

        results = query.order_by(Article.published_at.desc()).limit(limit).all()

        timeline = []
        for article, sentiment in results:
            timeline.append({
                'date': article.published_at.isoformat() if article.published_at else None,
                'article_id': article.id,
                'title': article.title,
                'sentiment': sentiment.overall_sentiment,
                'score': sentiment.sentiment_score,
                'confidence': sentiment.confidence,
                'source': article.source_name
            })

        return timeline

    def aggregate_sentiment_by_source(
        self,
        session: Session,
        topic: str,
        days: int = 7
    ) -> Dict[str, Dict]:
        """
        Compare sentiment across different sources for a topic.

        Args:
            session: Database session
            topic: Topic to analyze
            days: Number of days to look back

        Returns:
            Dictionary mapping source names to aggregate sentiment
        """
        from datetime import timedelta
        from collections import defaultdict

        cutoff = datetime.utcnow() - timedelta(days=days)

        # Get all articles with sentiment for this topic
        from sqlalchemy import or_
        results = session.query(Article, SentimentAnalysis).join(
            SentimentAnalysis
        ).filter(
            Article.published_at >= cutoff,
            or_(
                Article.title.ilike(f'%{topic}%'),
                Article.description.ilike(f'%{topic}%'),
                Article.content.ilike(f'%{topic}%')
            )
        ).all()

        # Aggregate by source
        source_sentiments = defaultdict(lambda: {'scores': [], 'articles': 0})

        for article, sentiment in results:
            source = article.source_name or 'Unknown'
            source_sentiments[source]['scores'].append(sentiment.sentiment_score)
            source_sentiments[source]['articles'] += 1

        # Calculate averages
        aggregated = {}
        for source, data in source_sentiments.items():
            avg_score = sum(data['scores']) / len(data['scores']) if data['scores'] else 0

            # Classify
            if avg_score >= self.POSITIVE_THRESHOLD:
                sentiment = 'positive'
            elif avg_score <= self.NEGATIVE_THRESHOLD:
                sentiment = 'negative'
            else:
                sentiment = 'neutral'

            aggregated[source] = {
                'sentiment': sentiment,
                'avg_score': avg_score,
                'article_count': data['articles']
            }

        return aggregated
