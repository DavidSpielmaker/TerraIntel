"""Test script for Phase 1.3: Article Clustering and Framing Analysis.

This script tests the clustering and framing analysis features.
"""

import sys
import os
from datetime import datetime, timedelta

# Add terraintel to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from terraintel.database import DatabaseManager, Article
from terraintel.clustering import ArticleClusterer, calculate_article_similarity
from terraintel.framing_analyzer import FramingAnalyzer


def create_test_articles(session):
    """Create test articles for clustering."""
    print("\n=== Creating Test Articles ===")

    # Story 1: AI Regulation (multiple sources)
    articles_ai = [
        {
            'title': 'EU Approves New AI Regulation Framework',
            'description': 'European Union lawmakers approved comprehensive regulations for artificial intelligence systems.',
            'source_name': 'BBC News',
            'url': 'https://example.com/ai-reg-1',
            'published_at': datetime.utcnow() - timedelta(hours=2)
        },
        {
            'title': 'Europe Passes Groundbreaking AI Rules',
            'description': 'The European Parliament has passed landmark legislation to regulate AI technologies.',
            'source_name': 'CNN',
            'url': 'https://example.com/ai-reg-2',
            'published_at': datetime.utcnow() - timedelta(hours=1)
        },
        {
            'title': 'AI Regulation: EU Sets Global Standard',
            'description': 'New artificial intelligence regulations from the EU could set precedent worldwide.',
            'source_name': 'Reuters',
            'url': 'https://example.com/ai-reg-3',
            'published_at': datetime.utcnow() - timedelta(minutes=30)
        }
    ]

    # Story 2: Climate Summit (multiple sources)
    articles_climate = [
        {
            'title': 'Climate Summit Reaches Historic Agreement',
            'description': 'World leaders agreed to accelerate emissions reductions at the climate summit.',
            'source_name': 'The Guardian',
            'url': 'https://example.com/climate-1',
            'published_at': datetime.utcnow() - timedelta(hours=3)
        },
        {
            'title': 'Global Climate Deal Announced at Summit',
            'description': 'Nations commit to ambitious climate targets in landmark agreement.',
            'source_name': 'New York Times',
            'url': 'https://example.com/climate-2',
            'published_at': datetime.utcnow() - timedelta(hours=2, minutes=30)
        }
    ]

    # Unrelated story
    articles_other = [
        {
            'title': 'Local Restaurant Opens Downtown',
            'description': 'A new Italian restaurant opened its doors in the city center.',
            'source_name': 'Local News',
            'url': 'https://example.com/restaurant-1',
            'published_at': datetime.utcnow() - timedelta(hours=1)
        }
    ]

    all_test_data = articles_ai + articles_climate + articles_other

    created_articles = []
    for data in all_test_data:
        # Add required fields
        import hashlib
        data['url_hash'] = hashlib.sha256(data['url'].encode()).hexdigest()
        data['fetched_at'] = datetime.utcnow()
        data['country'] = 'test'

        article = Article(**data)
        session.add(article)
        created_articles.append(article)

    session.commit()
    print(f"✓ Created {len(created_articles)} test articles")

    return created_articles


def test_article_similarity():
    """Test article similarity calculation."""
    print("\n=== Testing Article Similarity ===")

    db = DatabaseManager('test_clustering.db')
    db.init_db()
    session = db.get_session()

    try:
        articles = create_test_articles(session)

        # Test similarity between AI articles (should be high)
        ai_articles = [a for a in articles if 'AI' in a.title or 'artificial' in (a.description or '').lower()]

        if len(ai_articles) >= 2:
            similarity = calculate_article_similarity(ai_articles[0], ai_articles[1], method='tfidf')
            print(f"\nSimilarity between AI articles: {similarity:.3f}")
            print(f"  Article 1: {ai_articles[0].title}")
            print(f"  Article 2: {ai_articles[1].title}")

            if similarity > 0.3:
                print("✓ High similarity detected (as expected)")
            else:
                print("✗ Similarity lower than expected")

        # Test similarity between unrelated articles (should be low)
        climate_articles = [a for a in articles if 'Climate' in a.title]
        local_articles = [a for a in articles if 'Restaurant' in a.title]

        if climate_articles and local_articles:
            similarity = calculate_article_similarity(climate_articles[0], local_articles[0], method='tfidf')
            print(f"\nSimilarity between unrelated articles: {similarity:.3f}")
            print(f"  Article 1: {climate_articles[0].title}")
            print(f"  Article 2: {local_articles[0].title}")

            if similarity < 0.2:
                print("✓ Low similarity detected (as expected)")
            else:
                print("⚠ Similarity higher than expected")

    finally:
        session.close()


def test_clustering():
    """Test article clustering."""
    print("\n=== Testing Article Clustering ===")

    db = DatabaseManager('test_clustering.db')
    session = db.get_session()

    try:
        # Get all articles
        articles = session.query(Article).all()
        print(f"\nClustering {len(articles)} articles...")

        clusterer = ArticleClusterer(db)

        # Test TF-IDF clustering
        print("\nUsing TF-IDF method:")
        clusters_tfidf = clusterer.cluster_articles_tfidf(articles, min_similarity=0.3)
        print(f"  Found {len(clusters_tfidf)} clusters")

        for i, cluster in enumerate(clusters_tfidf):
            if len(cluster) > 1:
                print(f"\n  Cluster {i+1} ({len(cluster)} articles):")
                for article in cluster:
                    print(f"    • {article.title} ({article.source_name})")

        # Save clusters
        saved_clusters = clusterer.save_clusters(clusters_tfidf, method='tfidf')
        print(f"\n✓ Saved {len(saved_clusters)} multi-article clusters to database")

        return saved_clusters

    finally:
        session.close()


def test_framing_analysis(clusters):
    """Test framing analysis."""
    print("\n=== Testing Framing Analysis ===")

    if not clusters:
        print("⚠ No clusters available for framing analysis")
        return

    db = DatabaseManager('test_clustering.db')
    analyzer = FramingAnalyzer(db)

    for cluster in clusters:
        print(f"\nAnalyzing framing for Cluster #{cluster.id}: {cluster.topic}")

        try:
            # Analyze framing
            framing_analyses = analyzer.analyze_cluster_framing(cluster.id)

            if framing_analyses:
                print(f"✓ Generated {len(framing_analyses)} framing analyses")

                # Get comparison
                comparison = analyzer.compare_source_framing(cluster.id)

                if comparison and comparison.get('sources'):
                    print("\nFraming Comparison:")

                    print("  Sentiment:")
                    for source, sentiment in comparison['sentiment_comparison'].items():
                        label = "positive" if sentiment > 0.2 else "negative" if sentiment < -0.2 else "neutral"
                        print(f"    {source}: {sentiment:.2f} ({label})")

                    print("\n  Framing Categories:")
                    for source, category in comparison['framing_categories'].items():
                        print(f"    {source}: {category}")

                    print("\n  Distinctive Words:")
                    for source, data in comparison['sources'].items():
                        words = data.get('distinctive_words', {})
                        if words:
                            top_words = list(words.keys())[:3]
                            print(f"    {source}: {', '.join(top_words)}")

                else:
                    print("✗ No comparison data available")
            else:
                print("✗ No framing analyses generated")

        except Exception as e:
            print(f"✗ Framing analysis failed: {e}")
            import traceback
            traceback.print_exc()


def test_source_patterns():
    """Test source bias pattern analysis."""
    print("\n=== Testing Source Bias Pattern Analysis ===")

    db = DatabaseManager('test_clustering.db')
    analyzer = FramingAnalyzer(db)

    # Test with one of our test sources
    source_name = "BBC News"
    print(f"\nAnalyzing patterns for: {source_name}")

    try:
        patterns = analyzer.analyze_source_bias_patterns(source_name, days=1)

        if 'error' in patterns:
            print(f"⚠ {patterns['error']}")
        else:
            print(f"✓ Analysis completed")
            print(f"  Stories analyzed: {patterns['analysis_count']}")
            print(f"  Average sentiment: {patterns['avg_sentiment']:.2f}")
            print(f"  Dominant framing: {patterns['dominant_framing']}")
            print(f"  Framing distribution: {patterns['framing_distribution']}")

    except Exception as e:
        print(f"✗ Source analysis failed: {e}")
        import traceback
        traceback.print_exc()


def cleanup():
    """Clean up test database."""
    print("\n=== Cleanup ===")
    import os
    if os.path.exists('test_clustering.db'):
        os.remove('test_clustering.db')
        print("✓ Test database removed")


def main():
    """Run all tests."""
    print("=" * 60)
    print("Phase 1.3 Testing: Article Clustering & Framing Analysis")
    print("=" * 60)

    try:
        # Test similarity calculation
        test_article_similarity()

        # Test clustering
        clusters = test_clustering()

        # Test framing analysis
        if clusters:
            test_framing_analysis(clusters)

        # Test source pattern analysis
        test_source_patterns()

        print("\n" + "=" * 60)
        print("✓ All tests completed!")
        print("=" * 60)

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
            print("\nTest database preserved at: test_clustering.db")


if __name__ == '__main__':
    main()
