"""Database models, and the migration that brings an older database up to date."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text,
    create_engine, event, inspect, text,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from . import paths
from .textutil import utcnow

Base = declarative_base()

# Bump when _migrate_data gains a step.
SCHEMA_VERSION = 3


def _json_list(value: Optional[str]) -> list:
    try:
        loaded = json.loads(value) if value else []
    except ValueError:
        return []
    return loaded if isinstance(loaded, list) else []


class Article(Base):
    """One article from one outlet."""
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True)
    source_id = Column(String(100))
    source_name = Column(String(200))
    title = Column(Text, nullable=False)
    author = Column(String(200))
    url = Column(String(500), unique=True, nullable=False)
    url_hash = Column(String(64), unique=True, nullable=False)
    content = Column(Text)
    description = Column(Text)
    published_at = Column(DateTime)
    fetched_at = Column(DateTime, default=utcnow)

    detected_language = Column(String(10))
    country = Column(String(100))  # the outlet's country
    state = Column(String(100))    # where the story happens
    city = Column(String(100))     # where the story happens
    latitude = Column(Float)
    longitude = Column(Float)

    category = Column(String(50))  # the main topic
    topics = Column(Text)          # JSON list

    # Added by the rebuilt pipeline
    source_type = Column(String(20))      # 'rss', 'guardian', ...
    event_country = Column(String(2))     # where the story happens
    significance = Column(Integer)        # 1 (trivial) to 10 (historic)
    is_news = Column(Boolean)             # False for promos, listicles, video stubs
    analyzed_at = Column(DateTime)
    analyzed_by = Column(String(50))      # model id, or 'basic'
    analysis_attempts = Column(Integer, default=0)
    analysis_error = Column(String(300))
    story_id = Column(Integer, ForeignKey("stories.id"))

    translations = relationship("Translation", back_populates="article", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="article", cascade="all, delete-orphan",
                             order_by="Summary.id.desc()")
    entity_mentions = relationship("EntityMention", back_populates="article", cascade="all, delete-orphan")
    sentiment = relationship("SentimentAnalysis", back_populates="article", uselist=False,
                             cascade="all, delete-orphan")
    story = relationship("Story", back_populates="articles")

    __table_args__ = (
        Index("ix_articles_published_at", "published_at"),
        Index("ix_articles_country", "country"),
        Index("ix_articles_country_published", "country", "published_at"),
        Index("ix_articles_fetched_at", "fetched_at"),
        Index("ix_articles_category", "category"),
        Index("ix_articles_story_id", "story_id"),
    )

    @property
    def topic_list(self) -> List[str]:
        return _json_list(self.topics)

    @property
    def headline(self) -> str:
        """The title in English when a translation exists."""
        for translation in self.translations:
            if translation.target_language == "en" and translation.title_translated:
                return translation.title_translated
        return self.title

    @property
    def summary_text(self) -> str:
        return (self.summaries[0].summary_text if self.summaries else None) or self.description or ""

    @property
    def current_mentions(self) -> list:
        """Entity mentions, leaving out the old extractor's when newer ones exist."""
        current = [m for m in self.entity_mentions if m.entity and m.entity.origin]
        return current or list(self.entity_mentions)


class Translation(Base):
    __tablename__ = "translations"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    target_language = Column(String(10), nullable=False)
    title_translated = Column(Text)
    content_translated = Column(Text)
    description_translated = Column(Text)
    translated_at = Column(DateTime, default=utcnow)

    article = relationship("Article", back_populates="translations")

    __table_args__ = (Index("ix_translations_article_id", "article_id"),)


class Summary(Base):
    __tablename__ = "summaries"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    language = Column(String(10), nullable=False)
    summary_text = Column(Text, nullable=False)
    summary_method = Column(String(50))  # model id, 'basic', or 'extractive' (old)
    created_at = Column(DateTime, default=utcnow)

    article = relationship("Article", back_populates="summaries")

    __table_args__ = (Index("ix_summaries_article_id", "article_id"),)


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class Entity(Base):
    """A person, organization, place, event or product."""
    __tablename__ = "entities"

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(50))  # PERSON, ORG, GPE, EVENT, PRODUCT
    name = Column(String(200), nullable=False)
    canonical_name = Column(String(200))
    description = Column(Text)
    first_seen = Column(DateTime, default=utcnow)
    last_seen = Column(DateTime, default=utcnow)
    article_count = Column(Integer, default=0)
    total_mentions = Column(Integer, default=0)
    match_key = Column(String(200))  # normalized name used to recognize the same entity
    origin = Column(String(20))      # 'claude'; empty for rows from the old extractor

    mentions = relationship("EntityMention", back_populates="entity", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_entities_name", "name"),
        Index("ix_entities_entity_type", "entity_type"),
        Index("ix_entities_article_count", "article_count"),
        Index("ix_entities_match_key", "match_key"),
    )


class EntityMention(Base):
    __tablename__ = "entity_mentions"

    id = Column(Integer, primary_key=True)
    entity_id = Column(Integer, ForeignKey("entities.id"), nullable=False)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    mention_count = Column(Integer, default=1)
    context = Column(Text)
    prominence = Column(Float, default=0.5)
    extracted_at = Column(DateTime, default=utcnow)

    entity = relationship("Entity", back_populates="mentions")
    article = relationship("Article", back_populates="entity_mentions")

    __table_args__ = (
        Index("ix_entity_mentions_entity_id", "entity_id"),
        Index("ix_entity_mentions_article_id", "article_id"),
        Index("ix_entity_mentions_entity_article", "entity_id", "article_id"),
    )


class SentimentAnalysis(Base):
    __tablename__ = "sentiment_analyses"

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False, unique=True)
    overall_sentiment = Column(String(20))  # positive, negative, neutral
    sentiment_score = Column(Float)         # -1.0 to 1.0
    confidence = Column(Float)
    emotion_scores = Column(Text)
    entity_sentiments = Column(Text)
    subjectivity = Column(Float)
    analysis_method = Column(String(50))
    analyzed_at = Column(DateTime, default=utcnow)

    article = relationship("Article", back_populates="sentiment")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    alert_type = Column(String(50))  # keyword, entity, topic, volume, sentiment
    conditions = Column(Text)        # JSON
    country = Column(String(100))
    topics = Column(Text)
    sources = Column(Text)
    delivery_method = Column(String(50))  # cli (notification), email, webhook, slack, discord
    delivery_config = Column(Text)        # JSON
    enabled = Column(Boolean, default=True)
    last_triggered = Column(DateTime)
    trigger_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)

    triggers = relationship("AlertTrigger", back_populates="alert", cascade="all, delete-orphan")


class AlertTrigger(Base):
    __tablename__ = "alert_triggers"

    id = Column(Integer, primary_key=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"))
    triggered_at = Column(DateTime, default=utcnow)
    article_ids = Column(Text)
    trigger_reason = Column(Text)
    delivered = Column(Boolean, default=False)
    delivery_error = Column(Text)

    alert = relationship("Alert", back_populates="triggers")

    __table_args__ = (
        Index("ix_alert_triggers_alert_id", "alert_id"),
        Index("ix_alert_triggers_triggered_at", "triggered_at"),
    )


class Story(Base):
    """One event or development, covered by one or more articles."""
    __tablename__ = "stories"

    id = Column(Integer, primary_key=True)
    headline = Column(Text, nullable=False)
    summary = Column(Text)
    why_it_matters = Column(Text)
    coverage_note = Column(Text)  # how outlets differ, when they do
    category = Column(String(50))
    topics = Column(Text)
    country = Column(String(2))   # where it happens
    significance = Column(Integer)
    article_count = Column(Integer, default=0)
    source_count = Column(Integer, default=0)
    first_published = Column(DateTime)
    last_published = Column(DateTime)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow)
    written_for = Column(Integer, default=0)  # article_count when the summary was written

    articles = relationship("Article", back_populates="story", order_by="Article.published_at.desc()")

    __table_args__ = (
        Index("ix_stories_last_published", "last_published"),
        Index("ix_stories_category", "category"),
    )

    @property
    def topic_list(self) -> List[str]:
        return _json_list(self.topics)


class StoryLink(Base):
    """What the reader said about two stories. See links.py."""
    __tablename__ = "story_links"

    id = Column(Integer, primary_key=True)
    story_a = Column(Integer, ForeignKey("stories.id"), nullable=False)  # the lower number
    story_b = Column(Integer, ForeignKey("stories.id"), nullable=False)
    kind = Column(String(20), nullable=False)
    created_at = Column(DateTime, default=utcnow)

    __table_args__ = (Index("ix_story_links_pair", "story_a", "story_b", unique=True), Index("ix_story_links_b", "story_b"))


class Run(Base):
    """One pass of the pipeline, kept so a silent failure is visible later."""
    __tablename__ = "runs"

    id = Column(Integer, primary_key=True)
    started_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime)
    trigger = Column(String(20))  # scheduled, manual, web
    status = Column(String(20))   # running, ok, partial, failed
    stage = Column(String(50))
    new_articles = Column(Integer, default=0)
    stories_updated = Column(Integer, default=0)
    problems = Column(Text)  # JSON list of plain sentences
    details = Column(Text)   # JSON: per-source results, counts, token use

    __table_args__ = (Index("ix_runs_started_at", "started_at"),)

    @property
    def problem_list(self) -> List[str]:
        return _json_list(self.problems)

    @property
    def detail_dict(self) -> dict:
        try:
            return json.loads(self.details) if self.details else {}
        except ValueError:
            return {}


class Brief(Base):
    __tablename__ = "briefs"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow)
    hours = Column(Integer)
    overview = Column(Text)
    story_ids = Column(Text)
    related = Column(Text)  # stories shown as one entry: [{stories, headline, summary, why_it_matters}]

    @property
    def story_id_list(self) -> List[int]:
        return _json_list(self.story_ids)

    @property
    def related_list(self) -> List[dict]:
        return _json_list(self.related)


class WatchItem(Base):
    """Something the user follows, found by its search phrases."""
    __tablename__ = "watch_items"

    id = Column(String(20), primary_key=True)
    name = Column(String(200), nullable=False)
    category = Column(String(50))
    phrases = Column(Text, nullable=False)  # JSON list
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    matches = relationship("WatchMatch", cascade="all, delete-orphan")

    @property
    def phrase_list(self) -> List[str]:
        return _json_list(self.phrases)


class WatchMatch(Base):
    __tablename__ = "watch_matches"

    watch_id = Column(String(20), ForeignKey("watch_items.id"), primary_key=True)
    article_id = Column(Integer, ForeignKey("articles.id"), primary_key=True)

    __table_args__ = (Index("ix_watch_matches_article_id", "article_id"),)


# Labels the old fetchers stored as a category, mapped to today's topics.
_OLD_CATEGORIES = {
    "us news": "society", "world news": "general", "australia news": "society", "uk news": "society",
    "football": "sports", "sport": "sports", "stage": "entertainment", "television & radio": "entertainment",
    "film": "entertainment", "music": "entertainment", "culture": "entertainment", "games": "entertainment",
    "art and design": "entertainment", "books": "entertainment", "fashion": "society", "food": "society",
    "life and style": "society", "opinion": "general", "money": "economics", "media": "business",
    "news": "general", "wellness": "health", "global development": "society",
}


class Database:
    """Opens the database, creating or upgrading it when needed."""

    def __init__(self, path=None):
        self.path = Path(path) if path else paths.db_path()
        self.engine = create_engine(f"sqlite:///{self.path}")
        event.listen(self.engine, "connect", self._on_connect)
        self._sessions = sessionmaker(bind=self.engine)

    @staticmethod
    def _on_connect(connection, _record):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=15000")

    def session(self) -> Session:
        return self._sessions()

    @contextmanager
    def scope(self):
        """A session that commits on success and rolls back on error."""
        session = self.session()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    def version(self) -> int:
        with self.engine.connect() as connection:
            return connection.execute(text("PRAGMA user_version")).scalar()

    def prepare(self) -> Optional[Path]:
        """Create or upgrade the schema. Returns the backup made first, if any.

        Upgrades only ever add tables, columns and indexes, and tidy labels; no
        article is removed.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existed = self.path.exists() and self.path.stat().st_size > 0
        if existed and self.version() >= SCHEMA_VERSION:
            return None
        backup = self.backup("before-upgrade") if existed else None
        Base.metadata.create_all(self.engine)
        self._add_missing_columns()
        self._add_missing_indexes()
        with self.engine.begin() as connection:
            self._migrate_data(connection)
            connection.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
        return backup

    def backup(self, label: str) -> Path:
        """Copy the live database safely, even while it is in use."""
        folder = self.path.parent / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / f"{self.path.stem}-{utcnow():%Y%m%d-%H%M%S}-{label}.db"
        source, copy = sqlite3.connect(self.path), sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()
        return target

    def _add_missing_columns(self):
        inspector = inspect(self.engine)
        with self.engine.begin() as connection:
            for table in Base.metadata.sorted_tables:
                have = {column["name"] for column in inspector.get_columns(table.name)}
                for column in table.columns:
                    if column.name not in have:
                        kind = column.type.compile(self.engine.dialect)
                        connection.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {kind}'))

    def _add_missing_indexes(self):
        inspector = inspect(self.engine)
        for table in Base.metadata.sorted_tables:
            have = {index["name"] for index in inspector.get_indexes(table.name)}
            for index in table.indexes:
                if index.name not in have:
                    index.create(bind=self.engine)

    @staticmethod
    def _migrate_data(connection):
        connection.execute(text("UPDATE articles SET country = lower(country) WHERE country != lower(country)"))
        connection.execute(text("UPDATE articles SET country = 'gb' WHERE country = 'uk'"))
        connection.execute(text("UPDATE articles SET category = lower(category) WHERE category != lower(category)"))
        for old, new in _OLD_CATEGORIES.items():
            connection.execute(text("UPDATE articles SET category = :new WHERE category = :old"),
                               {"old": old, "new": new})
