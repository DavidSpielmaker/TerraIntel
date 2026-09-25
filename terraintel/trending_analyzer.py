"""Trending topics analyzer for TerraIntel."""

from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from collections import Counter, defaultdict
import re
from sqlalchemy import create_engine, and_, or_
from sqlalchemy.orm import sessionmaker
from .database import Article


class TrendingAnalyzer:
    """Analyzes trending topics from stored articles."""

    def __init__(self, db_path: str = None):
        """
        Initialize trending analyzer.

        Args:
            db_path: Path to SQLite database
        """
        if db_path is None:
            import os
            db_path = os.path.expanduser('~/.terraintel/terraintel.db')

        self.engine = create_engine(f'sqlite:///{db_path}')
        Session = sessionmaker(bind=self.engine)
        self.session = Session()

    def get_trending_topics(
        self,
        hours: int = 24,
        country: Optional[str] = None,
        min_articles: int = 3,
        top_n: int = 10
    ) -> List[Dict]:
        """
        Get trending topics based on assigned topics.

        Args:
            hours: Time window to analyze
            country: Filter by country (optional)
            min_articles: Minimum articles to qualify as trending
            top_n: Number of top topics to return

        Returns:
            List of trending topic dictionaries with counts and growth
        """
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        # Query articles from time window
        query = self.session.query(Article).filter(
            Article.fetched_at >= cutoff
        )

        if country:
            query = query.filter(Article.country == country.lower())

        articles = query.all()

        if not articles:
            return []

        # Count topics
        topic_counter = Counter()
        topic_articles = defaultdict(list)

        for article in articles:
            if article.topics:
                topics = article.topics.split(',')
                for topic in topics:
                    topic = topic.strip()
                    if topic:
                        topic_counter[topic] += 1
                        topic_articles[topic].append(article)

        # Filter by minimum articles
        trending = []
        for topic, count in topic_counter.items():
            if count >= min_articles:
                articles_list = topic_articles[topic]

                # Calculate growth rate (compare first half vs second half)
                midpoint = cutoff + timedelta(hours=hours/2)
                first_half = sum(1 for a in articles_list if a.fetched_at < midpoint)
                second_half = sum(1 for a in articles_list if a.fetched_at >= midpoint)

                growth_rate = 0.0
                if first_half > 0:
                    growth_rate = ((second_half - first_half) / first_half) * 100

                # Get sample titles
                sample_titles = [a.title for a in articles_list[:3]]

                trending.append({
                    'topic': topic,
                    'count': count,
                    'growth_rate': growth_rate,
                    'sample_titles': sample_titles,
                    'articles': articles_list
                })

        # Sort by count (and growth rate as tiebreaker)
        trending.sort(key=lambda x: (x['count'], x['growth_rate']), reverse=True)

        return trending[:top_n]

    def get_trending_keywords(
        self,
        hours: int = 24,
        country: Optional[str] = None,
        min_occurrences: int = 5,
        top_n: int = 20,
        exclude_common: bool = True
    ) -> List[Dict]:
        """
        Extract trending keywords from article titles and descriptions.

        Args:
            hours: Time window to analyze
            country: Filter by country (optional)
            min_occurrences: Minimum occurrences to qualify
            top_n: Number of top keywords to return
            exclude_common: Exclude common words

        Returns:
            List of trending keyword dictionaries
        """
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        # Query articles
        query = self.session.query(Article).filter(
            Article.fetched_at >= cutoff
        )

        if country:
            query = query.filter(Article.country == country.lower())

        articles = query.all()

        if not articles:
            return []

        # Common words to exclude
        common_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'be',
            'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
            'would', 'should', 'could', 'may', 'might', 'must', 'can', 'this',
            'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 'they',
            'what', 'which', 'who', 'when', 'where', 'why', 'how', 'all', 'each',
            'every', 'both', 'few', 'more', 'most', 'other', 'some', 'such', 'no',
            'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very', 'say',
            'says', 'said', 'new', 'after', 'over', 'about', 'into', 'through',
            'during', 'before', 'after', 'above', 'below', 'between', 'under'
        } if exclude_common else set()

        # Extract keywords
        keyword_counter = Counter()
        keyword_articles = defaultdict(list)

        for article in articles:
            # Combine title and description
            text = (article.title or '') + ' ' + (article.description or '')
            text = text.lower()

            # Extract words (2+ characters)
            words = re.findall(r'\b[a-z]{2,}\b', text)

            for word in words:
                if word not in common_words:
                    keyword_counter[word] += 1
                    if article not in keyword_articles[word]:
                        keyword_articles[word].append(article)

        # Also extract common 2-word phrases
        phrase_counter = Counter()
        phrase_articles = defaultdict(list)

        for article in articles:
            text = (article.title or '') + ' ' + (article.description or '')
            text = text.lower()

            # Extract 2-word phrases
            words = re.findall(r'\b[a-z]{2,}\b', text)
            for i in range(len(words) - 1):
                if words[i] not in common_words and words[i+1] not in common_words:
                    phrase = f"{words[i]} {words[i+1]}"
                    phrase_counter[phrase] += 1
                    if article not in phrase_articles[phrase]:
                        phrase_articles[phrase].append(article)

        # Combine keywords and phrases
        trending = []

        # Add top keywords
        for keyword, count in keyword_counter.most_common(top_n * 2):
            if count >= min_occurrences:
                articles_list = keyword_articles[keyword]

                trending.append({
                    'keyword': keyword,
                    'count': count,
                    'article_count': len(articles_list),
                    'type': 'word'
                })

        # Add top phrases (weighted higher)
        for phrase, count in phrase_counter.most_common(top_n):
            if count >= max(min_occurrences - 2, 3):  # Lower threshold for phrases
                articles_list = phrase_articles[phrase]

                trending.append({
                    'keyword': phrase,
                    'count': count,
                    'article_count': len(articles_list),
                    'type': 'phrase'
                })

        # Sort by count and type (prefer phrases)
        trending.sort(key=lambda x: (x['type'] == 'phrase', x['count']), reverse=True)

        return trending[:top_n]

    def get_trending_entities(
        self,
        hours: int = 24,
        country: Optional[str] = None,
        top_n: int = 15
    ) -> Dict[str, List[Dict]]:
        """
        Extract trending entities (people, places, organizations).

        Args:
            hours: Time window to analyze
            country: Filter by country
            top_n: Number of top entities per category

        Returns:
            Dictionary mapping entity types to lists of trending entities
        """
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        query = self.session.query(Article).filter(
            Article.fetched_at >= cutoff
        )

        if country:
            query = query.filter(Article.country == country.lower())

        articles = query.all()

        if not articles:
            return {'people': [], 'places': [], 'organizations': []}

        # Simple pattern-based entity extraction
        # (In production, would use NER models)

        # Common people patterns (names in titles)
        people_counter = Counter()
        places_counter = Counter()
        orgs_counter = Counter()

        # Known entities for better accuracy
        known_people = {
            'biden', 'trump', 'harris', 'putin', 'zelensky', 'xi', 'macron',
            'netanyahu', 'modi', 'johnson', 'sunak', 'scholz', 'meloni',
            'erdogan', 'bolsonaro', 'trudeau', 'obama', 'clinton', 'pence',
            'pelosi', 'mcconnell', 'schumer', 'desantis', 'newsom', 'fauci'
        }

        known_places = {
            'ukraine', 'russia', 'china', 'gaza', 'israel', 'iran', 'syria',
            'afghanistan', 'iraq', 'yemen', 'taiwan', 'korea', 'washington',
            'moscow', 'beijing', 'london', 'paris', 'berlin', 'tokyo', 'kyiv',
            'jerusalem', 'tehran', 'baghdad', 'kabul', 'delhi', 'mumbai'
        }

        known_orgs = {
            'nato', 'un', 'eu', 'fbi', 'cia', 'pentagon', 'congress', 'senate',
            'white house', 'state department', 'supreme court', 'fed', 'g7', 'g20',
            'who', 'imf', 'world bank', 'opec', 'bbc', 'cnn', 'reuters', 'ap'
        }

        for article in articles:
            text = ((article.title or '') + ' ' + (article.description or '')).lower()

            # Extract known entities
            for person in known_people:
                if re.search(r'\b' + person + r'\b', text):
                    people_counter[person] += 1

            for place in known_places:
                if re.search(r'\b' + place + r'\b', text):
                    places_counter[place] += 1

            for org in known_orgs:
                if org in text:
                    orgs_counter[org] += 1

        # Format results
        results = {
            'people': [
                {'entity': name, 'mentions': count}
                for name, count in people_counter.most_common(top_n)
            ],
            'places': [
                {'entity': place, 'mentions': count}
                for place, count in places_counter.most_common(top_n)
            ],
            'organizations': [
                {'entity': org, 'mentions': count}
                for org, count in orgs_counter.most_common(top_n)
            ]
        }

        return results

    def get_topic_timeline(
        self,
        topic: str,
        days: int = 7,
        country: Optional[str] = None
    ) -> List[Dict]:
        """
        Get article count timeline for a specific topic.

        Args:
            topic: Topic to analyze
            days: Number of days to look back
            country: Filter by country

        Returns:
            List of daily counts
        """
        cutoff = datetime.utcnow() - timedelta(days=days)

        query = self.session.query(Article).filter(
            Article.fetched_at >= cutoff,
            Article.topics.like(f'%{topic}%')
        )

        if country:
            query = query.filter(Article.country == country.lower())

        articles = query.all()

        # Group by day
        daily_counts = defaultdict(int)
        for article in articles:
            day = article.fetched_at.date()
            daily_counts[day] += 1

        # Create timeline
        timeline = []
        for i in range(days):
            day = (datetime.utcnow() - timedelta(days=days-i-1)).date()
            timeline.append({
                'date': day.isoformat(),
                'count': daily_counts.get(day, 0)
            })

        return timeline

    def close(self):
        """Close database session."""
        self.session.close()
