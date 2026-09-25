"""Entity tracking, timeline analysis, and relationship mapping."""

from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, and_
from collections import defaultdict, Counter
import json

from .database import Entity, EntityMention, Article
from .entity_extractor import EntityExtractor


class EntityTracker:
    """Track entities across articles, analyze trends, and generate timelines."""

    def __init__(self, session: Session, extractor: Optional[EntityExtractor] = None):
        """
        Initialize entity tracker.

        Args:
            session: SQLAlchemy database session
            extractor: EntityExtractor instance (creates new if None)
        """
        self.session = session
        self.extractor = extractor or EntityExtractor()

    def process_article_entities(
        self,
        article_id: int,
        title: str,
        description: Optional[str] = None,
        content: Optional[str] = None
    ) -> int:
        """
        Extract and store entities from an article.

        Args:
            article_id: Article database ID
            title: Article title
            description: Article description
            content: Article content

        Returns:
            Number of entities extracted
        """
        # Extract entities from article
        result = self.extractor.extract_from_article(title, description, content)
        entities = result['entities']

        if not entities:
            return 0

        # Get existing entities for disambiguation
        existing_entities = self._get_existing_entity_names()

        entity_count = 0

        for entity_data in entities:
            # Find or create entity
            entity = self._find_or_create_entity(
                entity_data['name'],
                entity_data['type'],
                existing_entities
            )

            # Create entity mention
            context = entity_data['contexts'][0] if entity_data['contexts'] else ''
            self._create_entity_mention(
                entity.id,
                article_id,
                entity_data['count'],
                context,
                entity_data['prominence']
            )

            entity_count += 1

        self.session.commit()
        return entity_count

    def _get_existing_entity_names(self) -> Dict[str, Entity]:
        """
        Get all existing entity names from database.

        Returns:
            Dictionary mapping entity names to Entity objects
        """
        entities = self.session.query(Entity).all()
        return {e.name: e for e in entities}

    def _find_or_create_entity(
        self,
        name: str,
        entity_type: str,
        existing_entities: Dict[str, Entity]
    ) -> Entity:
        """
        Find existing entity or create new one.

        Uses fuzzy matching to handle name variants.

        Args:
            name: Entity name
            entity_type: Entity type (PERSON, ORG, etc.)
            existing_entities: Dictionary of existing entities

        Returns:
            Entity object
        """
        # Exact match first
        if name in existing_entities:
            entity = existing_entities[name]
            entity.last_seen = datetime.utcnow()
            entity.article_count += 1
            return entity

        # Fuzzy match to find variants
        entity_list = list(existing_entities.keys())
        matches = self.extractor.find_similar_entities(name, entity_list, threshold=90)

        if matches:
            # Use best match
            best_match_name = matches[0][0]
            entity = existing_entities[best_match_name]
            entity.last_seen = datetime.utcnow()
            entity.article_count += 1

            # Update canonical name if new name is longer (more specific)
            if len(name) > len(entity.name):
                entity.canonical_name = entity.name  # Save old name
                entity.name = name

            return entity

        # Create new entity
        entity = Entity(
            name=name,
            entity_type=entity_type,
            canonical_name=name,
            first_seen=datetime.utcnow(),
            last_seen=datetime.utcnow(),
            article_count=1,
            total_mentions=0
        )

        self.session.add(entity)
        self.session.flush()  # Get entity ID
        existing_entities[name] = entity

        return entity

    def _create_entity_mention(
        self,
        entity_id: int,
        article_id: int,
        count: int,
        context: str,
        prominence: float
    ):
        """
        Create entity mention record.

        Args:
            entity_id: Entity ID
            article_id: Article ID
            count: Number of mentions
            context: Surrounding text
            prominence: Prominence score (0-1)
        """
        mention = EntityMention(
            entity_id=entity_id,
            article_id=article_id,
            mention_count=count,
            context=context[:500],  # Limit context length
            prominence=prominence,
            extracted_at=datetime.utcnow()
        )

        self.session.add(mention)

        # Update entity total mentions
        entity = self.session.query(Entity).filter_by(id=entity_id).first()
        if entity:
            entity.total_mentions += count

    def get_entity_timeline(
        self,
        entity_name: str,
        days: int = 30,
        limit: int = 100
    ) -> Dict:
        """
        Get timeline of articles mentioning an entity.

        Args:
            entity_name: Entity name to track
            days: Number of days to look back
            limit: Maximum number of articles

        Returns:
            Dictionary with entity info and timeline data
        """
        # Find entity
        entity = self.session.query(Entity).filter(
            Entity.name.ilike(f'%{entity_name}%')
        ).first()

        if not entity:
            return {
                'error': f'Entity "{entity_name}" not found',
                'suggestions': self._suggest_similar_entities(entity_name)
            }

        # Get mentions within time range
        cutoff = datetime.utcnow() - timedelta(days=days)

        mentions = self.session.query(EntityMention, Article).join(
            Article, EntityMention.article_id == Article.id
        ).filter(
            and_(
                EntityMention.entity_id == entity.id,
                Article.published_at >= cutoff
            )
        ).order_by(desc(Article.published_at)).limit(limit).all()

        # Build timeline
        timeline = []
        for mention, article in mentions:
            timeline.append({
                'date': article.published_at.isoformat() if article.published_at else None,
                'article_id': article.id,
                'title': article.title,
                'source': article.source_name,
                'url': article.url,
                'mentions': mention.mention_count,
                'prominence': mention.prominence,
                'context': mention.context,
                'country': article.country,
                'topics': json.loads(article.topics) if article.topics else []
            })

        # Calculate velocity (trending up/down)
        velocity = self._calculate_entity_velocity(entity.id, days)

        return {
            'entity': {
                'id': entity.id,
                'name': entity.name,
                'type': entity.entity_type,
                'canonical_name': entity.canonical_name,
                'first_seen': entity.first_seen.isoformat(),
                'last_seen': entity.last_seen.isoformat(),
                'total_articles': entity.article_count,
                'total_mentions': entity.total_mentions
            },
            'velocity': velocity,
            'timeline': timeline,
            'timeline_count': len(timeline)
        }

    def _calculate_entity_velocity(self, entity_id: int, days: int = 30) -> Dict:
        """
        Calculate how entity mentions are trending.

        Args:
            entity_id: Entity ID
            days: Number of days to analyze

        Returns:
            Dictionary with velocity metrics
        """
        cutoff = datetime.utcnow() - timedelta(days=days)
        midpoint = datetime.utcnow() - timedelta(days=days/2)

        # Count mentions in first half vs second half
        first_half = self.session.query(func.count(EntityMention.id)).join(
            Article
        ).filter(
            and_(
                EntityMention.entity_id == entity_id,
                Article.published_at >= cutoff,
                Article.published_at < midpoint
            )
        ).scalar()

        second_half = self.session.query(func.count(EntityMention.id)).join(
            Article
        ).filter(
            and_(
                EntityMention.entity_id == entity_id,
                Article.published_at >= midpoint
            )
        ).scalar()

        # Calculate percentage change
        if first_half == 0:
            change_percent = 100 if second_half > 0 else 0
        else:
            change_percent = ((second_half - first_half) / first_half) * 100

        trend = 'up' if change_percent > 10 else ('down' if change_percent < -10 else 'stable')

        return {
            'first_half_mentions': first_half,
            'second_half_mentions': second_half,
            'change_percent': round(change_percent, 1),
            'trend': trend
        }

    def get_trending_entities(
        self,
        entity_type: Optional[str] = None,
        hours: int = 24,
        min_articles: int = 3,
        limit: int = 20
    ) -> List[Dict]:
        """
        Get entities that are trending (high recent activity).

        Args:
            entity_type: Filter by entity type (PERSON, ORG, etc.)
            hours: Time window to analyze
            min_articles: Minimum articles to qualify as trending
            limit: Maximum results

        Returns:
            List of trending entity dictionaries
        """
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        # Query entities with recent mentions
        query = self.session.query(
            Entity,
            func.count(EntityMention.id).label('mention_count'),
            func.count(func.distinct(EntityMention.article_id)).label('article_count')
        ).join(
            EntityMention
        ).join(
            Article
        ).filter(
            Article.published_at >= cutoff
        )

        if entity_type:
            query = query.filter(Entity.entity_type == entity_type.upper())

        results = query.group_by(Entity.id).having(
            func.count(func.distinct(EntityMention.article_id)) >= min_articles
        ).order_by(
            desc('mention_count')
        ).limit(limit).all()

        trending = []
        for entity, mention_count, article_count in results:
            # Calculate velocity
            velocity = self._calculate_entity_velocity(entity.id, days=hours/24)

            trending.append({
                'name': entity.name,
                'type': entity.entity_type,
                'mention_count': mention_count,
                'article_count': article_count,
                'velocity': velocity,
                'first_seen': entity.first_seen.isoformat(),
                'last_seen': entity.last_seen.isoformat()
            })

        return trending

    def get_entity_cooccurrence(
        self,
        entity_name: str,
        depth: int = 1,
        min_cooccurrence: int = 2,
        limit: int = 20
    ) -> Dict:
        """
        Find entities that frequently appear with the given entity.

        Args:
            entity_name: Entity name to analyze
            depth: Depth of network (currently only depth=1 supported)
            min_cooccurrence: Minimum co-occurrences to include
            limit: Maximum related entities

        Returns:
            Dictionary with network data
        """
        # Find entity
        entity = self.session.query(Entity).filter(
            Entity.name.ilike(f'%{entity_name}%')
        ).first()

        if not entity:
            return {
                'error': f'Entity "{entity_name}" not found',
                'suggestions': self._suggest_similar_entities(entity_name)
            }

        # Get articles containing this entity
        article_ids = [m.article_id for m in entity.mentions]

        if not article_ids:
            return {
                'entity': entity.name,
                'related_entities': []
            }

        # Find other entities in those articles
        related = self.session.query(
            Entity,
            func.count(EntityMention.article_id).label('cooccurrence_count')
        ).join(
            EntityMention
        ).filter(
            and_(
                EntityMention.article_id.in_(article_ids),
                Entity.id != entity.id
            )
        ).group_by(Entity.id).having(
            func.count(EntityMention.article_id) >= min_cooccurrence
        ).order_by(
            desc('cooccurrence_count')
        ).limit(limit).all()

        related_entities = []
        for related_entity, count in related:
            related_entities.append({
                'name': related_entity.name,
                'type': related_entity.entity_type,
                'cooccurrence_count': count,
                'strength': min(1.0, count / len(article_ids))  # Normalized strength
            })

        return {
            'entity': {
                'name': entity.name,
                'type': entity.entity_type,
                'article_count': len(article_ids)
            },
            'related_entities': related_entities,
            'relationship_count': len(related_entities)
        }

    def _suggest_similar_entities(self, entity_name: str, limit: int = 5) -> List[str]:
        """
        Suggest similar entity names.

        Args:
            entity_name: Entity name to match
            limit: Maximum suggestions

        Returns:
            List of similar entity names
        """
        all_entities = self.session.query(Entity.name).all()
        entity_names = [e[0] for e in all_entities]

        matches = self.extractor.find_similar_entities(
            entity_name,
            entity_names,
            threshold=60  # Lower threshold for suggestions
        )

        return [m[0] for m in matches[:limit]]

    def get_entity_stats(self, entity_type: Optional[str] = None) -> Dict:
        """
        Get statistics about tracked entities.

        Args:
            entity_type: Optional entity type filter

        Returns:
            Dictionary with statistics
        """
        query = self.session.query(Entity)

        if entity_type:
            query = query.filter(Entity.entity_type == entity_type.upper())

        total_entities = query.count()

        # Entity type breakdown
        type_breakdown = self.session.query(
            Entity.entity_type,
            func.count(Entity.id)
        ).group_by(Entity.entity_type).all()

        # Most mentioned entities
        top_entities = query.order_by(
            desc(Entity.total_mentions)
        ).limit(10).all()

        return {
            'total_entities': total_entities,
            'type_breakdown': {t: c for t, c in type_breakdown},
            'top_entities': [
                {
                    'name': e.name,
                    'type': e.entity_type,
                    'articles': e.article_count,
                    'mentions': e.total_mentions
                }
                for e in top_entities
            ]
        }

    def search_entities(
        self,
        query: str,
        entity_type: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict]:
        """
        Search for entities by name.

        Args:
            query: Search query
            entity_type: Optional entity type filter
            limit: Maximum results

        Returns:
            List of matching entities
        """
        search_query = self.session.query(Entity).filter(
            Entity.name.ilike(f'%{query}%')
        )

        if entity_type:
            search_query = search_query.filter(Entity.entity_type == entity_type.upper())

        results = search_query.order_by(
            desc(Entity.total_mentions)
        ).limit(limit).all()

        return [
            {
                'name': e.name,
                'type': e.entity_type,
                'canonical_name': e.canonical_name,
                'article_count': e.article_count,
                'total_mentions': e.total_mentions,
                'first_seen': e.first_seen.isoformat(),
                'last_seen': e.last_seen.isoformat()
            }
            for e in results
        ]
