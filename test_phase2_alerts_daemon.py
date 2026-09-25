"""Test script for Phase 2: Alerting & Automation.

This script tests the alert system and daemon functionality.
"""

import sys
import os
from datetime import datetime, timedelta
import json

# Add terraintel to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from terraintel.database import DatabaseManager, Article, Alert, AlertTrigger
from terraintel.alert_engine import AlertEngine
from terraintel.alert_delivery import AlertDelivery


def create_test_articles(session):
    """Create test articles for alert testing."""
    print("\n=== Creating Test Articles ===")

    test_articles = [
        {
            'title': 'OpenAI Announces New GPT Model',
            'description': 'OpenAI has released a groundbreaking new language model with enhanced capabilities.',
            'source_name': 'TechCrunch',
            'url': 'https://example.com/openai-gpt-1',
            'published_at': datetime.utcnow() - timedelta(hours=1),
            'country': 'us',
            'category': 'technology'
        },
        {
            'title': 'AI Regulation Debate Intensifies',
            'description': 'Lawmakers debate new artificial intelligence regulations amid growing concerns.',
            'source_name': 'Reuters',
            'url': 'https://example.com/ai-reg-1',
            'published_at': datetime.utcnow() - timedelta(hours=2),
            'country': 'us',
            'category': 'politics'
        },
        {
            'title': 'Stock Markets Rally on Tech Gains',
            'description': 'Major stock indices reached new highs driven by technology sector performance.',
            'source_name': 'Bloomberg',
            'url': 'https://example.com/stocks-1',
            'published_at': datetime.utcnow() - timedelta(hours=3),
            'country': 'us',
            'category': 'business'
        },
        {
            'title': 'Climate Summit Begins in Geneva',
            'description': 'World leaders gather for crucial climate change negotiations.',
            'source_name': 'BBC News',
            'url': 'https://example.com/climate-1',
            'published_at': datetime.utcnow() - timedelta(hours=4),
            'country': 'ch',
            'category': 'politics'
        },
        {
            'title': 'Tech Giants Face Antitrust Scrutiny',
            'description': 'Regulators investigate major technology companies for potential monopolistic practices.',
            'source_name': 'Wall Street Journal',
            'url': 'https://example.com/antitrust-1',
            'published_at': datetime.utcnow() - timedelta(hours=5),
            'country': 'us',
            'category': 'business'
        }
    ]

    created = []
    for data in test_articles:
        # Add required fields
        import hashlib
        data['url_hash'] = hashlib.sha256(data['url'].encode()).hexdigest()
        data['fetched_at'] = datetime.utcnow()

        article = Article(**data)
        session.add(article)
        created.append(article)

    session.commit()
    print(f"✓ Created {len(created)} test articles")

    return created


def test_keyword_alert(session, articles):
    """Test keyword-based alerts."""
    print("\n=== Testing Keyword Alert ===")

    # Create a keyword alert for "OpenAI"
    alert = Alert(
        name="OpenAI Mentions",
        alert_type="keyword",
        conditions=json.dumps({
            "keywords": ["OpenAI", "GPT"],
            "min_articles": 1,
            "time_window_hours": 24
        }),
        delivery_method="cli",
        enabled=True
    )

    session.add(alert)
    session.commit()

    print(f"Created alert: {alert.name} (ID: {alert.id})")

    # Evaluate the alert
    engine = AlertEngine(session)
    result = engine.evaluate_alert(alert)

    print(f"Alert triggered: {result['triggered']}")
    if result['triggered']:
        print(f"Matching articles: {len(result['matching_articles'])}")
        print(f"Trigger reason: {result['trigger_reason']}")

        # Record the trigger (matching_articles are already IDs)
        article_ids = result['matching_articles']
        trigger = engine.record_trigger(alert.id, article_ids, result['trigger_reason'])
        print(f"✓ Recorded trigger ID: {trigger.id}")

        return True
    else:
        print("✗ Alert did not trigger (expected to trigger)")
        return False


def test_volume_alert(session, articles):
    """Test volume-based alerts."""
    print("\n=== Testing Volume Alert ===")

    # Create a volume alert
    alert = Alert(
        name="High Article Volume",
        alert_type="volume",
        conditions=json.dumps({
            "threshold": 3,
            "time_window_hours": 24,
            "country": "us"
        }),
        delivery_method="cli",
        enabled=True
    )

    session.add(alert)
    session.commit()

    print(f"Created alert: {alert.name} (ID: {alert.id})")

    # Evaluate the alert
    engine = AlertEngine(session)
    result = engine.evaluate_alert(alert)

    print(f"Alert triggered: {result['triggered']}")
    if result['triggered']:
        print(f"Matching articles: {len(result['matching_articles'])}")
        print(f"Trigger reason: {result['trigger_reason']}")
        return True
    else:
        print("✗ Alert did not trigger (expected to trigger)")
        return False


def test_topic_alert(session, articles):
    """Test topic-based alerts."""
    print("\n=== Testing Topic Alert ===")

    # Create a topic alert
    alert = Alert(
        name="Technology News",
        alert_type="topic",
        conditions=json.dumps({
            "topics": ["technology"],
            "min_articles": 1,
            "time_window_hours": 24
        }),
        delivery_method="cli",
        enabled=True
    )

    session.add(alert)
    session.commit()

    print(f"Created alert: {alert.name} (ID: {alert.id})")

    # Evaluate the alert
    engine = AlertEngine(session)
    result = engine.evaluate_alert(alert)

    print(f"Alert triggered: {result['triggered']}")
    if result['triggered']:
        print(f"Matching articles: {len(result['matching_articles'])}")
        print(f"Trigger reason: {result['trigger_reason']}")
        return True
    else:
        print("✗ Alert did not trigger (expected to trigger)")
        return False


def test_alert_delivery(session):
    """Test alert delivery system."""
    print("\n=== Testing Alert Delivery ===")

    # Get a triggered alert
    trigger = session.query(AlertTrigger).filter(AlertTrigger.delivered == False).first()

    if not trigger:
        print("⚠ No undelivered triggers found")
        return False

    # Get articles
    article_ids = json.loads(trigger.article_ids) if trigger.article_ids else []
    articles = session.query(Article).filter(Article.id.in_(article_ids)).all()

    # Create delivery system
    delivery = AlertDelivery()

    # Test CLI delivery
    print(f"Delivering trigger ID {trigger.id} via CLI...")
    success, error = delivery.deliver(
        alert_name="Test Alert",
        trigger_reason=trigger.trigger_reason,
        articles=articles,
        delivery_method="cli",
        delivery_config={}
    )

    if success:
        print("✓ CLI delivery successful")

        # Mark as delivered
        engine = AlertEngine(session)
        engine.mark_delivered(trigger.id, success=True)
        return True
    else:
        print(f"✗ CLI delivery failed: {error}")
        return False


def test_evaluate_all_alerts(session):
    """Test evaluating all alerts at once."""
    print("\n=== Testing Evaluate All Alerts ===")

    engine = AlertEngine(session)
    triggered_alerts = engine.evaluate_all_alerts()

    print(f"Evaluated all enabled alerts")
    print(f"Triggered: {len(triggered_alerts)} alerts")

    for result in triggered_alerts:
        print(f"  - {result['alert_name']}: {len(result['matching_articles'])} articles")

    return len(triggered_alerts) > 0


def test_alert_history(session):
    """Test alert trigger history."""
    print("\n=== Testing Alert History ===")

    # Get all alerts
    alerts = session.query(Alert).all()

    for alert in alerts:
        triggers = session.query(AlertTrigger).filter(
            AlertTrigger.alert_id == alert.id
        ).all()

        print(f"\nAlert: {alert.name} (ID: {alert.id})")
        print(f"  Total triggers: {len(triggers)}")
        print(f"  Delivered: {sum(1 for t in triggers if t.delivered)}")
        print(f"  Pending: {sum(1 for t in triggers if not t.delivered)}")

        if triggers:
            latest = max(triggers, key=lambda t: t.triggered_at)
            print(f"  Latest trigger: {latest.triggered_at.strftime('%Y-%m-%d %H:%M')}")

    return True


def test_daemon_config():
    """Test daemon configuration."""
    print("\n=== Testing Daemon Configuration ===")

    try:
        from terraintel.daemon import TerraIntelDaemon

        daemon = TerraIntelDaemon(db_path='test_alerts.db')

        # Get default config
        config = daemon.get_config()
        print("Default daemon configuration:")
        print(f"  Check interval: {config['check_interval']} minutes")
        print(f"  Fetch interval: {config['fetch_interval']} minutes")
        print(f"  Countries: {config.get('countries', [])}")
        print(f"  Topics: {config.get('topics', [])}")

        # Test set config
        daemon.set_config(check_interval=10, fetch_interval=60)
        new_config = daemon.get_config()
        print("\nUpdated configuration:")
        print(f"  Check interval: {new_config['check_interval']} minutes")
        print(f"  Fetch interval: {new_config['fetch_interval']} minutes")

        if new_config['check_interval'] == 10 and new_config['fetch_interval'] == 60:
            print("✓ Configuration update successful")
            return True
        else:
            print("✗ Configuration update failed")
            return False

    except Exception as e:
        print(f"✗ Daemon configuration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def cleanup():
    """Clean up test database."""
    print("\n=== Cleanup ===")
    import os
    if os.path.exists('test_alerts.db'):
        os.remove('test_alerts.db')
        print("✓ Test database removed")


def main():
    """Run all tests."""
    print("=" * 60)
    print("Phase 2 Testing: Alerting & Automation")
    print("=" * 60)

    test_results = []

    try:
        # Initialize database
        db = DatabaseManager('test_alerts.db')
        db.init_db()
        session = db.get_session()

        # Create test data
        articles = create_test_articles(session)

        # Run tests
        test_results.append(("Keyword Alert", test_keyword_alert(session, articles)))
        test_results.append(("Volume Alert", test_volume_alert(session, articles)))
        test_results.append(("Topic Alert", test_topic_alert(session, articles)))
        test_results.append(("Alert Delivery", test_alert_delivery(session)))
        test_results.append(("Evaluate All Alerts", test_evaluate_all_alerts(session)))
        test_results.append(("Alert History", test_alert_history(session)))
        test_results.append(("Daemon Config", test_daemon_config()))

        session.close()

        # Print results
        print("\n" + "=" * 60)
        print("Test Results Summary")
        print("=" * 60)

        passed = sum(1 for _, result in test_results if result)
        total = len(test_results)

        for test_name, result in test_results:
            status = "✓ PASS" if result else "✗ FAIL"
            print(f"{status}: {test_name}")

        print(f"\nTotal: {passed}/{total} tests passed")

        if passed == total:
            print("\n✓ All tests passed!")
        else:
            print(f"\n⚠ {total - passed} test(s) failed")

    except Exception as e:
        print(f"\n✗ Test suite failed: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Cleanup
        response = input("\nDelete test database? (y/n): ")
        if response.lower() == 'y':
            cleanup()
        else:
            print("\nTest database preserved at: test_alerts.db")


if __name__ == '__main__':
    main()
