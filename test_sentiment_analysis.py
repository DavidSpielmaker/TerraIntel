"""Test script for sentiment analysis functionality."""

from terraintel.database import DatabaseManager, Article
from terraintel.sentiment_analyzer import SentimentAnalyzer

def test_sentiment_analysis():
    """Test sentiment analysis on existing articles."""
    print("🧪 Testing Sentiment Analysis System\n")

    # Initialize database
    db = DatabaseManager('terraintel.db')
    session = db.get_session()

    # Create sentiment analyzer
    analyzer = SentimentAnalyzer(method='vader')

    # Get a few recent articles
    articles = session.query(Article).limit(10).all()

    if not articles:
        print("❌ No articles found in database. Please fetch some articles first using:")
        print("   terraintel fetch --country us --limit 10")
        session.close()
        return

    print(f"Found {len(articles)} articles to analyze\n")

    # Analyze each article
    positive_count = 0
    negative_count = 0
    neutral_count = 0

    for i, article in enumerate(articles, 1):
        print(f"\n{'='*80}")
        print(f"Article {i}/{len(articles)}")
        print(f"Title: {article.title[:80]}...")
        print(f"{'='*80}\n")

        # Analyze sentiment
        sentiment_data = analyzer.analyze_article_with_entities(
            article_id=article.id,
            session=session,
            title=article.title,
            description=article.description,
            content=article.content
        )

        overall = sentiment_data['overall']
        entity_sentiments = sentiment_data.get('entity_sentiments', {})

        # Store in database
        analyzer.store_sentiment_analysis(session, article.id, sentiment_data)

        # Display results
        sentiment_emoji = {
            'positive': '😊',
            'negative': '😠',
            'neutral': '😐'
        }.get(overall['sentiment'], '•')

        print(f"{sentiment_emoji} Overall Sentiment: {overall['sentiment'].upper()} (score: {overall['score']:+.3f})")
        print(f"   Confidence: {overall['confidence']:.2f}")
        if overall.get('subjectivity'):
            print(f"   Subjectivity: {overall['subjectivity']:.2f}")

        # Count sentiments
        if overall['sentiment'] == 'positive':
            positive_count += 1
        elif overall['sentiment'] == 'negative':
            negative_count += 1
        else:
            neutral_count += 1

        # Show entity-specific sentiment
        if entity_sentiments:
            print(f"\n   Entity-Specific Sentiments ({len(entity_sentiments)} entities):")
            for entity_name, sentiment in list(entity_sentiments.items())[:5]:
                entity_emoji = {
                    'positive': '😊',
                    'negative': '😠',
                    'neutral': '😐'
                }.get(sentiment['sentiment'], '•')
                print(f"      {entity_emoji} {entity_name}: {sentiment['sentiment']} ({sentiment['score']:+.2f})")

    # Summary
    print(f"\n\n{'='*80}")
    print("📊 Sentiment Analysis Summary")
    print(f"{'='*80}\n")

    total = len(articles)
    print(f"Total Articles Analyzed: {total}")
    print(f"😊 Positive: {positive_count} ({positive_count/total*100:.1f}%)")
    print(f"😐 Neutral:  {neutral_count} ({neutral_count/total*100:.1f}%)")
    print(f"😠 Negative: {negative_count} ({negative_count/total*100:.1f}%)")

    # Test a sample query
    print(f"\n\nTesting database query...")
    from terraintel.database import SentimentAnalysis
    sentiment_records = session.query(SentimentAnalysis).limit(3).all()

    if sentiment_records:
        print(f"✓ Found {len(sentiment_records)} sentiment records in database:")
        for record in sentiment_records:
            print(f"  - Article {record.article_id}: {record.overall_sentiment} ({record.sentiment_score:+.2f})")

    session.close()
    print("\n✅ Sentiment analysis test completed!")


if __name__ == '__main__':
    test_sentiment_analysis()
