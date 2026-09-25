"""Alert evaluation and triggering engine."""

import json
import re
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from .database import Article, Alert, AlertTrigger, Entity, EntityMention, SentimentAnalysis


class AlertEngine:
    """Evaluates alert conditions and triggers notifications."""

    def __init__(self, session: Session):
        """
        Initialize alert engine.

        Args:
            session: Database session
        """
        self.session = session

    def evaluate_all_alerts(self, article_ids: Optional[List[int]] = None) -> List[Dict]:
        """
        Evaluate all enabled alerts against articles.

        Args:
            article_ids: Specific article IDs to check (None = check recent articles)

        Returns:
            List of triggered alerts with matching articles
        """
        # Get all enabled alerts
        alerts = self.session.query(Alert).filter(Alert.enabled == True).all()

        triggered = []
        for alert in alerts:
            result = self.evaluate_alert(alert, article_ids)
            if result['triggered']:
                triggered.append(result)

        return triggered

    def evaluate_alert(self, alert: Alert, article_ids: Optional[List[int]] = None) -> Dict:
        """
        Evaluate a single alert.

        Args:
            alert: Alert object to evaluate
            article_ids: Specific article IDs to check

        Returns:
            Dictionary with trigger results
        """
        result = {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': False,
            'matching_articles': [],
            'trigger_reason': None
        }

        # Parse conditions
        try:
            conditions = json.loads(alert.conditions) if alert.conditions else {}
        except json.JSONDecodeError:
            logging.error(f"Invalid JSON in alert {alert.id} conditions")
            return result

        # Dispatch to appropriate handler
        if alert.alert_type == 'keyword':
            return self._evaluate_keyword_alert(alert, conditions, article_ids)
        elif alert.alert_type == 'entity':
            return self._evaluate_entity_alert(alert, conditions, article_ids)
        elif alert.alert_type == 'topic':
            return self._evaluate_topic_alert(alert, conditions, article_ids)
        elif alert.alert_type == 'volume':
            return self._evaluate_volume_alert(alert, conditions, article_ids)
        elif alert.alert_type == 'sentiment':
            return self._evaluate_sentiment_alert(alert, conditions, article_ids)
        else:
            logging.warning(f"Unknown alert type: {alert.alert_type}")
            return result

    def _evaluate_keyword_alert(self, alert: Alert, conditions: Dict, article_ids: Optional[List[int]]) -> Dict:
        """Evaluate keyword-based alert."""
        keywords = conditions.get('keywords', [])
        min_articles = conditions.get('min_articles', 1)
        time_window_hours = conditions.get('time_window_hours', 24)

        if not keywords:
            return {'alert_id': alert.id, 'triggered': False, 'matching_articles': []}

        # Build query
        cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)
        query = self.session.query(Article).filter(Article.published_at >= cutoff)

        # Apply filters
        if alert.country:
            query = query.filter(Article.country == alert.country.lower())

        if article_ids:
            query = query.filter(Article.id.in_(article_ids))

        # Search for keywords
        keyword_conditions = []
        for keyword in keywords:
            keyword_conditions.append(
                or_(
                    Article.title.ilike(f'%{keyword}%'),
                    Article.description.ilike(f'%{keyword}%'),
                    Article.content.ilike(f'%{keyword}%')
                )
            )

        query = query.filter(or_(*keyword_conditions))
        matching_articles = query.all()

        triggered = len(matching_articles) >= min_articles

        return {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': triggered,
            'matching_articles': [a.id for a in matching_articles],
            'trigger_reason': f"Found {len(matching_articles)} articles matching keywords: {', '.join(keywords)}" if triggered else None
        }

    def _evaluate_entity_alert(self, alert: Alert, conditions: Dict, article_ids: Optional[List[int]]) -> Dict:
        """Evaluate entity-based alert."""
        entity_name = conditions.get('entity_name')
        min_mentions = conditions.get('min_mentions', 1)
        time_window_hours = conditions.get('time_window_hours', 24)

        if not entity_name:
            return {'alert_id': alert.id, 'triggered': False, 'matching_articles': []}

        # Find entity
        entity = self.session.query(Entity).filter(
            Entity.name.ilike(f'%{entity_name}%')
        ).first()

        if not entity:
            return {'alert_id': alert.id, 'triggered': False, 'matching_articles': []}

        # Find recent mentions
        cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)

        query = self.session.query(Article).join(EntityMention).filter(
            EntityMention.entity_id == entity.id,
            Article.published_at >= cutoff
        )

        if alert.country:
            query = query.filter(Article.country == alert.country.lower())

        if article_ids:
            query = query.filter(Article.id.in_(article_ids))

        matching_articles = query.all()
        triggered = len(matching_articles) >= min_mentions

        return {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': triggered,
            'matching_articles': [a.id for a in matching_articles],
            'trigger_reason': f"Entity '{entity_name}' mentioned in {len(matching_articles)} articles" if triggered else None
        }

    def _evaluate_topic_alert(self, alert: Alert, conditions: Dict, article_ids: Optional[List[int]]) -> Dict:
        """Evaluate topic-based alert."""
        topic = conditions.get('topic')
        min_articles = conditions.get('min_articles', 1)
        time_window_hours = conditions.get('time_window_hours', 24)

        if not topic:
            return {'alert_id': alert.id, 'triggered': False, 'matching_articles': []}

        cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)
        query = self.session.query(Article).filter(
            Article.published_at >= cutoff,
            Article.topics.like(f'%{topic}%')
        )

        if alert.country:
            query = query.filter(Article.country == alert.country.lower())

        if article_ids:
            query = query.filter(Article.id.in_(article_ids))

        matching_articles = query.all()
        triggered = len(matching_articles) >= min_articles

        return {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': triggered,
            'matching_articles': [a.id for a in matching_articles],
            'trigger_reason': f"Found {len(matching_articles)} articles about '{topic}'" if triggered else None
        }

    def _evaluate_volume_alert(self, alert: Alert, conditions: Dict, article_ids: Optional[List[int]]) -> Dict:
        """Evaluate volume-based alert."""
        threshold = conditions.get('threshold', 10)
        time_window_hours = conditions.get('time_window_hours', 1)
        topic = conditions.get('topic')

        cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)
        query = self.session.query(Article).filter(Article.published_at >= cutoff)

        if topic:
            query = query.filter(Article.topics.like(f'%{topic}%'))

        if alert.country:
            query = query.filter(Article.country == alert.country.lower())

        if article_ids:
            query = query.filter(Article.id.in_(article_ids))

        matching_articles = query.all()
        article_count = len(matching_articles)
        triggered = article_count >= threshold

        return {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': triggered,
            'matching_articles': [a.id for a in matching_articles],
            'trigger_reason': f"Volume spike: {article_count} articles in {time_window_hours}h (threshold: {threshold})" if triggered else None
        }

    def _evaluate_sentiment_alert(self, alert: Alert, conditions: Dict, article_ids: Optional[List[int]]) -> Dict:
        """Evaluate sentiment-based alert."""
        entity_or_topic = conditions.get('entity_or_topic')
        sentiment_type = conditions.get('sentiment', 'negative')  # 'positive', 'negative', 'neutral'
        min_articles = conditions.get('min_articles', 1)
        time_window_hours = conditions.get('time_window_hours', 24)

        if not entity_or_topic:
            return {'alert_id': alert.id, 'triggered': False, 'matching_articles': []}

        cutoff = datetime.utcnow() - timedelta(hours=time_window_hours)

        # Search for articles with sentiment about the entity/topic
        query = self.session.query(Article, SentimentAnalysis).join(
            SentimentAnalysis
        ).filter(
            Article.published_at >= cutoff,
            SentimentAnalysis.overall_sentiment == sentiment_type,
            or_(
                Article.title.ilike(f'%{entity_or_topic}%'),
                Article.description.ilike(f'%{entity_or_topic}%')
            )
        )

        if alert.country:
            query = query.filter(Article.country == alert.country.lower())

        if article_ids:
            query = query.filter(Article.id.in_(article_ids))

        results = query.all()
        matching_articles = [article for article, _ in results]
        triggered = len(matching_articles) >= min_articles

        return {
            'alert_id': alert.id,
            'alert_name': alert.name,
            'alert_type': alert.alert_type,
            'triggered': triggered,
            'matching_articles': [a.id for a in matching_articles],
            'trigger_reason': f"Found {len(matching_articles)} {sentiment_type} articles about '{entity_or_topic}'" if triggered else None
        }

    def record_trigger(self, alert_id: int, article_ids: List[int], trigger_reason: str) -> AlertTrigger:
        """
        Record an alert trigger in the database.

        Args:
            alert_id: ID of the alert that triggered
            article_ids: IDs of articles that matched
            trigger_reason: Reason for triggering

        Returns:
            AlertTrigger object
        """
        trigger = AlertTrigger(
            alert_id=alert_id,
            article_ids=json.dumps(article_ids),
            trigger_reason=trigger_reason,
            delivered=False
        )
        self.session.add(trigger)

        # Update alert last_triggered and trigger_count
        alert = self.session.query(Alert).filter_by(id=alert_id).first()
        if alert:
            alert.last_triggered = datetime.utcnow()
            alert.trigger_count = (alert.trigger_count or 0) + 1

        self.session.commit()
        self.session.refresh(trigger)  # Refresh to get the ID
        return trigger

    def mark_delivered(self, trigger_id: int, success: bool = True, error: str = None):
        """
        Mark an alert trigger as delivered.

        Args:
            trigger_id: ID of the trigger
            success: Whether delivery was successful
            error: Error message if delivery failed
        """
        trigger = self.session.query(AlertTrigger).filter_by(id=trigger_id).first()
        if trigger:
            trigger.delivered = success
            if error:
                trigger.delivery_error = error
            self.session.commit()
