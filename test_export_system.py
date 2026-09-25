"""Test suite for TerraIntel export system (Phase 4.1)."""

import os
import json
import tempfile
from datetime import datetime, timedelta
from terraintel.database import DatabaseManager, Article, Summary, Entity, EntityMention, SentimentAnalysis
from terraintel.exporters import MarkdownExporter, JSONExporter, CSVExporter

# Try to import PDF exporter (requires system libraries)
try:
    from terraintel.exporters import PDFExporter
    PDF_AVAILABLE = True
except (ImportError, OSError):
    PDF_AVAILABLE = False
    print("Warning: PDF export not available (missing system libraries)")


class TestExportSystem:
    """Test the export system functionality."""

    @classmethod
    def setup_class(cls):
        """Set up test database with sample data."""
        # Create temporary database
        cls.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        cls.db_path = cls.temp_db.name
        cls.temp_db.close()

        # Initialize database
        cls.db = DatabaseManager(cls.db_path)
        cls.db.init_db()
        cls.session = cls.db.get_session()

        # Create sample articles
        cls.articles = cls._create_sample_articles()

        print(f"\n✓ Test database created: {cls.db_path}")
        print(f"✓ Created {len(cls.articles)} sample articles")

    @classmethod
    def _create_sample_articles(cls):
        """Create sample articles for testing."""
        articles = []

        # Article 1: US politics with full analysis
        article1 = Article(
            source_name="Reuters",
            title="Major Policy Announcement on Climate Change",
            author="John Doe",
            url="https://example.com/article1",
            url_hash="hash1",
            content="The government announced a major new policy on climate change today. This comprehensive plan aims to reduce carbon emissions by 50% over the next decade. Experts are calling it a landmark decision that could reshape the energy sector.",
            description="Government unveils ambitious climate policy",
            published_at=datetime.utcnow() - timedelta(hours=2),
            country="us",
            state="DC",
            category="politics",
            topics='["politics", "environment", "energy"]',
            detected_language="en"
        )
        cls.session.add(article1)
        cls.session.flush()

        # Add summary
        summary1 = Summary(
            article_id=article1.id,
            language="en",
            summary_text="Government announces 50% carbon emission reduction target over 10 years, marking major climate policy shift.",
            summary_method="extractive"
        )
        cls.session.add(summary1)

        # Add entity
        entity1 = Entity(
            entity_type="organization",
            name="Government",
            canonical_name="US Government"
        )
        cls.session.add(entity1)
        cls.session.flush()

        mention1 = EntityMention(
            entity_id=entity1.id,
            article_id=article1.id,
            mention_count=2,
            prominence=0.9
        )
        cls.session.add(mention1)

        # Add sentiment
        sentiment1 = SentimentAnalysis(
            article_id=article1.id,
            overall_sentiment="positive",
            sentiment_score=0.65,
            confidence=0.85,
            analysis_method="vader"
        )
        cls.session.add(sentiment1)

        articles.append(article1)

        # Article 2: UK business news
        article2 = Article(
            source_name="BBC News",
            title="Tech Startup Raises $100M in Series B Funding",
            author="Jane Smith",
            url="https://example.com/article2",
            url_hash="hash2",
            content="A London-based AI startup has secured $100 million in Series B funding, valuing the company at over $1 billion. The funding will be used to expand operations across Europe.",
            description="AI startup becomes unicorn with new funding round",
            published_at=datetime.utcnow() - timedelta(hours=5),
            country="gb",
            city="London",
            category="business",
            topics='["technology", "business", "AI"]',
            detected_language="en"
        )
        cls.session.add(article2)
        articles.append(article2)

        # Article 3: German security news
        article3 = Article(
            source_name="Deutsche Welle",
            title="Cybersecurity Threat Detected in Financial Sector",
            author="Hans Mueller",
            url="https://example.com/article3",
            url_hash="hash3",
            content="German authorities have detected a sophisticated cyber attack targeting major banks. Security experts are working to contain the threat.",
            description="Financial institutions face cyber attack",
            published_at=datetime.utcnow() - timedelta(hours=8),
            country="de",
            category="security",
            topics='["security", "technology", "finance"]',
            detected_language="de"
        )
        cls.session.add(article3)
        articles.append(article3)

        cls.session.commit()
        return articles

    @classmethod
    def teardown_class(cls):
        """Clean up test database."""
        cls.session.close()
        os.unlink(cls.db_path)
        print(f"\n✓ Test database cleaned up")

    def test_markdown_export(self):
        """Test Markdown export functionality."""
        print("\n[TEST] Markdown Export")

        exporter = MarkdownExporter()
        output_path = tempfile.mktemp(suffix='.md')

        try:
            # Prepare metadata
            metadata = exporter.prepare_metadata(
                self.articles,
                title="Test Report",
                description="Testing markdown export"
            )

            # Export
            data = {
                'articles': self.articles,
                'metadata': metadata,
                'include_content': False,
                'include_summary': True,
                'include_entities': True,
                'include_sentiment': True,
            }

            success = exporter.export(data, output_path)
            assert success, "Markdown export should succeed"
            assert os.path.exists(output_path), "Output file should exist"

            # Verify content
            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "Test Report" in content
                assert "Major Policy Announcement" in content
                assert "Table of Contents" in content

            print(f"  ✓ Exported to: {output_path}")
            print(f"  ✓ File size: {os.path.getsize(output_path)} bytes")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_json_export(self):
        """Test JSON export functionality."""
        print("\n[TEST] JSON Export")

        exporter = JSONExporter()
        output_path = tempfile.mktemp(suffix='.json')

        try:
            # Prepare metadata
            metadata = exporter.prepare_metadata(self.articles)

            # Export
            data = {
                'articles': self.articles,
                'metadata': metadata,
                'include_content': True,
                'include_summary': True,
                'include_entities': True,
                'include_sentiment': True,
                'pretty': True,
            }

            success = exporter.export(data, output_path)
            assert success, "JSON export should succeed"
            assert os.path.exists(output_path), "Output file should exist"

            # Verify JSON structure
            with open(output_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
                assert 'metadata' in json_data
                assert 'articles' in json_data
                assert len(json_data['articles']) == len(self.articles)
                assert json_data['articles'][0]['title'] == self.articles[0].title

            print(f"  ✓ Exported to: {output_path}")
            print(f"  ✓ Articles: {len(json_data['articles'])}")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_json_condensed_export(self):
        """Test condensed JSON export."""
        print("\n[TEST] JSON Condensed Export")

        exporter = JSONExporter()
        output_path = tempfile.mktemp(suffix='.json')

        try:
            metadata = exporter.prepare_metadata(self.articles)
            data = {
                'articles': self.articles,
                'metadata': metadata,
            }

            success = exporter.export_condensed(data, output_path)
            assert success, "Condensed JSON export should succeed"

            # Verify condensed structure
            with open(output_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
                assert 'articles' in json_data
                # Check that only essential fields are present
                first_article = json_data['articles'][0]
                assert 'id' in first_article
                assert 'title' in first_article
                assert 'content' not in first_article  # Should be excluded

            print(f"  ✓ Condensed export successful")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_csv_export(self):
        """Test CSV export functionality."""
        print("\n[TEST] CSV Export")

        exporter = CSVExporter()
        output_path = tempfile.mktemp(suffix='.csv')

        try:
            metadata = exporter.prepare_metadata(self.articles)

            data = {
                'articles': self.articles,
                'metadata': metadata,
                'include_content': False,
                'include_summary': True,
                'include_entities': True,
                'include_sentiment': True,
            }

            success = exporter.export(data, output_path)
            assert success, "CSV export should succeed"
            assert os.path.exists(output_path), "Output file should exist"

            # Verify CSV structure
            import pandas as pd
            df = pd.read_csv(output_path)
            assert len(df) == len(self.articles)
            assert 'title' in df.columns
            assert 'source' in df.columns

            print(f"  ✓ Exported {len(df)} rows")
            print(f"  ✓ Columns: {len(df.columns)}")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_excel_multi_sheet_export(self):
        """Test Excel multi-sheet export."""
        print("\n[TEST] Excel Multi-Sheet Export")

        exporter = CSVExporter()
        output_path = tempfile.mktemp(suffix='.xlsx')

        try:
            metadata = exporter.prepare_metadata(self.articles)
            data = {
                'articles': self.articles,
                'metadata': metadata,
            }

            success = exporter.export_multi_sheet(data, output_path)
            assert success, "Excel export should succeed"
            assert os.path.exists(output_path), "Output file should exist"

            # Verify sheets
            import pandas as pd
            excel_file = pd.ExcelFile(output_path)
            assert 'Articles' in excel_file.sheet_names
            assert 'Metadata' in excel_file.sheet_names

            print(f"  ✓ Sheets: {excel_file.sheet_names}")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_pdf_export_default(self):
        """Test PDF export with default template."""
        if not PDF_AVAILABLE:
            print("\n[TEST] PDF Export (Default Template) - SKIPPED (PDF not available)")
            return

        print("\n[TEST] PDF Export (Default Template)")

        exporter = PDFExporter()
        output_path = tempfile.mktemp(suffix='.pdf')

        try:
            metadata = exporter.prepare_metadata(
                self.articles,
                title="Intelligence Report",
                description="Generated by TerraIntel"
            )

            data = {
                'articles': self.articles,
                'metadata': metadata,
                'include_content': False,
                'include_summary': True,
                'include_entities': True,
                'include_sentiment': True,
                'template': 'default',
            }

            success = exporter.export(data, output_path)
            assert success, "PDF export should succeed"
            assert os.path.exists(output_path), "Output file should exist"
            assert os.path.getsize(output_path) > 0, "PDF should not be empty"

            print(f"  ✓ Exported to: {output_path}")
            print(f"  ✓ File size: {os.path.getsize(output_path)} bytes")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_pdf_export_executive(self):
        """Test PDF export with executive template."""
        if not PDF_AVAILABLE:
            print("\n[TEST] PDF Export (Executive Template) - SKIPPED (PDF not available)")
            return

        print("\n[TEST] PDF Export (Executive Template)")

        exporter = PDFExporter()
        output_path = tempfile.mktemp(suffix='.pdf')

        try:
            metadata = exporter.prepare_metadata(self.articles)

            data = {
                'articles': self.articles,
                'metadata': metadata,
                'include_content': False,
                'include_summary': True,
                'include_entities': False,
                'include_sentiment': True,
                'template': 'executive',
            }

            success = exporter.export(data, output_path)
            assert success, "Executive PDF export should succeed"
            assert os.path.exists(output_path), "Output file should exist"

            print(f"  ✓ Executive template exported successfully")

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)


def run_tests():
    """Run all tests."""
    print("=" * 60)
    print("TerraIntel Export System Test Suite")
    print("=" * 60)

    test = TestExportSystem()
    test.setup_class()

    try:
        # Run tests
        test.test_markdown_export()
        test.test_json_export()
        test.test_json_condensed_export()
        test.test_csv_export()
        test.test_excel_multi_sheet_export()
        test.test_pdf_export_default()
        test.test_pdf_export_executive()

        print("\n" + "=" * 60)
        print("✓ All tests passed!")
        print("=" * 60)

    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()

    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()

    finally:
        test.teardown_class()


if __name__ == '__main__':
    run_tests()
