"""Test script for entity tracking functionality."""

from terraintel.database import DatabaseManager
from terraintel.entity_tracker import EntityTracker
from terraintel.processor import ArticleProcessor

def test_entity_extraction():
    """Test entity extraction on existing articles."""
    print("🧪 Testing Entity Tracking System\n")

    # Initialize database
    db = DatabaseManager('terraintel.db')
    session = db.get_session()

    # Create entity tracker
    tracker = EntityTracker(session)

    # Get a few recent articles
    from terraintel.database import Article
    articles = session.query(Article).limit(5).all()

    if not articles:
        print("❌ No articles found in database. Please fetch some articles first using:")
        print("   terraintel fetch --country us --limit 10")
        session.close()
        return

    print(f"Found {len(articles)} articles to process\n")

    # Process each article for entities
    for i, article in enumerate(articles, 1):
        print(f"\n{'='*80}")
        print(f"Article {i}/{len(articles)}")
        print(f"Title: {article.title[:80]}...")
        print(f"{'='*80}\n")

        # Extract entities
        entity_count = tracker.process_article_entities(
            article_id=article.id,
            title=article.title,
            description=article.description,
            content=article.content
        )

        print(f"✓ Extracted {entity_count} unique entities\n")

        # Get entities for this article
        from terraintel.database import EntityMention
        mentions = session.query(EntityMention).filter_by(article_id=article.id).all()

        if mentions:
            print("Entities found:")
            for mention in mentions[:10]:  # Show first 10
                entity = mention.entity
                prominence_stars = "★" * int(mention.prominence * 3)
                print(f"  • {entity.name} ({entity.entity_type}) - {mention.mention_count} mentions {prominence_stars}")
                if mention.context:
                    print(f"    Context: \"{mention.context[:100]}...\"")
        else:
            print("  No entities extracted")

    print(f"\n\n{'='*80}")
    print("📊 Overall Statistics")
    print(f"{'='*80}\n")

    # Get overall stats
    stats = tracker.get_entity_stats()
    print(f"Total entities tracked: {stats['total_entities']}\n")

    print("Entity types:")
    for entity_type, count in stats['type_breakdown'].items():
        print(f"  {entity_type}: {count}")

    print("\nTop entities:")
    for i, entity in enumerate(stats['top_entities'][:10], 1):
        print(f"  {i}. {entity['name']} ({entity['type']}) - {entity['mentions']} mentions in {entity['articles']} articles")

    session.close()
    print("\n✅ Entity tracking test completed!")


if __name__ == '__main__':
    test_entity_extraction()
