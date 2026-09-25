"""Article processing, geo-tagging, and deduplication."""

import hashlib
import json
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from sqlalchemy.orm import Session
from .database import Article, Translation, Summary
try:
    from .topic_detector_enhanced import EnhancedTopicDetector as TopicDetector
except ImportError:
    from .topic_detector import TopicDetector
from .location_extractor import LocationExtractor
from .deduplication import ArticleDeduplicator


class ArticleProcessor:
    """Processes articles: deduplication, geo-tagging, and storage."""

    # Country to region mapping for geo-tagging
    COUNTRY_COORDINATES = {
        'us': (37.0902, -95.7129),  # United States
        'gb': (55.3781, -3.4360),   # United Kingdom
        'ca': (56.1304, -106.3468), # Canada
        'au': (-25.2744, 133.7751), # Australia
        'de': (51.1657, 10.4515),   # Germany
        'fr': (46.2276, 2.2137),    # France
        'jp': (36.2048, 138.2529),  # Japan
        'in': (20.5937, 78.9629),   # India
        'cn': (35.8617, 104.1954),  # China
        'br': (-14.2350, -51.9253), # Brazil
        'mx': (23.6345, -102.5528), # Mexico
        'it': (41.8719, 12.5674),   # Italy
        'es': (40.4637, -3.7492),   # Spain
        'ru': (61.5240, 105.3188),  # Russia
        'kr': (35.9078, 127.7669),  # South Korea
        'ar': (-38.4161, -63.6167), # Argentina
        'za': (-30.5595, 22.9375),  # South Africa
        'ng': (9.0820, 8.6753),     # Nigeria
        'eg': (26.8206, 30.8025),   # Egypt
        'tr': (38.9637, 35.2433),   # Turkey
        'sa': (23.8859, 45.0792),   # Saudi Arabia
        'ae': (23.4241, 53.8478),   # UAE
        'nl': (52.1326, 5.2913),    # Netherlands
        'be': (50.5039, 4.4699),    # Belgium
        'se': (60.1282, 18.6435),   # Sweden
        'no': (60.4720, 8.4689),    # Norway
        'pl': (51.9194, 19.1451),   # Poland
        'th': (15.8700, 100.9925),  # Thailand
        'id': (-0.7893, 113.9213),  # Indonesia
        'ph': (12.8797, 121.7740),  # Philippines
        'my': (4.2105, 101.9758),   # Malaysia
        'sg': (1.3521, 103.8198),   # Singapore
        'nz': (-40.9006, 174.8860), # New Zealand
        'ie': (53.1424, -7.6921),   # Ireland
        'pt': (39.3999, -8.2245),   # Portugal
        'gr': (39.0742, 21.8243),   # Greece
        'cz': (49.8175, 15.4730),   # Czech Republic
        'hu': (47.1625, 19.5033),   # Hungary
        'ro': (45.9432, 24.9668),   # Romania
        'ua': (48.3794, 31.1656),   # Ukraine
        'il': (31.0461, 34.8516),   # Israel
        've': (6.4238, -66.5897),   # Venezuela
        'co': (4.5709, -74.2973),   # Colombia
        'cl': (-35.6751, -71.5430), # Chile
        'pe': (-9.1900, -75.0152),  # Peru
        'at': (47.5162, 14.5501),   # Austria
        'ch': (46.8182, 8.2275),    # Switzerland
        'dk': (56.2639, 9.5018),    # Denmark
        'fi': (61.9241, 25.7482),   # Finland
    }

    def __init__(self, session: Session, extract_locations: bool = True, extract_entities: bool = False, analyze_sentiment: bool = False, auto_translate: bool = True, auto_cluster: bool = False):
        """Initialize processor with database session.

        Args:
            session: SQLAlchemy session
            extract_locations: Whether to extract locations from articles
            extract_entities: Whether to extract and track entities (requires spaCy)
            analyze_sentiment: Whether to analyze sentiment (requires vaderSentiment)
            auto_translate: Whether to automatically translate non-English articles
            auto_cluster: Whether to automatically cluster articles (requires scikit-learn)
        """
        self.session = session
        self.topic_detector = TopicDetector()
        self.location_extractor = LocationExtractor() if extract_locations else None
        self.deduplicator = ArticleDeduplicator(similarity_threshold=0.75)
        self.auto_translate = auto_translate
        self.auto_cluster = auto_cluster

        # Entity tracking (optional, requires spaCy)
        self.entity_tracker = None
        if extract_entities:
            try:
                from .entity_tracker import EntityTracker
                self.entity_tracker = EntityTracker(session)
            except ImportError:
                import logging
                logging.warning("Entity extraction unavailable: spaCy not installed")

        # Sentiment analysis (optional, requires vaderSentiment)
        self.sentiment_analyzer = None
        if analyze_sentiment:
            try:
                from .sentiment_analyzer import SentimentAnalyzer
                self.sentiment_analyzer = SentimentAnalyzer(method='vader')
            except ImportError:
                import logging
                logging.warning("Sentiment analysis unavailable: vaderSentiment not installed")

        # Article clustering (optional, requires scikit-learn)
        self.article_clusterer = None
        if auto_cluster:
            try:
                from .database import DatabaseManager
                from .clustering import ArticleClusterer
                # Create a temporary db manager for the clusterer
                db_manager = DatabaseManager(db_path='terraintel.db')
                self.article_clusterer = ArticleClusterer(db_manager)
            except ImportError:
                import logging
                logging.warning("Article clustering unavailable: scikit-learn not installed")

    def process_articles(
        self,
        articles: List[Dict],
        detect_duplicates: bool = True,
        detect_topics: bool = True
    ) -> Tuple[int, int]:
        """
        Process a batch of articles: deduplicate, detect topics, and store.

        Args:
            articles: List of article dictionaries
            detect_duplicates: Whether to check for duplicates
            detect_topics: Whether to detect topics automatically

        Returns:
            Tuple of (new_articles_count, duplicate_count)
        """
        new_count = 0
        duplicate_count = 0

        # Bulk duplicate checking - single query instead of N queries
        existing_hashes = set()
        if detect_duplicates:
            url_hashes = [article['url_hash'] for article in articles]
            existing_articles = self.session.query(Article.url_hash).filter(
                Article.url_hash.in_(url_hashes)
            ).all()
            existing_hashes = {hash_tuple[0] for hash_tuple in existing_articles}

        # Prepare batch insert data
        articles_to_insert = []

        for article_data in articles:
            if detect_duplicates and article_data['url_hash'] in existing_hashes:
                duplicate_count += 1
                continue

            # Add geo-coordinates if country is available
            if article_data.get('country'):
                coords = self.get_country_coordinates(article_data['country'])
                if coords:
                    article_data['latitude'] = coords[0]
                    article_data['longitude'] = coords[1]

            # Detect topics if enabled and not already set
            if detect_topics:
                detected_topics = self.topic_detector.detect_topics(
                    title=article_data.get('title', ''),
                    description=article_data.get('description', ''),
                    content=article_data.get('content', '')
                )

                # Store topics as JSON string
                if detected_topics:
                    article_data['topics'] = json.dumps(detected_topics)

                # Set primary category if not already set
                if not article_data.get('category'):
                    primary_topic = self.topic_detector.get_primary_topic(
                        title=article_data.get('title', ''),
                        description=article_data.get('description', ''),
                        content=article_data.get('content', '')
                    )
                    article_data['category'] = primary_topic

            # Extract city and state/region if not already set
            if self.location_extractor and article_data.get('country'):
                if not article_data.get('city') and not article_data.get('state'):
                    location = self.location_extractor.extract_location(
                        title=article_data.get('title', ''),
                        description=article_data.get('description', ''),
                        content=article_data.get('content', ''),
                        country=article_data.get('country')
                    )

                    if location.get('city'):
                        article_data['city'] = location['city']
                    if location.get('state'):
                        article_data['state'] = location['state']

            articles_to_insert.append(article_data)
            new_count += 1

        # Bulk insert all articles at once
        if articles_to_insert:
            self.session.bulk_insert_mappings(Article, articles_to_insert)
            self.session.commit()

            # Auto-translate non-English articles (if enabled)
            if self.auto_translate:
                self._auto_translate_articles(articles_to_insert)

            # Extract entities from newly inserted articles (if enabled)
            if self.entity_tracker:
                self._extract_entities_from_articles(articles_to_insert)

            # Analyze sentiment for newly inserted articles (if enabled)
            if self.sentiment_analyzer:
                self._analyze_sentiment_for_articles(articles_to_insert)

            # Cluster articles if auto-clustering is enabled
            if self.article_clusterer and len(articles_to_insert) >= 2:
                self._cluster_new_articles(articles_to_insert)

        return new_count, duplicate_count

    def _extract_entities_from_articles(self, articles: List[Dict]):
        """
        Extract entities from articles after they're inserted.

        Args:
            articles: List of article dictionaries that were just inserted
        """
        # Get article IDs for the newly inserted articles
        url_hashes = [article['url_hash'] for article in articles]
        inserted_articles = self.session.query(Article).filter(
            Article.url_hash.in_(url_hashes)
        ).all()

        # Extract entities from each article
        for article in inserted_articles:
            try:
                self.entity_tracker.process_article_entities(
                    article_id=article.id,
                    title=article.title or '',
                    description=article.description,
                    content=article.content
                )
            except Exception as e:
                # Rollback on error to keep session usable
                self.session.rollback()
                import logging
                logging.debug(f"Failed to extract entities from article {article.id}: {e}")

    def _analyze_sentiment_for_articles(self, articles: List[Dict]):
        """
        Analyze sentiment for articles after they're inserted.

        Args:
            articles: List of article dictionaries that were just inserted
        """
        # Get article IDs for the newly inserted articles
        url_hashes = [article['url_hash'] for article in articles]
        inserted_articles = self.session.query(Article).filter(
            Article.url_hash.in_(url_hashes)
        ).all()

        # Analyze sentiment for each article
        for article in inserted_articles:
            try:
                sentiment_data = self.sentiment_analyzer.analyze_article_with_entities(
                    article_id=article.id,
                    session=self.session,
                    title=article.title or '',
                    description=article.description,
                    content=article.content
                )

                # Store sentiment analysis
                self.sentiment_analyzer.store_sentiment_analysis(
                    self.session,
                    article.id,
                    sentiment_data
                )
            except Exception as e:
                # Rollback on error to keep session usable
                self.session.rollback()
                import logging
                logging.debug(f"Failed to analyze sentiment for article {article.id}: {e}")

    def _cluster_new_articles(self, articles: List[Dict]):
        """
        Cluster newly inserted articles with recent articles.

        Args:
            articles: List of article dictionaries that were just inserted
        """
        import logging
        try:
            # Get recently inserted articles (last 24 hours) to cluster with new ones
            from datetime import timedelta
            cutoff_time = datetime.utcnow() - timedelta(hours=24)

            recent_articles = self.session.query(Article).filter(
                Article.fetched_at >= cutoff_time
            ).all()

            if len(recent_articles) >= 2:
                logging.info(f"Clustering {len(recent_articles)} recent articles (including {len(articles)} new)")

                # Cluster using embeddings for better accuracy
                clusters = self.article_clusterer.cluster_articles_embeddings(
                    recent_articles,
                    eps=0.4,
                    min_samples=2
                )

                # Filter to multi-article clusters only
                multi_article_clusters = [c for c in clusters if len(c) >= 2]

                if multi_article_clusters:
                    logging.info(f"Found {len(multi_article_clusters)} article clusters")
                    self.article_clusterer.save_clusters(multi_article_clusters, method='embeddings')

        except Exception as e:
            # Rollback on error to keep session usable
            self.session.rollback()
            import logging
            logging.debug(f"Failed to cluster articles: {e}")

    def _auto_translate_articles(self, articles: List[Dict]):
        """
        Automatically detect and translate non-English articles.

        Args:
            articles: List of article dictionaries that were just inserted
        """
        from .translator import LanguageService
        from .database import Translation
        import logging

        # Initialize language service
        lang_service = LanguageService()

        # Get article IDs for the newly inserted articles
        url_hashes = [article['url_hash'] for article in articles]
        inserted_articles = self.session.query(Article).filter(
            Article.url_hash.in_(url_hashes)
        ).all()

        for article in inserted_articles:
            try:
                # Detect language from title
                detected_lang = None
                if article.title and len(article.title.strip()) >= 10:
                    detected_lang = lang_service.detect_language(article.title)

                # Try description if title detection fails
                if not detected_lang and article.description and len(article.description.strip()) >= 10:
                    detected_lang = lang_service.detect_language(article.description)

                # Skip if detection failed or already English
                if not detected_lang or detected_lang == 'en':
                    continue

                # Check if translation already exists
                existing = self.session.query(Translation).filter_by(
                    article_id=article.id
                ).first()

                if existing:
                    continue

                logging.info(f"Auto-translating article {article.id} from {detected_lang} to English")

                # Translate title and description
                translated_title = lang_service.translate_text(article.title, target_language='en') if article.title else None
                translated_description = lang_service.translate_text(article.description, target_language='en') if article.description else None

                # Store translation
                translation = Translation(
                    article_id=article.id,
                    target_language='en',
                    title_translated=translated_title,
                    description_translated=translated_description,
                    content_translated=None  # Don't translate full content automatically (too expensive)
                )
                self.session.add(translation)
                self.session.commit()

                logging.info(f"Translated article {article.id} ({detected_lang}→en): {article.title[:50]}... → {translated_title[:50] if translated_title else 'N/A'}...")

            except Exception as e:
                # Rollback on error to keep session usable
                self.session.rollback()
                logging.debug(f"Failed to auto-translate article {article.id}: {e}")

    def is_duplicate(self, url_hash: str) -> bool:
        """
        Check if article already exists in database.

        Args:
            url_hash: SHA256 hash of article URL

        Returns:
            True if duplicate exists
        """
        existing = self.session.query(Article).filter_by(url_hash=url_hash).first()
        return existing is not None

    def get_country_coordinates(self, country_code: str) -> Optional[Tuple[float, float]]:
        """
        Get approximate coordinates for a country.

        Args:
            country_code: 2-letter country code

        Returns:
            Tuple of (latitude, longitude) or None
        """
        return self.COUNTRY_COORDINATES.get(country_code.lower())

    def add_translation(
        self,
        article_id: int,
        target_language: str,
        translations: Dict[str, str]
    ) -> Translation:
        """
        Add translation for an article.

        Args:
            article_id: Article ID
            target_language: Target language code
            translations: Dictionary with translated fields

        Returns:
            Created Translation object
        """
        translation = Translation(
            article_id=article_id,
            target_language=target_language,
            title_translated=translations.get('title_translated'),
            content_translated=translations.get('content_translated'),
            description_translated=translations.get('description_translated')
        )

        self.session.add(translation)
        self.session.commit()
        return translation

    def add_summary(
        self,
        article_id: int,
        summary_text: str,
        language: str,
        method: str = 'extractive'
    ) -> Summary:
        """
        Add summary for an article.

        Args:
            article_id: Article ID
            summary_text: Summary content
            language: Language of the summary
            method: Summarization method used

        Returns:
            Created Summary object
        """
        summary = Summary(
            article_id=article_id,
            language=language,
            summary_text=summary_text,
            summary_method=method
        )

        self.session.add(summary)
        self.session.commit()
        return summary

    def get_articles_by_location(
        self,
        country: Optional[str] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        limit: int = 100
    ) -> List[Article]:
        """
        Retrieve articles filtered by location.

        Args:
            country: Country code
            state: State/province name
            city: City name
            limit: Maximum number of articles

        Returns:
            List of Article objects
        """
        query = self.session.query(Article)

        if country:
            query = query.filter(Article.country == country)
        if state:
            query = query.filter(Article.state == state)
        if city:
            query = query.filter(Article.city == city)

        return query.order_by(Article.published_at.desc()).limit(limit).all()

    def get_articles_by_topics(
        self,
        topics: List[str],
        country: Optional[str] = None,
        limit: int = 100
    ) -> List[Article]:
        """
        Retrieve articles filtered by topics.

        Args:
            topics: List of topics to filter by
            country: Optional country filter
            limit: Maximum number of articles

        Returns:
            List of Article objects
        """
        query = self.session.query(Article)

        if country:
            query = query.filter(Article.country == country)

        # Filter by category (simple approach for MVP)
        if topics:
            # Map common topics to NewsAPI categories
            category_map = {
                'politics': 'general',
                'energy': 'science',
                'defense': 'general',
                'security': 'general',
                'economics': 'business',
                'business': 'business',
                'technology': 'technology',
                'health': 'health',
                'science': 'science',
                'sports': 'sports',
            }

            categories = [category_map.get(topic.lower(), 'general') for topic in topics]
            query = query.filter(Article.category.in_(categories))

        return query.order_by(Article.published_at.desc()).limit(limit).all()

    def get_recent_articles(
        self,
        hours: int = 24,
        country: Optional[str] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        limit: int = 100
    ) -> List[Article]:
        """
        Get articles from the last N hours.

        Args:
            hours: Number of hours to look back
            country: Optional country filter
            state: Optional state/region filter
            city: Optional city filter
            limit: Maximum number of articles

        Returns:
            List of Article objects
        """
        from datetime import timedelta

        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        query = self.session.query(Article).filter(Article.published_at >= cutoff_time)

        if country:
            query = query.filter(Article.country == country)
        if state:
            query = query.filter(Article.state == state)
        if city:
            query = query.filter(Article.city == city)

        return query.order_by(Article.published_at.desc()).limit(limit).all()

    def rank_by_relevance(
        self,
        articles: List[Article],
        topics: Optional[List[str]] = None,
        deduplicate: bool = True
    ) -> List[Article]:
        """
        Rank articles by relevance and freshness, removing duplicates.

        Args:
            articles: List of articles to rank
            topics: List of preferred topics
            deduplicate: Whether to remove duplicate stories (default: True)

        Returns:
            Ranked list of unique articles
        """
        # First deduplicate if requested
        if deduplicate:
            articles = self.deduplicator.deduplicate_articles(articles)

        scored_articles = []

        for article in articles:
            score = 0

            # Significance score - MOST IMPORTANT (prioritize major news)
            significance = self._calculate_significance(article)
            score += significance * 100  # High weight for significance

            # Duplicate count score - stories covered by multiple sources rank higher
            duplicate_count = getattr(article, 'duplicate_count', 1)
            if duplicate_count > 1:
                # Logarithmic boost to avoid over-weighting
                import math
                duplicate_boost = math.log(duplicate_count) * 50
                score += duplicate_boost

            # Freshness score (newer = higher, but less important than significance)
            if article.published_at:
                hours_old = (datetime.utcnow() - article.published_at).total_seconds() / 3600
                freshness_score = max(0, 100 - hours_old)
                score += freshness_score * 0.3  # Reduced weight

            # Topic relevance score
            if topics and article.category:
                if article.category in topics:
                    score += 30

            scored_articles.append((score, article))

        # Sort by score descending
        scored_articles.sort(key=lambda x: x[0], reverse=True)

        return [article for score, article in scored_articles]

    def _calculate_significance(self, article: Article) -> float:
        """
        Calculate article significance score (0-1 scale).

        Prioritizes national/international news over local stories.

        Args:
            article: Article to score

        Returns:
            Significance score (0.0 to 1.0)
        """
        import re

        score = 0.5  # Base score

        # Get article text for analysis
        text = (article.title or '') + ' ' + (article.description or '')
        text_lower = text.lower()

        # GEOPOLITICAL SIGNIFICANCE INDICATORS (highest priority)
        geopolitical_keywords = [
            # International relations & diplomacy
            'diplomatic', 'diplomacy', 'foreign policy', 'bilateral', 'multilateral',
            'summit', 'talks', 'negotiation', 'treaty', 'alliance', 'coalition',
            'nato', 'european union', 'united nations', 'un security council', 'g7', 'g20',
            'peace talks', 'peace deal', 'peace agreement', 'mediator', 'mediation',

            # Global conflicts & tensions
            'conflict', 'war', 'military action', 'invasion', 'occupation', 'ceasefire',
            'territorial', 'border dispute', 'sovereignty', 'annexation',
            'coup', 'regime change', 'sanctions', 'embargo', 'blockade',
            'hamas', 'hezbollah', 'gaza', 'west bank', 'palestinian', 'hostages',

            # Major world powers & regions
            'china', 'russia', 'united states', 'european union', 'middle east',
            'taiwan', 'ukraine', 'israel', 'iran', 'north korea', 'south korea',
            'india', 'pakistan', 'nato', 'brics', 'egypt', 'saudi arabia', 'turkey',

            # Strategic resources & trade
            'oil prices', 'energy crisis', 'supply chain', 'trade war', 'tariffs',
            'economic sanctions', 'strategic reserve', 'critical minerals', 'semiconductor',

            # Global security threats
            'terrorism', 'nuclear', 'cyber attack', 'espionage', 'intelligence',
            'weapon', 'missile test', 'military exercises', 'defense pact',
            'humanitarian crisis', 'refugee crisis', 'civilians', 'war crimes'
        ]

        # HIGH SIGNIFICANCE INDICATORS (government, policy, major events)
        high_significance_keywords = [
            # Government/Politics (national level)
            'president', 'congress', 'senate', 'house of representatives', 'supreme court',
            'federal', 'national guard', 'white house', 'administration', 'executive order',
            'legislation', 'bill passed', 'lawsuit', 'governor', 'attorney general',

            # International
            'international', 'foreign', 'embassy',

            # Major events
            'declares', 'announces', 'emergency', 'crisis', 'investigation', 'charges filed',
            'ruling', 'verdict', 'settlement', 'deployed', 'military', 'court orders',

            # Economy (major)
            'market', 'economy', 'inflation', 'federal reserve', 'unemployment', 'gdp',
            'stock market', 'recession', 'interest rate',

            # Disasters/Major incidents
            'disaster', 'storm', 'hurricane', 'earthquake', 'fire', 'evacuation',
            'casualties', 'death toll', 'injured'
        ]

        # LOW SIGNIFICANCE INDICATORS (local/minor stories)
        low_significance_keywords = [
            'restaurant', 'opens', 'opening', 'closes', 'closing', 'ribbon cutting',
            'local business', 'shop', 'store', 'cafe', 'bar', 'menu', 'food',
            'concert', 'festival', 'event', 'celebration', 'party',
            'minor', 'small', 'neighborhood', 'community center',
            'fundraiser', 'charity event', 'bake sale',
            'school play', 'local artist', 'exhibition',
            # Fashion/Retail indicators
            'collection debuts', 'fashion collection', 'clothing line', 'capsule',
            'menswear', 'womenswear', 'wardrobe', 'tailoring', 'garment',
            'heritage craftsmanship', 'collaboration merges', 'unveiled their latest',
            'reimagine', 'design philosophies', 'fashion brand',
            # Product launches (non-tech)
            'new flavor', 'limited edition', 'exclusive release', 'now available',
            # Hyper-local incidents
            'missing person', 'missing woman', 'missing man', 'missing child',
            'last seen', 'police are asking', 'authorities are asking',
            'call police', 'contact police', 'if you have information',
            'local authorities', 'car accident', 'traffic incident', 'fender bender',
            'house fire', 'apartment fire', 'power outage', 'water main break',
            'school district', 'high school', 'middle school', 'elementary school',
            'little league', 'youth sports', 'local team',
            # Shopping/Deals/Product promotions
            'in my basket', 'going to buy', 'at a discount', 'on sale', 'deal of the day',
            'prime day', 'black friday', 'cyber monday', 'best deals', 'price drop',
            'shopping guide', 'buying guide', 'best buy', 'product review',
            'unboxing', 'hands-on', 'first impressions', 'worth buying'
        ]

        # Count GEOPOLITICAL significance matches (HIGHEST PRIORITY)
        geopolitical_matches = sum(1 for keyword in geopolitical_keywords if keyword in text_lower)
        if geopolitical_matches >= 3:
            score += 0.6  # Very high boost for multiple geopolitical indicators
        elif geopolitical_matches >= 2:
            score += 0.5
        elif geopolitical_matches >= 1:
            score += 0.35

        # Count high significance matches
        high_matches = sum(1 for keyword in high_significance_keywords if keyword in text_lower)
        if high_matches >= 3:
            score += 0.4
        elif high_matches >= 2:
            score += 0.3
        elif high_matches >= 1:
            score += 0.2

        # Penalize low significance matches
        low_matches = sum(1 for keyword in low_significance_keywords if keyword in text_lower)
        if low_matches >= 2:
            score -= 0.4
        elif low_matches >= 1:
            score -= 0.2

        # Category-based significance
        if article.category:
            high_significance_categories = ['politics', 'law', 'defense', 'security', 'economics']
            low_significance_categories = ['entertainment', 'sports']

            if article.category.lower() in high_significance_categories:
                score += 0.15
            elif article.category.lower() in low_significance_categories:
                score -= 0.15

        # Scope indicators - heavily penalize city-specific stories
        if article.city:
            # Has specific city - this is a local story, not national news
            score -= 0.35

            # Extra penalty if it's a local source (city name in source)
            if article.source_name and article.city.lower() in article.source_name.lower():
                score -= 0.25  # e.g., "foxsanantonio" for San Antonio stories

        # Source credibility - penalize fashion/lifestyle/shopping sources
        if article.source_name:
            source_lower = article.source_name.lower()

            # Fashion/lifestyle sources
            lifestyle_sources = [
                'dope', 'vogue', 'gq', 'esquire', 'complex', 'hypebeast',
                'fashionista', 'style', 'elle', 'cosmopolitan', 'glamour'
            ]
            if any(keyword in source_lower for keyword in lifestyle_sources):
                score -= 0.3

            # Shopping/deals/tech review sites
            shopping_sources = [
                'makeuseof', 'deals', 'slickdeals', 'techbargains', 'dealnews',
                'wirecutter', 'engadget', 'gizmodo', 'lifehacker', 'cnet deals',
                'tom\'s guide', 'pcmag', 'zdnet deals'
            ]
            if any(keyword in source_lower for keyword in shopping_sources):
                score -= 0.35

            # Penalize local TV/radio stations
            local_source_indicators = ['fox', 'abc', 'nbc', 'cbs', 'kxxx', 'wxxx']
            # Only penalize if source has city-specific naming pattern
            if article.city and any(indicator in source_lower for indicator in local_source_indicators):
                if len(article.source_name) < 20:  # Short names like "foxsanantonio"
                    score -= 0.15

        # All caps words often indicate major news
        all_caps_words = re.findall(r'\b[A-Z]{2,}\b', article.title or '')
        if len(all_caps_words) >= 2:
            score += 0.1

        # Clamp score between 0 and 1
        return max(0.0, min(1.0, score))

    def get_article_by_id(self, article_id: int) -> Optional[Article]:
        """
        Retrieve a single article by its ID.

        Args:
            article_id: The article ID

        Returns:
            Article object or None if not found
        """
        return self.session.query(Article).filter(Article.id == article_id).first()

    @staticmethod
    def get_article_topics(article: Article) -> List[str]:
        """
        Get list of topics for an article.

        Args:
            article: Article object

        Returns:
            List of topic strings
        """
        if article.topics:
            try:
                return json.loads(article.topics)
            except (json.JSONDecodeError, TypeError):
                return []
        return []

    def filter_by_topic(
        self,
        articles: List[Article],
        topic: str
    ) -> List[Article]:
        """
        Filter articles by a specific topic.

        Args:
            articles: List of articles to filter
            topic: Topic to filter by (e.g., 'security', 'politics')

        Returns:
            List of articles containing the specified topic
        """
        filtered = []
        topic_lower = topic.lower()

        for article in articles:
            # Check if topic is in category
            if article.category and article.category.lower() == topic_lower:
                filtered.append(article)
                continue

            # Check if topic is in topics list
            article_topics = self.get_article_topics(article)
            if any(t.lower() == topic_lower for t in article_topics):
                filtered.append(article)

        return filtered

    def filter_excluded_topics(
        self,
        articles: List[Article],
        excluded_topics: List[str]
    ) -> List[Article]:
        """
        Filter out articles with excluded topics.

        Args:
            articles: List of articles to filter
            excluded_topics: List of topics to exclude

        Returns:
            List of articles without excluded topics
        """
        if not excluded_topics:
            return articles

        filtered = []
        excluded_lower = [t.lower() for t in excluded_topics]

        for article in articles:
            # Check if category is excluded
            if article.category and article.category.lower() in excluded_lower:
                continue

            # Check if any topic tag is excluded
            article_topics = self.get_article_topics(article)
            if any(t.lower() in excluded_lower for t in article_topics):
                continue

            # Article doesn't have any excluded topics
            filtered.append(article)

        return filtered
