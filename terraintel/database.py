"""Database models and schema for TerraIntel."""

from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
import os

Base = declarative_base()


class Article(Base):
    """Stores raw article data from news sources."""
    __tablename__ = 'articles'

    id = Column(Integer, primary_key=True)
    source_id = Column(String(100))
    source_name = Column(String(200))
    title = Column(Text, nullable=False)
    author = Column(String(200))
    url = Column(String(500), unique=True, nullable=False)
    url_hash = Column(String(64), unique=True, nullable=False)  # For deduplication
    content = Column(Text)
    description = Column(Text)
    published_at = Column(DateTime)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    # Language and location
    detected_language = Column(String(10))
    country = Column(String(100))
    state = Column(String(100))
    city = Column(String(100))
    latitude = Column(Float)
    longitude = Column(Float)

    # Categorization
    category = Column(String(50))
    topics = Column(Text)  # JSON list of topics

    # Relationships
    translations = relationship("Translation", back_populates="article", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="article", cascade="all, delete-orphan")
    entity_mentions = relationship("EntityMention", back_populates="article", cascade="all, delete-orphan")
    sentiment = relationship("SentimentAnalysis", back_populates="article", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Article(id={self.id}, title='{self.title[:50]}...', country='{self.country}')>"


class Translation(Base):
    """Stores translated versions of articles."""
    __tablename__ = 'translations'

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    target_language = Column(String(10), nullable=False)
    title_translated = Column(Text)
    content_translated = Column(Text)
    description_translated = Column(Text)
    translated_at = Column(DateTime, default=datetime.utcnow)

    article = relationship("Article", back_populates="translations")

    def __repr__(self):
        return f"<Translation(id={self.id}, article_id={self.article_id}, lang='{self.target_language}')>"


class Summary(Base):
    """Stores article summaries."""
    __tablename__ = 'summaries'

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    language = Column(String(10), nullable=False)
    summary_text = Column(Text, nullable=False)
    summary_method = Column(String(50))  # 'extractive', 'api', etc.
    created_at = Column(DateTime, default=datetime.utcnow)

    article = relationship("Article", back_populates="summaries")

    def __repr__(self):
        return f"<Summary(id={self.id}, article_id={self.article_id}, method='{self.summary_method}')>"


class UserPreference(Base):
    """Stores user preferences and settings."""
    __tablename__ = 'user_preferences'

    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<UserPreference(key='{self.key}', value='{self.value}')>"


class Source(Base):
    """Stores configured news sources."""
    __tablename__ = 'sources'

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(50))  # 'newsapi', 'rss', etc.
    country = Column(String(100))
    language = Column(String(10))
    category = Column(String(50))
    is_active = Column(Boolean, default=True)
    config = Column(Text)  # JSON config for source
    last_fetched = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Source(id={self.id}, name='{self.name}', country='{self.country}')>"


class Entity(Base):
    """Track entities (people, organizations, companies) across articles."""
    __tablename__ = 'entities'

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(50))  # 'PERSON', 'ORG', 'GPE', 'PRODUCT', 'EVENT', etc.
    name = Column(String(200), nullable=False)
    canonical_name = Column(String(200))  # Normalized name for variants
    description = Column(Text)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow)
    article_count = Column(Integer, default=0)
    total_mentions = Column(Integer, default=0)

    # Relationships
    mentions = relationship("EntityMention", back_populates="entity", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Entity(id={self.id}, type='{self.entity_type}', name='{self.name}', articles={self.article_count})>"


class EntityMention(Base):
    """Track each mention of an entity in an article."""
    __tablename__ = 'entity_mentions'

    id = Column(Integer, primary_key=True)
    entity_id = Column(Integer, ForeignKey('entities.id'), nullable=False)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    mention_count = Column(Integer, default=1)  # Times mentioned in article
    context = Column(Text)  # Surrounding text snippet
    prominence = Column(Float, default=0.5)  # 0-1 score: title=1.0, description=0.7, content=0.5
    extracted_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    entity = relationship("Entity", back_populates="mentions")
    article = relationship("Article", back_populates="entity_mentions")

    def __repr__(self):
        return f"<EntityMention(id={self.id}, entity_id={self.entity_id}, article_id={self.article_id}, count={self.mention_count})>"


class SentimentAnalysis(Base):
    """Store sentiment analysis results for articles."""
    __tablename__ = 'sentiment_analyses'

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False, unique=True)

    # Overall sentiment
    overall_sentiment = Column(String(20))  # 'positive', 'negative', 'neutral'
    sentiment_score = Column(Float)  # -1.0 (very negative) to 1.0 (very positive)
    confidence = Column(Float)  # 0.0 to 1.0

    # Emotional tone breakdown (JSON)
    emotion_scores = Column(Text)  # JSON: {'joy': 0.3, 'anger': 0.1, 'sadness': 0.2, ...}

    # Entity-specific sentiment (JSON)
    entity_sentiments = Column(Text)  # JSON: {entity_name: {'sentiment': 'positive', 'score': 0.5}}

    # Subjectivity score (0=objective, 1=subjective)
    subjectivity = Column(Float)

    # Analysis metadata
    analysis_method = Column(String(50))  # 'vader', 'transformers', 'hybrid'
    analyzed_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    article = relationship("Article", back_populates="sentiment")

    def __repr__(self):
        return f"<SentimentAnalysis(id={self.id}, article_id={self.article_id}, sentiment='{self.overall_sentiment}', score={self.sentiment_score:.2f})>"


class ArticleCluster(Base):
    """Group articles covering the same story from different sources."""
    __tablename__ = 'article_clusters'

    id = Column(Integer, primary_key=True)
    topic = Column(String(200))  # Main topic/event
    earliest_article = Column(DateTime)
    latest_article = Column(DateTime)
    article_count = Column(Integer, default=0)
    source_diversity = Column(Float)  # 0-1: how many different sources
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    articles = relationship("ArticleClusterMember", back_populates="cluster", cascade="all, delete-orphan")
    framing_analyses = relationship("FramingAnalysis", back_populates="cluster", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ArticleCluster(id={self.id}, topic='{self.topic}', articles={self.article_count}, sources={self.source_diversity:.2f})>"


class ArticleClusterMember(Base):
    """Link articles to clusters."""
    __tablename__ = 'article_cluster_members'

    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey('article_clusters.id'), nullable=False)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    similarity_score = Column(Float)  # How similar to cluster centroid

    # Relationships
    cluster = relationship("ArticleCluster", back_populates="articles")
    article = relationship("Article")

    def __repr__(self):
        return f"<ArticleClusterMember(id={self.id}, cluster_id={self.cluster_id}, article_id={self.article_id}, similarity={self.similarity_score:.2f})>"


class FramingAnalysis(Base):
    """Analyze how different sources frame the same story."""
    __tablename__ = 'framing_analyses'

    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey('article_clusters.id'), nullable=False)
    source_name = Column(String(200), nullable=False)

    # Framing indicators
    word_choices = Column(Text)  # JSON: distinctive words used
    entities_emphasized = Column(Text)  # JSON: which entities get focus
    sentiment_slant = Column(Float)  # -1 to 1
    framing_category = Column(String(50))  # 'conflict', 'human_interest', 'economic', etc.

    analyzed_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    cluster = relationship("ArticleCluster", back_populates="framing_analyses")

    def __repr__(self):
        return f"<FramingAnalysis(id={self.id}, cluster_id={self.cluster_id}, source='{self.source_name}', category='{self.framing_category}')>"


class Alert(Base):
    """User-defined alert rules."""
    __tablename__ = 'alerts'

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    alert_type = Column(String(50))  # 'keyword', 'entity', 'topic', 'volume', 'sentiment'

    # Alert conditions (JSON)
    conditions = Column(Text)  # e.g., {"keywords": ["OpenAI"], "min_articles": 3}

    # Filters
    country = Column(String(100))
    topics = Column(Text)  # JSON list
    sources = Column(Text)  # JSON list

    # Delivery settings
    delivery_method = Column(String(50))  # 'cli', 'email', 'webhook', 'slack', 'discord'
    delivery_config = Column(Text)  # JSON: webhook URL, email, etc.

    # Status
    enabled = Column(Boolean, default=True)
    last_triggered = Column(DateTime)
    trigger_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    triggers = relationship("AlertTrigger", back_populates="alert")

    def __repr__(self):
        return f"<Alert(id={self.id}, name='{self.name}', type='{self.alert_type}', enabled={self.enabled})>"


class AlertTrigger(Base):
    """Log of alert activations."""
    __tablename__ = 'alert_triggers'

    id = Column(Integer, primary_key=True)
    alert_id = Column(Integer, ForeignKey('alerts.id'))
    triggered_at = Column(DateTime, default=datetime.utcnow)
    article_ids = Column(Text)  # JSON list of matching articles
    trigger_reason = Column(Text)  # Why it triggered
    delivered = Column(Boolean, default=False)
    delivery_error = Column(Text)  # Error message if delivery failed

    # Relationships
    alert = relationship("Alert", back_populates="triggers")

    def __repr__(self):
        return f"<AlertTrigger(id={self.id}, alert_id={self.alert_id}, triggered_at={self.triggered_at}, delivered={self.delivered})>"


class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, db_path='terraintel.db'):
        """Initialize database manager."""
        self.db_path = db_path
        self.engine = create_engine(f'sqlite:///{db_path}', echo=False)
        self.Session = sessionmaker(bind=self.engine)

    def init_db(self):
        """Create all tables."""
        Base.metadata.create_all(self.engine)

    def get_session(self):
        """Get a new database session."""
        return self.Session()

    def drop_all(self):
        """Drop all tables (use with caution)."""
        Base.metadata.drop_all(self.engine)
