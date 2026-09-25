"""Configuration management for TerraIntel."""

import os
from typing import Optional, List, Dict
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from .database import UserPreference
import json


class Config:
    """Manages application configuration and user preferences."""

    def __init__(self, session: Optional[Session] = None):
        """Initialize configuration."""
        # Load environment variables
        load_dotenv()

        self.session = session
        self._cache = {}

    # Environment-based settings
    @property
    def newsapi_key(self) -> Optional[str]:
        """Get NewsAPI key from environment."""
        return os.getenv('NEWSAPI_KEY')

    @property
    def mediastack_key(self) -> Optional[str]:
        """Get Mediastack API key from environment."""
        return os.getenv('MEDIASTACK_API_KEY')

    @property
    def guardian_key(self) -> Optional[str]:
        """Get Guardian API key from environment."""
        return os.getenv('GUARDIAN_API_KEY')

    @property
    def newsdata_key(self) -> Optional[str]:
        """Get NewsData.io API key from environment."""
        return os.getenv('NEWSDATA_API_KEY')

    @property
    def openai_key(self) -> Optional[str]:
        """Get OpenAI API key from environment."""
        return os.getenv('OPENAI_API_KEY')

    @property
    def anthropic_key(self) -> Optional[str]:
        """Get Anthropic API key from environment."""
        return os.getenv('ANTHROPIC_API_KEY')

    @property
    def deepl_key(self) -> Optional[str]:
        """Get DeepL API key from environment."""
        return os.getenv('DEEPL_API_KEY')

    # User preferences (stored in database)
    def get_preference(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """
        Get user preference from database.

        Args:
            key: Preference key
            default: Default value if not found

        Returns:
            Preference value or default
        """
        if not self.session:
            return default

        # Check cache first
        if key in self._cache:
            return self._cache[key]

        pref = self.session.query(UserPreference).filter_by(key=key).first()
        if pref:
            self._cache[key] = pref.value
            return pref.value

        return default

    def set_preference(self, key: str, value: str) -> None:
        """
        Set user preference in database.

        Args:
            key: Preference key
            value: Preference value
        """
        if not self.session:
            return

        pref = self.session.query(UserPreference).filter_by(key=key).first()

        if pref:
            pref.value = value
        else:
            pref = UserPreference(key=key, value=value)
            self.session.add(pref)

        self.session.commit()
        self._cache[key] = value

    def get_preferred_language(self) -> str:
        """Get user's preferred language."""
        env_lang = os.getenv('PREFERRED_LANGUAGE', 'en')
        return self.get_preference('preferred_language', env_lang)

    def set_preferred_language(self, language: str) -> None:
        """Set user's preferred language."""
        self.set_preference('preferred_language', language)

    def get_topics(self) -> List[str]:
        """Get user's topics of interest."""
        env_topics = os.getenv('DEFAULT_TOPICS', 'politics,energy,defense,economics,security')
        topics_str = self.get_preference('topics', env_topics)
        return [t.strip() for t in topics_str.split(',') if t.strip()]

    def set_topics(self, topics: List[str]) -> None:
        """Set user's topics of interest."""
        topics_str = ','.join(topics)
        self.set_preference('topics', topics_str)

    def add_topic(self, topic: str) -> None:
        """Add a topic to user interests."""
        topics = self.get_topics()
        if topic not in topics:
            topics.append(topic)
            self.set_topics(topics)

    def remove_topic(self, topic: str) -> None:
        """Remove a topic from user interests."""
        topics = self.get_topics()
        if topic in topics:
            topics.remove(topic)
            self.set_topics(topics)

    def get_countries(self) -> List[str]:
        """Get user's countries of interest."""
        countries_str = self.get_preference('countries', 'us')
        return [c.strip() for c in countries_str.split(',') if c.strip()]

    def set_countries(self, countries: List[str]) -> None:
        """Set user's countries of interest."""
        countries_str = ','.join(countries)
        self.set_preference('countries', countries_str)

    def add_country(self, country: str) -> None:
        """Add a country to user interests."""
        countries = self.get_countries()
        if country not in countries:
            countries.append(country)
            self.set_countries(countries)

    def remove_country(self, country: str) -> None:
        """Remove a country from user interests."""
        countries = self.get_countries()
        if country in countries:
            countries.remove(country)
            self.set_countries(countries)

    def get_max_articles_per_fetch(self) -> int:
        """Get maximum articles to fetch per country."""
        return int(self.get_preference('max_articles_per_fetch', '50'))

    def set_max_articles_per_fetch(self, count: int) -> None:
        """Set maximum articles to fetch per country."""
        self.set_preference('max_articles_per_fetch', str(count))

    def get_brief_size(self) -> int:
        """Get number of articles to show in brief."""
        return int(self.get_preference('brief_size', '20'))

    def set_brief_size(self, size: int) -> None:
        """Set number of articles to show in brief."""
        self.set_preference('brief_size', str(size))

    def get_summary_sentences(self) -> int:
        """Get number of sentences per summary."""
        return int(self.get_preference('summary_sentences', '5'))

    def set_summary_sentences(self, count: int) -> None:
        """Set number of sentences per summary."""
        self.set_preference('summary_sentences', str(count))

    def get_default_hours(self) -> int:
        """Get default hours to look back for brief."""
        return int(self.get_preference('default_hours', '24'))

    def set_default_hours(self, hours: int) -> None:
        """Set default hours to look back for brief."""
        self.set_preference('default_hours', str(hours))

    def get_excluded_topics(self) -> List[str]:
        """Get user's excluded topics."""
        excluded_str = self.get_preference('excluded_topics', '')
        if not excluded_str:
            return []
        return [t.strip() for t in excluded_str.split(',') if t.strip()]

    def set_excluded_topics(self, topics: List[str]) -> None:
        """Set user's excluded topics."""
        topics_str = ','.join(topics)
        self.set_preference('excluded_topics', topics_str)

    def add_excluded_topic(self, topic: str) -> None:
        """Add a topic to exclusion list."""
        topics = self.get_excluded_topics()
        if topic not in topics:
            topics.append(topic)
            self.set_excluded_topics(topics)

    def remove_excluded_topic(self, topic: str) -> None:
        """Remove a topic from exclusion list."""
        topics = self.get_excluded_topics()
        if topic in topics:
            topics.remove(topic)
            self.set_excluded_topics(topics)

    def get_all_preferences(self) -> Dict[str, str]:
        """Get all user preferences."""
        if not self.session:
            return {}

        prefs = self.session.query(UserPreference).all()
        return {pref.key: pref.value for pref in prefs}

    def validate_api_keys(self) -> Dict[str, bool]:
        """
        Check which API keys are configured.

        Returns:
            Dictionary of API key availability
        """
        return {
            'newsapi': bool(self.newsapi_key),
            'mediastack': bool(self.mediastack_key),
            'guardian': bool(self.guardian_key),
            'newsdata': bool(self.newsdata_key),
            'openai': bool(self.openai_key),
            'anthropic': bool(self.anthropic_key),
            'deepl': bool(self.deepl_key),
        }

    def get_max_db_size_mb(self) -> int:
        """Get maximum database size in MB."""
        return int(self.get_preference('max_db_size_mb', '2048'))

    def set_max_db_size_mb(self, size_mb: int) -> None:
        """Set maximum database size in MB."""
        self.set_preference('max_db_size_mb', str(size_mb))

    def get_cleanup_keep_days(self) -> int:
        """Get number of days to keep articles."""
        return int(self.get_preference('cleanup_keep_days', '90'))

    def set_cleanup_keep_days(self, days: int) -> None:
        """Set number of days to keep articles."""
        self.set_preference('cleanup_keep_days', str(days))

    def get_auto_fetch_enabled(self) -> bool:
        """Check if auto-fetch is enabled."""
        return self.get_preference('auto_fetch_enabled', 'false').lower() == 'true'

    def set_auto_fetch_enabled(self, enabled: bool) -> None:
        """Enable or disable auto-fetch."""
        self.set_preference('auto_fetch_enabled', 'true' if enabled else 'false')

    def get_configurable_fields(self) -> Dict[str, Dict[str, str]]:
        """
        Get list of all configurable fields with descriptions.

        Returns:
            Dictionary mapping field names to their metadata
        """
        return {
            'preferred_language': {
                'description': 'Target language for translations',
                'type': 'string',
                'default': 'en',
                'example': 'terraintel config preferred_language es'
            },
            'topics': {
                'description': 'Comma-separated list of topics for ranking priority',
                'type': 'list',
                'default': 'politics,energy,defense,economics,security',
                'example': 'terraintel config topics politics,energy,security'
            },
            'excluded_topics': {
                'description': 'Comma-separated list of topics to exclude from briefs',
                'type': 'list',
                'default': 'None',
                'example': 'terraintel config excluded_topics sports,entertainment'
            },
            'countries': {
                'description': 'Comma-separated list of country codes to monitor',
                'type': 'list',
                'default': 'us',
                'example': 'terraintel config countries us,de,jp'
            },
            'brief_size': {
                'description': 'Number of articles to show in brief',
                'type': 'integer',
                'default': '20',
                'example': 'terraintel config brief_size 30'
            },
            'default_hours': {
                'description': 'Default hours to look back for briefs',
                'type': 'integer',
                'default': '24',
                'example': 'terraintel config default_hours 48'
            },
            'summary_sentences': {
                'description': 'Number of sentences per AI summary',
                'type': 'integer',
                'default': '5',
                'example': 'terraintel config summary_sentences 3'
            },
            'max_articles_per_fetch': {
                'description': 'Maximum articles to fetch per country',
                'type': 'integer',
                'default': '50',
                'example': 'terraintel config max_articles_per_fetch 100'
            },
            'max_db_size_mb': {
                'description': 'Maximum database size in MB before auto-cleanup',
                'type': 'integer',
                'default': '2048',
                'example': 'terraintel config max_db_size_mb 5000'
            },
            'cleanup_keep_days': {
                'description': 'Number of days to keep articles before cleanup',
                'type': 'integer',
                'default': '90',
                'example': 'terraintel config cleanup_keep_days 60'
            },
            'auto_fetch_enabled': {
                'description': 'Enable automatic article fetching',
                'type': 'boolean',
                'default': 'false',
                'example': 'terraintel config auto_fetch_enabled true'
            }
        }
