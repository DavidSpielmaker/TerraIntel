"""Flask web application for TerraIntel dashboard."""

import os
import json
from datetime import datetime, timedelta
from typing import Optional

from flask import Flask, render_template, jsonify, request, send_from_directory
from sqlalchemy import func, desc, or_

from .database import DatabaseManager, Article, Alert, AlertTrigger, Entity, EntityMention, SentimentAnalysis
from .daemon import TerraIntelDaemon
from .alert_engine import AlertEngine


def create_app(db_path='terraintel.db'):
    """Create and configure the Flask application."""
    app = Flask(__name__,
                template_folder='templates',
                static_folder='static')

    app.config['db_path'] = db_path
    app.config['SECRET_KEY'] = 'terraintel-secret-key-change-in-production'

    # Initialize database
    db = DatabaseManager(db_path)
    daemon = TerraIntelDaemon(db_path=db_path)

    # Routes
    @app.route('/')
    def index():
        """Main page - Entity management."""
        return render_template('index.html')

    @app.route('/entity/<entity_id>')
    def entity_dashboard(entity_id):
        """Entity-specific dashboard."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        entity = ce.get_entity(entity_id)
        if not entity:
            return "Entity not found", 404
        return render_template('entity_dashboard.html',
                             entity_id=entity_id,
                             entity_name=entity['name'])

    @app.route('/articles')
    def articles_page():
        """Articles listing page."""
        return render_template('articles.html')

    @app.route('/alerts')
    def alerts_page():
        """Alerts management page."""
        return render_template('alerts.html')

    @app.route('/entities')
    def entities_page():
        """Entities tracking page."""
        return render_template('entities.html')

    @app.route('/settings')
    def settings_page():
        """Settings and configuration page."""
        return render_template('settings.html')

    # API Endpoints

    # Custom Entity API Endpoints
    @app.route('/api/custom-entities', methods=['GET'])
    def api_custom_entities_list():
        """Get all custom entities."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        entities = ce.list_entities()
        return jsonify({'entities': entities})

    @app.route('/api/custom-entities', methods=['POST'])
    def api_custom_entities_create():
        """Create a new custom entity."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        data = request.json
        entity = ce.create_entity(
            name=data['name'],
            search_phrases=data['search_phrases'],
            category=data.get('category', 'Custom'),
            description=data.get('description', '')
        )
        return jsonify(entity)

    @app.route('/api/custom-entities/<entity_id>', methods=['GET'])
    def api_custom_entities_get(entity_id):
        """Get a specific custom entity."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        entity = ce.get_entity(entity_id)
        if not entity:
            return jsonify({'error': 'Entity not found'}), 404
        return jsonify(entity)

    @app.route('/api/custom-entities/<entity_id>/toggle', methods=['POST'])
    def api_custom_entities_toggle(entity_id):
        """Toggle entity enabled/disabled."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        enabled = ce.toggle_entity(entity_id)
        return jsonify({'success': True, 'enabled': enabled})

    @app.route('/api/custom-entities/<entity_id>', methods=['DELETE'])
    def api_custom_entities_delete(entity_id):
        """Delete a custom entity."""
        from .custom_entities import CustomEntity
        ce = CustomEntity(db_path)
        ce.delete_entity(entity_id)
        return jsonify({'success': True})

    @app.route('/api/stats')
    def api_stats():
        """Get dashboard statistics."""
        session = db.get_session()

        try:
            # Total articles
            total_articles = session.query(Article).count()

            # Articles in last 24h
            yesterday = datetime.utcnow() - timedelta(hours=24)
            recent_articles = session.query(Article).filter(
                Article.published_at >= yesterday
            ).count()

            # Active alerts
            active_alerts = session.query(Alert).filter(Alert.enabled == True).count()

            # Total entities
            total_entities = session.query(Entity).count()

            # Articles by country (top 10)
            country_stats = session.query(
                Article.country,
                func.count(Article.id).label('count')
            ).filter(
                Article.country.isnot(None)
            ).group_by(
                Article.country
            ).order_by(
                desc('count')
            ).limit(10).all()

            # Recent trigger history
            recent_triggers = session.query(AlertTrigger).order_by(
                desc(AlertTrigger.triggered_at)
            ).limit(10).all()

            triggers_data = []
            for trigger in recent_triggers:
                alert = session.query(Alert).filter_by(id=trigger.alert_id).first()
                triggers_data.append({
                    'id': trigger.id,
                    'alert_name': alert.name if alert else 'Unknown',
                    'triggered_at': trigger.triggered_at.isoformat(),
                    'article_count': len(json.loads(trigger.article_ids)),
                    'reason': trigger.trigger_reason,
                    'delivered': trigger.delivered
                })

            # Top entities by recent mentions (last 7 days)
            week_ago = datetime.utcnow() - timedelta(days=7)
            top_entities = session.query(
                Entity.id,
                Entity.name,
                Entity.entity_type,
                func.count(EntityMention.id).label('recent_mentions')
            ).join(
                EntityMention
            ).join(
                Article
            ).filter(
                Article.published_at >= week_ago
            ).group_by(
                Entity.id, Entity.name, Entity.entity_type
            ).order_by(
                desc('recent_mentions')
            ).limit(10).all()

            # Entity-specific sentiment tracking (top 5 entities with sentiment)
            entity_sentiment = []
            for entity in top_entities[:5]:
                # Get articles mentioning this entity with sentiment
                articles_with_sentiment = session.query(
                    SentimentAnalysis.overall_sentiment,
                    func.count(SentimentAnalysis.id).label('count')
                ).join(
                    Article
                ).join(
                    EntityMention
                ).filter(
                    EntityMention.entity_id == entity.id,
                    Article.published_at >= week_ago
                ).group_by(
                    SentimentAnalysis.overall_sentiment
                ).all()

                sentiment_breakdown = {s[0]: s[1] for s in articles_with_sentiment}
                total_sentiment_articles = sum(sentiment_breakdown.values())

                if total_sentiment_articles > 0:
                    entity_sentiment.append({
                        'entity_id': entity.id,
                        'entity_name': entity.name,
                        'entity_type': entity.entity_type,
                        'total_mentions': entity.recent_mentions,
                        'sentiment_breakdown': sentiment_breakdown,
                        'positive': sentiment_breakdown.get('positive', 0),
                        'neutral': sentiment_breakdown.get('neutral', 0),
                        'negative': sentiment_breakdown.get('negative', 0)
                    })

            return jsonify({
                'total_articles': total_articles,
                'recent_articles': recent_articles,
                'active_alerts': active_alerts,
                'total_entities': total_entities,
                'countries': [{'name': c[0], 'count': c[1]} for c in country_stats],
                'recent_triggers': triggers_data,
                'top_entities': [{
                    'id': e.id,
                    'name': e.name,
                    'type': e.entity_type,
                    'recent_mentions': e.recent_mentions
                } for e in top_entities],
                'entity_sentiment': entity_sentiment
            })

        finally:
            session.close()

    @app.route('/api/articles')
    def api_articles():
        """Get articles with filtering and pagination."""
        session = db.get_session()

        try:
            # Pagination
            page = request.args.get('page', 1, type=int)
            per_page = request.args.get('per_page', 20, type=int)
            # Allow up to 10000 articles for entity searches
            per_page = min(per_page, 10000)

            # Filters
            country = request.args.get('country')
            search = request.args.get('search')
            days = request.args.get('days', type=int)
            sentiment = request.args.get('sentiment')

            query = session.query(Article)

            # Apply filters
            if country:
                query = query.filter(Article.country == country.lower())

            if search:
                query = query.filter(
                    or_(
                        Article.title.ilike(f'%{search}%'),
                        Article.description.ilike(f'%{search}%'),
                        Article.content.ilike(f'%{search}%')
                    )
                )

            if days:
                cutoff = datetime.utcnow() - timedelta(days=days)
                query = query.filter(Article.published_at >= cutoff)

            if sentiment:
                query = query.join(SentimentAnalysis).filter(
                    SentimentAnalysis.overall_sentiment == sentiment
                )

            # Get total count
            total = query.count()

            # Order and paginate
            query = query.order_by(desc(Article.published_at))
            articles = query.limit(per_page).offset((page - 1) * per_page).all()

            # Format articles
            articles_data = []
            for article in articles:
                sentiment_data = None
                if article.sentiment:
                    sentiment_data = {
                        'overall': article.sentiment.overall_sentiment,
                        'score': article.sentiment.sentiment_score
                    }

                articles_data.append({
                    'id': article.id,
                    'title': article.title,
                    'description': article.description,
                    'source': article.source_name,
                    'url': article.url,
                    'published_at': article.published_at.isoformat() if article.published_at else None,
                    'country': article.country,
                    'sentiment': sentiment_data
                })

            return jsonify({
                'articles': articles_data,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': (total + per_page - 1) // per_page
            })

        finally:
            session.close()

    @app.route('/api/articles/<int:article_id>')
    def api_article_detail(article_id):
        """Get detailed article information."""
        session = db.get_session()

        try:
            article = session.query(Article).filter_by(id=article_id).first()

            if not article:
                return jsonify({'error': 'Article not found'}), 404

            # Get entities
            entity_mentions = session.query(EntityMention, Entity).join(
                Entity
            ).filter(
                EntityMention.article_id == article_id
            ).all()

            entities_data = [
                {
                    'name': entity.name,
                    'type': entity.entity_type,
                    'mention_count': mention.mention_count,
                    'prominence': mention.prominence
                }
                for mention, entity in entity_mentions
            ]

            # Get sentiment
            sentiment_data = None
            if article.sentiment:
                sentiment_data = {
                    'overall': article.sentiment.overall_sentiment,
                    'score': article.sentiment.sentiment_score,
                    'confidence': article.sentiment.confidence,
                    'subjectivity': article.sentiment.subjectivity
                }

            return jsonify({
                'id': article.id,
                'title': article.title,
                'description': article.description,
                'content': article.content,
                'source': article.source_name,
                'author': article.author,
                'url': article.url,
                'published_at': article.published_at.isoformat() if article.published_at else None,
                'country': article.country,
                'state': article.state,
                'city': article.city,
                'category': article.category,
                'topics': json.loads(article.topics) if article.topics else [],
                'entities': entities_data,
                'sentiment': sentiment_data
            })

        finally:
            session.close()

    @app.route('/api/alerts')
    def api_alerts():
        """Get all alerts."""
        session = db.get_session()

        try:
            alerts = session.query(Alert).order_by(desc(Alert.created_at)).all()

            alerts_data = []
            for alert in alerts:
                conditions = json.loads(alert.conditions) if alert.conditions else {}

                alerts_data.append({
                    'id': alert.id,
                    'name': alert.name,
                    'type': alert.alert_type,
                    'enabled': alert.enabled,
                    'conditions': conditions,
                    'country': alert.country,
                    'delivery_method': alert.delivery_method,
                    'trigger_count': alert.trigger_count or 0,
                    'last_triggered': alert.last_triggered.isoformat() if alert.last_triggered else None,
                    'created_at': alert.created_at.isoformat()
                })

            return jsonify({'alerts': alerts_data})

        finally:
            session.close()

    @app.route('/api/alerts/<int:alert_id>/triggers')
    def api_alert_triggers(alert_id):
        """Get trigger history for an alert."""
        session = db.get_session()

        try:
            triggers = session.query(AlertTrigger).filter_by(
                alert_id=alert_id
            ).order_by(
                desc(AlertTrigger.triggered_at)
            ).limit(50).all()

            triggers_data = []
            for trigger in triggers:
                triggers_data.append({
                    'id': trigger.id,
                    'triggered_at': trigger.triggered_at.isoformat(),
                    'article_count': len(json.loads(trigger.article_ids)),
                    'article_ids': json.loads(trigger.article_ids),
                    'reason': trigger.trigger_reason,
                    'delivered': trigger.delivered,
                    'error': trigger.delivery_error
                })

            return jsonify({'triggers': triggers_data})

        finally:
            session.close()

    @app.route('/api/alerts/<int:alert_id>/toggle', methods=['POST'])
    def api_alert_toggle(alert_id):
        """Toggle alert enabled/disabled."""
        session = db.get_session()

        try:
            alert = session.query(Alert).filter_by(id=alert_id).first()

            if not alert:
                return jsonify({'error': 'Alert not found'}), 404

            alert.enabled = not alert.enabled
            session.commit()

            return jsonify({
                'success': True,
                'enabled': alert.enabled
            })

        finally:
            session.close()

    @app.route('/api/entities')
    def api_entities():
        """Get entities with statistics."""
        session = db.get_session()

        try:
            # Pagination
            page = request.args.get('page', 1, type=int)
            per_page = request.args.get('per_page', 50, type=int)

            # Filters
            entity_type = request.args.get('type')
            search = request.args.get('search')

            query = session.query(Entity)

            if entity_type:
                query = query.filter(Entity.entity_type == entity_type.upper())

            if search:
                query = query.filter(Entity.name.ilike(f'%{search}%'))

            # Get total
            total = query.count()

            # Order by article count
            query = query.order_by(desc(Entity.article_count))
            entities = query.limit(per_page).offset((page - 1) * per_page).all()

            entities_data = []
            for entity in entities:
                entities_data.append({
                    'id': entity.id,
                    'name': entity.name,
                    'type': entity.entity_type,
                    'article_count': entity.article_count,
                    'total_mentions': entity.total_mentions,
                    'first_seen': entity.first_seen.isoformat(),
                    'last_seen': entity.last_seen.isoformat()
                })

            return jsonify({
                'entities': entities_data,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': (total + per_page - 1) // per_page
            })

        finally:
            session.close()

    @app.route('/api/daemon/status')
    def api_daemon_status():
        """Get daemon status."""
        status = daemon.status()
        if status['running']:
            config = daemon.get_config()
            status['config'] = config
        return jsonify(status)

    @app.route('/api/daemon/start', methods=['POST'])
    def api_daemon_start():
        """Start the daemon."""
        status = daemon.status()
        if status['running']:
            return jsonify({'error': 'Daemon already running'}), 400

        success = daemon.start()
        return jsonify({'success': success})

    @app.route('/api/daemon/stop', methods=['POST'])
    def api_daemon_stop():
        """Stop the daemon."""
        success = daemon.stop()
        return jsonify({'success': success})

    @app.route('/api/config/keys', methods=['GET'])
    def api_config_keys():
        """Get API key configuration status."""
        from .config import Config
        config = Config()

        keys_status = {
            'newsapi': {
                'configured': bool(config.newsapi_key),
                'masked_key': f"{config.newsapi_key[:8]}...{config.newsapi_key[-4:]}" if config.newsapi_key else None
            },
            'newsdata': {
                'configured': bool(config.newsdata_key),
                'masked_key': f"{config.newsdata_key[:8]}...{config.newsdata_key[-4:]}" if config.newsdata_key else None
            },
            'mediastack': {
                'configured': bool(config.mediastack_key),
                'masked_key': f"{config.mediastack_key[:8]}...{config.mediastack_key[-4:]}" if config.mediastack_key else None
            },
            'guardian': {
                'configured': bool(config.guardian_key),
                'masked_key': f"{config.guardian_key[:8]}...{config.guardian_key[-4:]}" if config.guardian_key else None
            },
            'openai': {
                'configured': bool(config.openai_key),
                'masked_key': f"{config.openai_key[:8]}...{config.openai_key[-4:]}" if config.openai_key else None
            },
            'anthropic': {
                'configured': bool(config.anthropic_key),
                'masked_key': f"{config.anthropic_key[:8]}...{config.anthropic_key[-4:]}" if config.anthropic_key else None
            },
            'deepl': {
                'configured': bool(config.deepl_key),
                'masked_key': f"{config.deepl_key[:8]}...{config.deepl_key[-4:]}" if config.deepl_key else None
            }
        }

        return jsonify(keys_status)

    @app.route('/api/config/keys', methods=['POST'])
    def api_config_keys_update():
        """Update API keys in .env file."""
        import os
        from pathlib import Path

        data = request.json
        env_path = Path('.env')

        # Read current .env file
        env_lines = []
        if env_path.exists():
            with open(env_path, 'r') as f:
                env_lines = f.readlines()

        # Map of key names to env var names
        key_mapping = {
            'newsapi': 'NEWSAPI_KEY',
            'newsdata': 'NEWSDATA_API_KEY',
            'mediastack': 'MEDIASTACK_API_KEY',
            'guardian': 'GUARDIAN_API_KEY',
            'openai': 'OPENAI_API_KEY',
            'anthropic': 'ANTHROPIC_API_KEY',
            'deepl': 'DEEPL_API_KEY'
        }

        # Update or add keys
        for key_name, env_var in key_mapping.items():
            if key_name in data and data[key_name]:
                key_value = data[key_name].strip()
                if key_value:
                    # Find and update existing key
                    found = False
                    for i, line in enumerate(env_lines):
                        if line.startswith(f"{env_var}="):
                            env_lines[i] = f"{env_var}={key_value}\n"
                            found = True
                            break

                    # Add new key if not found
                    if not found:
                        env_lines.append(f"{env_var}={key_value}\n")

        # Write back to .env file
        with open(env_path, 'w') as f:
            f.writelines(env_lines)

        # Reload environment variables
        from dotenv import load_dotenv
        load_dotenv(override=True)

        return jsonify({'success': True, 'message': 'API keys updated successfully'})

    return app


def run_server(host='0.0.0.0', port=5000, db_path='terraintel.db', debug=False):
    """Run the Flask development server."""
    app = create_app(db_path)
    app.run(host=host, port=port, debug=debug)
