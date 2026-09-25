"""Command-line interface for TerraIntel."""

import click
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from .database import DatabaseManager
from .config import Config
from .fetcher import ArticleFetcher
from .mediastack_fetcher import MediastackFetcher
from .guardian_fetcher import GuardianFetcher
from .rss_fetcher import RSSFetcher
from .newsdata_fetcher import NewsDataFetcher
from .translator import LanguageService
from .summarizer import Summarizer
from .processor import ArticleProcessor
from .brief import BriefGenerator


@click.group()
@click.version_option(version='0.1.0')
def cli():
    """TerraIntel - Global local news intelligence platform."""
    pass


@cli.command()
@click.option('--db-path', default='terraintel.db', help='Database file path')
def init(db_path):
    """Initialize TerraIntel database."""
    brief = BriefGenerator()

    try:
        db = DatabaseManager(db_path)
        db.init_db()
        brief.print_success(f"Database initialized at {db_path}")

        # Set default preferences
        session = db.get_session()
        config = Config(session)

        # Set defaults if not already set
        if not config.get_preference('preferred_language'):
            config.set_preferred_language('en')
            brief.print_info("Default language set to English (en)")

        if not config.get_preference('topics'):
            config.set_topics(['politics', 'energy', 'defense', 'economics', 'security'])
            brief.print_info("Default topics configured")

        if not config.get_preference('countries'):
            config.set_countries(['us'])
            brief.print_info("Default country set to US")

        session.close()

    except Exception as e:
        brief.print_error(f"Initialization failed: {e}")


@cli.command()
@click.option('--country', '-c', multiple=True, help='Country codes to fetch (e.g., us, gb, de)')
@click.option('--state', '-s', help='Filter by state/region (e.g., NY, California)')
@click.option('--city', help='Filter by city (e.g., "New York", Berlin)')
@click.option('--category', help='News category')
@click.option('--source', type=click.Choice(['newsapi', 'mediastack', 'guardian', 'rss', 'newsdata', 'all']), default='rss', help='News source to use')
@click.option('--translate/--no-translate', default=True, help='Translate articles')
@click.option('--summarize/--no-summarize', default=True, help='Generate summaries')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def fetch(country, state, city, category, source, translate, summarize, db_path):
    """Fetch fresh articles from news sources (NewsAPI, Mediastack, Guardian, RSS, NewsData.io)."""
    brief = BriefGenerator()

    # Initialize
    db = DatabaseManager(db_path)
    session = db.get_session()
    config = Config(session)

    # Determine countries to fetch
    countries = list(country) if country else config.get_countries()

    if not countries:
        brief.print_error("No countries specified. Use --country or configure via 'terraintel config'")
        session.close()
        return

    # Initialize services
    processor = ArticleProcessor(session)
    # Always initialize language service for language detection (even if not translating)
    lang_service = LanguageService()

    # Initialize summarizer with OpenAI if key available, otherwise extractive
    if summarize:
        openai_key = config.openai_key
        if openai_key:
            summarizer = Summarizer(api_key=openai_key, provider='openai')
            brief.print_info("Using OpenAI for summarization")
        else:
            summarizer = Summarizer(provider='extractive')
            brief.print_info("Using extractive summarization (set OPENAI_API_KEY for better results)")
    else:
        summarizer = None

    target_language = config.get_preferred_language()
    total_new = 0
    total_duplicates = 0

    # Build location description for display
    location_desc = f"{len(countries)} countries"
    if city:
        location_desc = f"{city}"
    elif state:
        location_desc = f"{state}"
    if city or state:
        location_desc += f" ({countries[0].upper()})" if len(countries) == 1 else ""

    brief.print_info(f"Fetching articles from {location_desc} using {source.upper()}...")

    for country_code in countries:
        fetch_desc = country_code.upper()
        if city:
            fetch_desc = f"{city}, {country_code.upper()}"
        elif state:
            fetch_desc = f"{state}, {country_code.upper()}"

        brief.print_info(f"Fetching from {fetch_desc}...")

        articles = []

        # Fetch from NewsAPI (doesn't support city/state filtering)
        if source in ['newsapi', 'all']:
            if city or state:
                brief.print_warning("NewsAPI doesn't support city/state filtering. Use GDELT for regional filtering.")
            elif not config.newsapi_key:
                brief.print_warning("NewsAPI key not configured. Skipping NewsAPI. Set NEWSAPI_KEY in .env file")
            else:
                fetcher = ArticleFetcher(config.newsapi_key)
                newsapi_articles = fetcher.fetch_by_country(
                    country_code,
                    category=category,
                    page_size=config.get_max_articles_per_fetch()
                )
                if newsapi_articles:
                    articles.extend(newsapi_articles)
                    brief.print_info(f"Retrieved {len(newsapi_articles)} articles from NewsAPI")

        # Fetch from Mediastack
        if source in ['mediastack', 'all']:
            if city or state:
                brief.print_warning("Mediastack doesn't support city/state filtering.")
            elif not config.mediastack_key:
                brief.print_warning("Mediastack key not configured. Skipping Mediastack. Set MEDIASTACK_API_KEY in .env file")
            else:
                mediastack_fetcher = MediastackFetcher(config.mediastack_key)
                mediastack_articles = mediastack_fetcher.fetch_by_country(
                    country_code,
                    limit=min(config.get_max_articles_per_fetch(), 25)  # Free tier is limited
                )
                if mediastack_articles:
                    articles.extend(mediastack_articles)
                    brief.print_info(f"Retrieved {len(mediastack_articles)} articles from Mediastack")

        # Fetch from The Guardian
        if source in ['guardian', 'all']:
            if city or state:
                brief.print_warning("Guardian API doesn't support city/state filtering. Use GDELT for regional filtering.")
            elif not config.guardian_key:
                brief.print_warning("Guardian key not configured. Skipping Guardian. Set GUARDIAN_API_KEY in .env file")
            else:
                guardian_fetcher = GuardianFetcher(config.guardian_key)
                # Fetch from last 24 hours
                from_date = datetime.utcnow() - timedelta(days=1)
                guardian_articles = guardian_fetcher.fetch_articles(
                    from_date=from_date,
                    page_size=min(config.get_max_articles_per_fetch(), 50)
                )
                if guardian_articles:
                    articles.extend(guardian_articles)
                    brief.print_info(f"Retrieved {len(guardian_articles)} articles from The Guardian")

        # Fetch from RSS Feeds
        if source in ['rss', 'all']:
            rss_fetcher = RSSFetcher()
            feeds = rss_fetcher.get_major_news_feeds()

            # Get feeds for this country or international feeds
            country_feeds = feeds.get(country_code.lower(), [])
            international_feeds = feeds.get('international', []) if source == 'all' else []

            all_feeds = country_feeds + international_feeds

            if all_feeds:
                feed_urls = [feed['url'] for feed in all_feeds]
                rss_articles = rss_fetcher.fetch_from_feeds(
                    feed_urls,
                    country=country_code,
                    max_articles_per_feed=10
                )
                if rss_articles:
                    articles.extend(rss_articles)
                    brief.print_info(f"Retrieved {len(rss_articles)} articles from {len(all_feeds)} RSS feeds")
            else:
                brief.print_info(f"No RSS feeds configured for {country_code.upper()}")

        # Fetch from NewsData.io
        if source in ['newsdata', 'all']:
            if city or state:
                brief.print_warning("NewsData.io doesn't support city/state filtering. Use GDELT for regional filtering.")
            elif not config.newsdata_key:
                brief.print_warning("NewsData.io key not configured. Skipping NewsData.io. Set NEWSDATA_API_KEY in .env file")
            else:
                newsdata_fetcher = NewsDataFetcher(config.newsdata_key)
                newsdata_articles = newsdata_fetcher.fetch_by_country(
                    country_code,
                    category=category.lower() if category else None,
                    max_articles=10,  # Free tier limit: 10 per request
                    full_content=True
                )
                if newsdata_articles:
                    articles.extend(newsdata_articles)
                    brief.print_info(f"Retrieved {len(newsdata_articles)} articles from NewsData.io")

        if not articles:
            brief.print_warning(f"No articles found for {fetch_desc}")
            continue

        brief.print_info(f"Total retrieved: {len(articles)} articles")

        # Process and store
        new_count, dup_count = processor.process_articles(articles)
        total_new += new_count
        total_duplicates += dup_count

        brief.print_success(f"Stored {new_count} new articles ({dup_count} duplicates skipped)")

        # Detect language, translate and summarize new articles (in parallel)
        if new_count > 0:
            # Get the newly added articles
            recent_articles = processor.get_recent_articles(hours=1, country=country_code)
            articles_to_process = recent_articles[:new_count]

            # First pass: Detect language for all articles (fast, can be sequential)
            if lang_service:
                for article in articles_to_process:
                    if not article.detected_language:
                        article.detected_language = lang_service.detect_language(article.title or '')
                session.commit()

            # Define processing function for parallel execution
            def process_article(article):
                """Process a single article (translate and/or summarize)."""
                results = {'article_id': article.id, 'translation': None, 'summary': None}

                # Translate
                if translate and lang_service and article.detected_language != target_language:
                    translations = lang_service.translate_article(
                        {
                            'title': article.title,
                            'description': article.description,
                            'content': article.content
                        },
                        target_language
                    )
                    results['translation'] = translations

                # Summarize
                if summarize and summarizer:
                    article_dict = {
                        'content': article.content,
                        'description': article.description
                    }

                    # Check if translation exists
                    if article.translations:
                        for trans in article.translations:
                            if trans.target_language == target_language:
                                article_dict['content_translated'] = trans.content_translated
                                article_dict['description_translated'] = trans.description_translated
                                break

                    summary_text = summarizer.summarize_article(
                        article_dict,
                        use_translated=(translate and article.detected_language != target_language),
                        max_sentences=config.get_summary_sentences()
                    )
                    results['summary'] = summary_text

                return results

            # Process articles in parallel (10 concurrent workers)
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_article = {
                    executor.submit(process_article, article): article
                    for article in articles_to_process
                }

                # Collect results and save to database
                for future in as_completed(future_to_article):
                    try:
                        result = future.result()

                        # Save translation if generated
                        if result['translation']:
                            processor.add_translation(
                                result['article_id'],
                                target_language,
                                result['translation']
                            )

                        # Save summary if generated
                        if result['summary']:
                            processor.add_summary(
                                result['article_id'],
                                result['summary'],
                                target_language,
                                method='extractive'
                            )
                    except Exception as e:
                        # Log error but continue processing other articles
                        import logging
                        logging.error(f"Error processing article: {e}")
                        continue

    brief.print_success(f"\nFetch complete: {total_new} new articles, {total_duplicates} duplicates")
    session.close()


@cli.command()
@click.option('--country', '-c', help='Filter by country')
@click.option('--state', '-s', help='Filter by state/region')
@click.option('--city', help='Filter by city')
@click.option('--topic', '-t', help='Filter by topic (e.g., security, politics, energy)')
@click.option('--hours', '-h', default=None, type=int, help='Hours to look back (default: from preferences)')
@click.option('--limit', '-n', default=None, type=int, help='Number of articles to show (default: from preferences)')
@click.option('--highlights/--no-highlights', default=True, help='Show highlights section (default: on)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def brief(country, state, city, topic, hours, limit, highlights, db_path):
    """Generate and display your personalized daily brief."""
    brief_gen = BriefGenerator()

    # Initialize
    db = DatabaseManager(db_path)
    session = db.get_session()
    config = Config(session)
    processor = ArticleProcessor(session)

    # Get user preferences
    target_language = config.get_preferred_language()
    topics = config.get_topics()
    excluded_topics = config.get_excluded_topics()

    # Use preferences if flags not specified
    if limit is None:
        limit = config.get_brief_size()

    if hours is None:
        hours = config.get_default_hours()

    # Fetch articles
    articles = processor.get_recent_articles(
        hours=hours,
        country=country,
        state=state,
        city=city,
        limit=limit * 3
    )

    if not articles:
        filter_desc = f"in the last {hours} hours"
        if city:
            filter_desc += f" in {city}"
        if state:
            filter_desc += f" in {state}"
        if country:
            filter_desc += f" ({country.upper()})"
        brief_gen.print_warning(f"No articles found {filter_desc}")
        session.close()
        return

    # Filter out excluded topics
    if excluded_topics:
        before_count = len(articles)
        articles = processor.filter_excluded_topics(articles, excluded_topics)
        excluded_count = before_count - len(articles)
        if excluded_count > 0:
            brief_gen.print_info(f"Filtered out {excluded_count} articles with excluded topics")

    # Filter by topic if specified
    if topic:
        articles = processor.filter_by_topic(articles, topic)
        if not articles:
            brief_gen.print_warning(f"No articles found for topic '{topic}' in the last {hours} hours")
            session.close()
            return

    # Rank by relevance
    ranked_articles = processor.rank_by_relevance(articles, topics)[:limit]

    # Generate brief
    title = f"TerraIntel Brief - Last {hours} Hours"
    if topic:
        title += f" - {topic.title()}"
    if city:
        title += f" - {city}"
    if state:
        title += f" - {state}"
    if country:
        title += f" - {country.upper()}"

    brief_gen.generate_brief(
        ranked_articles,
        title=title,
        show_summaries=True,
        show_highlights=highlights,
        language=target_language,
        excluded_topics=excluded_topics
    )

    session.close()


@cli.command()
@click.argument('key', required=False)
@click.argument('value', required=False)
@click.option('--db-path', default='terraintel.db', help='Database file path')
def config(key, value, db_path):
    """View or update configuration settings. Call without arguments to list all available fields."""
    brief = BriefGenerator()

    db = DatabaseManager(db_path)
    session = db.get_session()
    cfg = Config(session)

    # If no key provided, show all available fields
    if not key:
        fields = cfg.get_configurable_fields()

        brief.console.print("\n[bold cyan]Available Configuration Fields:[/bold cyan]\n")

        for field_name, metadata in sorted(fields.items()):
            # Get current value
            current_value = cfg.get_preference(field_name, metadata['default'])

            brief.console.print(f"[bold green]{field_name}[/bold green]")
            brief.console.print(f"  Description: {metadata['description']}")
            brief.console.print(f"  Type: {metadata['type']}")
            brief.console.print(f"  Default: {metadata['default']}")
            brief.console.print(f"  Current: [yellow]{current_value}[/yellow]")
            brief.console.print(f"  Example: [dim]{metadata['example']}[/dim]\n")

        session.close()
        return

    if value:
        # Set preference
        cfg.set_preference(key, value)
        brief.print_success(f"Set {key} = {value}")
    else:
        # Get preference
        val = cfg.get_preference(key)
        if val:
            brief.print_info(f"{key} = {val}")
        else:
            brief.print_warning(f"Setting '{key}' not found")

    session.close()


@cli.command()
@click.option('--db-path', default='terraintel.db', help='Database file path')
def preferences(db_path):
    """Show all user preferences."""
    brief = BriefGenerator()

    db = DatabaseManager(db_path)
    session = db.get_session()
    cfg = Config(session)

    prefs = cfg.get_all_preferences()

    # Add some computed preferences
    excluded = cfg.get_excluded_topics()
    display_prefs = {
        'Preferred Language': cfg.get_preferred_language(),
        'Topics of Interest': ', '.join(cfg.get_topics()),
        'Excluded Topics': ', '.join(excluded) if excluded else 'None',
        'Countries': ', '.join(cfg.get_countries()),
        'Brief Size': str(cfg.get_brief_size()),
        'Default Hours': str(cfg.get_default_hours()),
        'Summary Sentences': str(cfg.get_summary_sentences()),
        'Max Articles/Fetch': str(cfg.get_max_articles_per_fetch()),
    }

    brief.print_preferences(display_prefs)

    # API key status
    api_keys = cfg.validate_api_keys()
    brief.print_info("\nAPI Keys Status:")
    for api, configured in api_keys.items():
        status = "[green]✓ Configured[/green]" if configured else "[red]✗ Not configured[/red]"
        brief.console.print(f"  {api.upper()}: {status}")

    session.close()


@cli.command()
@click.argument('topic')
@click.option('--remove', is_flag=True, help='Remove topic instead of adding')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def topic(topic, remove, db_path):
    """Add or remove a topic of interest."""
    brief = BriefGenerator()

    db = DatabaseManager(db_path)
    session = db.get_session()
    cfg = Config(session)

    if remove:
        cfg.remove_topic(topic)
        brief.print_success(f"Removed topic: {topic}")
    else:
        cfg.add_topic(topic)
        brief.print_success(f"Added topic: {topic}")

    brief.print_info(f"Current topics: {', '.join(cfg.get_topics())}")
    session.close()


@cli.command()
@click.argument('country')
@click.option('--remove', is_flag=True, help='Remove country instead of adding')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def country(country, remove, db_path):
    """Add or remove a country of interest."""
    brief = BriefGenerator()

    db = DatabaseManager(db_path)
    session = db.get_session()
    cfg = Config(session)

    if remove:
        cfg.remove_country(country.lower())
        brief.print_success(f"Removed country: {country.upper()}")
    else:
        cfg.add_country(country.lower())
        brief.print_success(f"Added country: {country.upper()}")

    brief.print_info(f"Current countries: {', '.join([c.upper() for c in cfg.get_countries()])}")
    session.close()


@cli.command()
def countries():
    """List all supported countries."""
    brief = BriefGenerator()
    fetcher = ArticleFetcher('')

    countries = fetcher.get_supported_countries()

    brief.console.print("\n[bold cyan]Supported Countries:[/bold cyan]\n")
    for code, name in sorted(countries.items()):
        brief.console.print(f"  [green]{code.upper()}[/green] - {name}")


@cli.command()
def languages():
    """List all supported languages."""
    brief = BriefGenerator()
    lang_service = LanguageService()

    languages = lang_service.get_supported_languages()

    brief.console.print("\n[bold cyan]Supported Languages:[/bold cyan]\n")
    for code, name in sorted(languages.items()):
        brief.console.print(f"  [green]{code}[/green] - {name}")


@cli.command()
@click.option('--country', '-c', help='Filter by country')
@click.option('--available', '-a', is_flag=True, help='Show available countries/cities for fetching')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def locations(country, available, db_path):
    """List locations in the database or show available countries/cities for fetching."""
    brief = BriefGenerator()

    # Show available countries and cities for fetching
    if available:
        from .location_extractor import LocationExtractor
        extractor = LocationExtractor()

        if country:
            # Show cities for a specific country
            cities = extractor.CITY_PATTERNS.get(country.lower(), [])
            if cities:
                brief.console.print(f"\n[bold cyan]Available Cities in {country.upper()}:[/bold cyan]\n")
                brief.console.print(f"[dim]Use these with --city when fetching articles[/dim]\n")
                for city in sorted(cities):
                    brief.console.print(f"  [green]{city}[/green]")
            else:
                brief.print_warning(f"No cities configured for country: {country}")
        else:
            # Show all available countries
            countries = sorted(extractor.CITY_PATTERNS.keys())
            brief.console.print("\n[bold cyan]Available Countries for Fetching:[/bold cyan]\n")
            brief.console.print("[dim]Use these with --country when fetching articles[/dim]\n")

            country_names = {
                'us': 'United States',
                'gb': 'United Kingdom',
                'de': 'Germany',
                'fr': 'France',
                'jp': 'Japan',
                'cn': 'China',
                'ca': 'Canada',
                'au': 'Australia',
                'in': 'India',
                'br': 'Brazil'
            }

            for code in countries:
                name = country_names.get(code, code.upper())
                city_count = len(extractor.CITY_PATTERNS.get(code, []))
                brief.console.print(f"  [green]{code.upper()}[/green] - {name} ({city_count} cities)")

            brief.console.print(f"\n[dim]Use 'terraintel locations --available --country <code>' to see cities[/dim]")

        return

    # Show locations currently in database
    db = DatabaseManager(db_path)
    session = db.get_session()

    from .database import Article
    from sqlalchemy import func

    # Get unique countries
    countries_in_db = session.query(
        Article.country,
        func.count(Article.id).label('count')
    ).filter(Article.country.isnot(None)).group_by(Article.country).order_by(func.count(Article.id).desc()).all()

    # Get unique states
    query = session.query(
        Article.state,
        func.count(Article.id).label('count')
    ).filter(Article.state.isnot(None))

    if country:
        query = query.filter(Article.country == country.lower())

    states = query.group_by(Article.state).order_by(func.count(Article.id).desc()).all()

    # Get unique cities
    query = session.query(
        Article.city,
        Article.state,
        func.count(Article.id).label('count')
    ).filter(Article.city.isnot(None))

    if country:
        query = query.filter(Article.country == country.lower())

    cities = query.group_by(Article.city, Article.state).order_by(func.count(Article.id).desc()).all()

    # Display results
    if country:
        brief.console.print(f"\n[bold cyan]Locations in {country.upper()}:[/bold cyan]\n")
    else:
        brief.console.print("\n[bold cyan]Locations in Database:[/bold cyan]\n")

    if countries_in_db and not country:
        brief.console.print("[bold yellow]Countries:[/bold yellow]")
        for country_code, count in countries_in_db:
            brief.console.print(f"  [green]{country_code.upper()}[/green] - {count} articles")
        brief.console.print()

    if states:
        brief.console.print("[bold yellow]States/Regions:[/bold yellow]")
        for state, count in states:
            brief.console.print(f"  [green]{state}[/green] - {count} articles")
        brief.console.print()

    if cities:
        brief.console.print("[bold yellow]Cities:[/bold yellow]")
        for city, state, count in cities[:50]:  # Limit to top 50
            location_str = city
            if state:
                location_str += f", {state}"
            brief.console.print(f"  [green]{location_str}[/green] - {count} articles")

    if not countries_in_db and not states and not cities:
        brief.print_warning("No location data found in database")
        brief.console.print("\n[dim]Try 'terraintel locations --available' to see available locations for fetching[/dim]")

    session.close()


@cli.command()
@click.option('--db-path', default='terraintel.db', help='Database file path')
def stats(db_path):
    """Show database statistics."""
    brief = BriefGenerator()

    db = DatabaseManager(db_path)
    session = db.get_session()

    from .database import Article, Translation, Summary

    # Gather stats
    stats_data = {
        'Total Articles': session.query(Article).count(),
        'Total Translations': session.query(Translation).count(),
        'Total Summaries': session.query(Summary).count(),
        'Articles (Last 24h)': session.query(Article).filter(
            Article.fetched_at >= datetime.utcnow() - timedelta(days=1)
        ).count(),
        'Unique Countries': session.query(Article.country).distinct().count(),
        'Unique Sources': session.query(Article.source_name).distinct().count(),
    }

    brief.print_stats(stats_data)
    session.close()


@cli.command()
@click.argument('article_ids', type=str)
@click.option('--translate', is_flag=True, help='Translate article to your preferred language')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def view(article_ids, translate, db_path):
    """Display detailed view of specific article(s). Accepts single ID or comma-separated IDs (e.g., '154,153,152')."""
    brief_gen = BriefGenerator()

    # Initialize
    db = DatabaseManager(db_path)
    session = db.get_session()
    config = Config(session)
    processor = ArticleProcessor(session)

    # Get user's preferred language
    target_language = config.get_preferred_language()

    # Parse article IDs (handle both single and comma-separated)
    try:
        id_list = [int(id.strip()) for id in article_ids.split(',')]
    except ValueError:
        brief_gen.print_error(f"Invalid article ID format: '{article_ids}'. Use a number or comma-separated numbers (e.g., '154,153,152')")
        session.close()
        return

    # Initialize translation service if needed
    lang_service = None
    if translate:
        from .translator import LanguageService
        lang_service = LanguageService()

    # Retrieve and display each article
    not_found = []
    for idx, article_id in enumerate(id_list):
        article = processor.get_article_by_id(article_id)

        if not article:
            not_found.append(article_id)
            continue

        # Translate if requested and article is in different language
        if translate and article.detected_language and article.detected_language != target_language:
            # Check if translation already exists
            has_translation = False
            if article.translations:
                for trans in article.translations:
                    if trans.target_language == target_language:
                        has_translation = True
                        break

            # Create translation if doesn't exist
            if not has_translation:
                brief_gen.print_info(f"Translating article #{article_id} from {article.detected_language.upper()} to {target_language.upper()}...")
                try:
                    translations = lang_service.translate_article({
                        'title': article.title,
                        'description': article.description,
                        'content': article.content
                    }, target_language)

                    if translations:
                        processor.add_translation(
                            article_id,
                            target_language,
                            translations
                        )
                        # Refresh article to get new translation
                        session.refresh(article)
                        brief_gen.print_success(f"Translation complete for article #{article_id}")
                except Exception as e:
                    brief_gen.print_error(f"Translation failed: {e}")

        # Add spacing between articles (except before first)
        if idx > 0:
            brief_gen.console.print("\n")

        # Display detailed view
        brief_gen.display_article_detail(article, language=target_language)

    # Report any not found articles
    if not_found:
        brief_gen.print_warning(f"Article(s) not found: {', '.join(map(str, not_found))}")

    session.close()


@cli.command()
@click.option('--db-path', default='terraintel.db', help='Database file path')
@click.option('--yes', '-y', is_flag=True, help='Skip confirmation prompt')
def clear(db_path, yes):
    """Clear all articles from database (keeps preferences)."""
    brief_gen = BriefGenerator()

    # Initialize
    db = DatabaseManager(db_path)
    session = db.get_session()

    # Count articles
    from .database import Article, Translation, Summary
    article_count = session.query(Article).count()
    translation_count = session.query(Translation).count()
    summary_count = session.query(Summary).count()

    if article_count == 0:
        brief_gen.print_warning("No articles to clear")
        session.close()
        return

    # Confirmation
    if not yes:
        brief_gen.console.print(f"\n[yellow]⚠ This will delete:[/yellow]")
        brief_gen.console.print(f"  • {article_count} articles")
        brief_gen.console.print(f"  • {translation_count} translations")
        brief_gen.console.print(f"  • {summary_count} summaries")
        brief_gen.console.print(f"\n[green]✓ This will keep:[/green]")
        brief_gen.console.print(f"  • User preferences")
        brief_gen.console.print(f"  • Configuration settings")

        confirm = click.confirm("\nAre you sure you want to continue?", default=False)
        if not confirm:
            brief_gen.print_info("Clear cancelled")
            session.close()
            return

    # Delete all articles (cascades to translations and summaries)
    try:
        session.query(Summary).delete()
        session.query(Translation).delete()
        session.query(Article).delete()
        session.commit()

        brief_gen.print_success(f"Cleared {article_count} articles, {translation_count} translations, and {summary_count} summaries")
        brief_gen.print_info("Preferences and configuration retained")
    except Exception as e:
        session.rollback()
        brief_gen.print_error(f"Error clearing database: {e}")
    finally:
        session.close()


@cli.command()
@click.argument('keyword')
@click.option('--sources', '-s', multiple=True, help='Specific sources to search (newsapi, mediastack, guardian, rss, newsdata)')
@click.option('--country', '-c', help='Filter by country')
@click.option('--language', '-l', default='en', help='Language code')
@click.option('--max-results', '-n', default=100, type=int, help='Maximum results to fetch')
@click.option('--days-back', '-d', default=7, type=int, help='Days to search back')
@click.option('--save/--no-save', default=True, help='Save articles to database')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def search(keyword, sources, country, language, max_results, days_back, save, db_path):
    """Search for articles by keyword across all sources."""
    brief = BriefGenerator()

    # Initialize
    db = DatabaseManager(db_path)
    session = db.get_session()
    config = Config(session)

    # Import keyword fetcher
    from .keyword_fetcher import KeywordFetcher

    fetcher = KeywordFetcher(config)

    # Convert sources tuple to list or None
    sources_list = list(sources) if sources else None

    # Perform search
    results = fetcher.fetch_by_keyword(
        keyword=keyword,
        sources=sources_list,
        country=country,
        language=language,
        max_results=max_results,
        days_back=days_back
    )

    if not results:
        brief.print_warning(f"No articles found for keyword '{keyword}'")
        session.close()
        return

    # Combine all articles
    all_articles = []
    for source, articles in results.items():
        all_articles.extend(articles)

    brief.print_success(f"Found {len(all_articles)} articles matching '{keyword}'")

    # Save to database if requested
    if save:
        processor = ArticleProcessor(session)
        new_count, dup_count = processor.process_articles(all_articles)
        brief.print_success(f"Saved {new_count} new articles ({dup_count} duplicates skipped)")

        # Show first few results
        if new_count > 0:
            recent = processor.get_recent_articles(hours=1, limit=min(5, new_count))
            brief.console.print("\n[bold cyan]Sample Results:[/bold cyan]\n")
            for article in recent:
                brief.console.print(f"  [{article.id}] {article.title}")
                brief.console.print(f"      {article.source_name} | {article.published_at.strftime('%Y-%m-%d %H:%M')}")
                brief.console.print()
    else:
        # Just display results without saving
        brief.console.print("\n[bold cyan]Search Results:[/bold cyan]\n")
        for idx, article in enumerate(all_articles[:10], 1):
            brief.console.print(f"{idx}. {article['title']}")
            brief.console.print(f"   {article['source_name']} | {article['published_at'].strftime('%Y-%m-%d %H:%M')}")
            brief.console.print()

    session.close()


@cli.command()
@click.option('--hours', '-h', default=24, type=int, help='Time window to analyze (hours)')
@click.option('--country', '-c', help='Filter by country')
@click.option('--top-n', '-n', default=10, type=int, help='Number of trending items to show')
@click.option('--keywords/--no-keywords', default=True, help='Show trending keywords')
@click.option('--entities/--no-entities', default=True, help='Show trending entities')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def trending(hours, country, top_n, keywords, entities, db_path):
    """Analyze trending topics, keywords, and entities."""
    brief = BriefGenerator()

    # Initialize trending analyzer
    from .trending_analyzer import TrendingAnalyzer
    analyzer = TrendingAnalyzer(db_path)

    brief.console.print(f"\n[bold cyan]Trending Analysis - Last {hours} Hours[/bold cyan]")
    if country:
        brief.console.print(f"[dim]Country: {country.upper()}[/dim]")
    brief.console.print()

    # Get trending topics
    trending_topics = analyzer.get_trending_topics(
        hours=hours,
        country=country,
        min_articles=3,
        top_n=top_n
    )

    if trending_topics:
        brief.console.print("[bold yellow]🔥 Trending Topics:[/bold yellow]\n")
        for topic_data in trending_topics:
            growth_indicator = "📈" if topic_data['growth_rate'] > 20 else "➡️" if topic_data['growth_rate'] > 0 else "📉"
            brief.console.print(f"  {growth_indicator} [bold green]{topic_data['topic'].upper()}[/bold green] - {topic_data['count']} articles")
            if topic_data['growth_rate'] != 0:
                brief.console.print(f"      Growth: {topic_data['growth_rate']:+.1f}%")

            # Show sample titles
            brief.console.print(f"      [dim]Sample: {topic_data['sample_titles'][0][:80]}...[/dim]")
            brief.console.print()
    else:
        brief.print_warning("No trending topics found")

    # Get trending keywords
    if keywords:
        trending_keywords = analyzer.get_trending_keywords(
            hours=hours,
            country=country,
            min_occurrences=5,
            top_n=top_n
        )

        if trending_keywords:
            brief.console.print("[bold yellow]🔍 Trending Keywords:[/bold yellow]\n")
            for kw_data in trending_keywords[:top_n]:
                keyword_type = "💬" if kw_data['type'] == 'phrase' else "•"
                brief.console.print(f"  {keyword_type} [green]{kw_data['keyword']}[/green] - {kw_data['count']} mentions in {kw_data['article_count']} articles")
            brief.console.print()

    # Get trending entities
    if entities:
        trending_entities = analyzer.get_trending_entities(
            hours=hours,
            country=country,
            top_n=10
        )

        if trending_entities['people']:
            brief.console.print("[bold yellow]👤 Trending People:[/bold yellow]\n")
            for entity in trending_entities['people'][:5]:
                brief.console.print(f"  • [green]{entity['entity'].title()}[/green] - {entity['mentions']} mentions")
            brief.console.print()

        if trending_entities['places']:
            brief.console.print("[bold yellow]📍 Trending Places:[/bold yellow]\n")
            for entity in trending_entities['places'][:5]:
                brief.console.print(f"  • [green]{entity['entity'].title()}[/green] - {entity['mentions']} mentions")
            brief.console.print()

        if trending_entities['organizations']:
            brief.console.print("[bold yellow]🏛️  Trending Organizations:[/bold yellow]\n")
            for entity in trending_entities['organizations'][:5]:
                brief.console.print(f"  • [green]{entity['entity'].upper()}[/green] - {entity['mentions']} mentions")
            brief.console.print()

    analyzer.close()


@cli.group()
def entity():
    """Entity tracking and analysis commands."""
    pass


@entity.command('track')
@click.argument('entity_name')
@click.option('--days', '-d', default=30, help='Days to look back (default: 30)')
@click.option('--limit', '-n', default=50, help='Maximum articles to show (default: 50)')
@click.option('--chart', is_flag=True, help='Show timeline chart (coming soon)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def entity_track(entity_name, days, limit, chart, db_path):
    """Track mentions of a specific entity over time."""
    from .entity_tracker import EntityTracker

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    tracker = EntityTracker(session)
    result = tracker.get_entity_timeline(entity_name, days=days, limit=limit)

    if 'error' in result:
        brief.print_error(result['error'])
        if result.get('suggestions'):
            brief.print_info(f"Did you mean: {', '.join(result['suggestions'])}")
        session.close()
        return

    entity = result['entity']
    timeline = result['timeline']
    velocity = result['velocity']

    # Print entity info
    brief.console.print(f"\n[bold cyan]📊 Entity Tracker: {entity['name']}[/bold cyan]")
    brief.console.print(f"[dim]Type: {entity['type']} | Total Articles: {entity['total_articles']} | Total Mentions: {entity['total_mentions']}[/dim]")
    brief.console.print(f"[dim]First Seen: {entity['first_seen'][:10]} | Last Seen: {entity['last_seen'][:10]}[/dim]\n")

    # Print velocity
    trend_emoji = "📈" if velocity['trend'] == 'up' else ("📉" if velocity['trend'] == 'down' else "➡️")
    trend_color = "green" if velocity['trend'] == 'up' else ("red" if velocity['trend'] == 'down' else "yellow")
    brief.console.print(f"{trend_emoji} [bold {trend_color}]Trend: {velocity['trend'].upper()}[/bold {trend_color}] ({velocity['change_percent']:+.1f}% over {days} days)")
    brief.console.print(f"[dim]Early period: {velocity['first_half_mentions']} mentions | Recent period: {velocity['second_half_mentions']} mentions[/dim]\n")

    # Print timeline
    if timeline:
        brief.console.print(f"[bold yellow]📅 Recent Mentions ({len(timeline)} articles):[/bold yellow]\n")

        for i, item in enumerate(timeline[:limit], 1):
            date_str = item['date'][:10] if item['date'] else 'Unknown'
            prominence_str = "★" * int(item['prominence'] * 3)  # 0-3 stars

            brief.console.print(f"[bold cyan]{i}. {item['title']}[/bold cyan]")
            brief.console.print(f"   [dim]{date_str} | {item['source']} | Mentions: {item['mentions']} {prominence_str}[/dim]")

            if item.get('context'):
                brief.console.print(f"   [italic]\"{item['context'][:150]}...\"[/italic]")

            if item.get('topics'):
                topics_str = ', '.join(item['topics'][:3])
                brief.console.print(f"   [dim]Topics: {topics_str}[/dim]")

            brief.console.print()
    else:
        brief.print_warning(f"No mentions found for {entity_name} in the last {days} days")

    session.close()


@entity.command('trending')
@click.option('--type', '-t', 'entity_type', help='Filter by entity type (PERSON, ORG, GPE, etc.)')
@click.option('--hours', '-h', default=24, help='Hours to analyze (default: 24)')
@click.option('--min-articles', default=3, help='Minimum articles to qualify (default: 3)')
@click.option('--limit', '-n', default=20, help='Number of results (default: 20)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def entity_trending(entity_type, hours, min_articles, limit, db_path):
    """Show trending entities (people, organizations, locations)."""
    from .entity_tracker import EntityTracker

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    tracker = EntityTracker(session)
    trending = tracker.get_trending_entities(
        entity_type=entity_type,
        hours=hours,
        min_articles=min_articles,
        limit=limit
    )

    if not trending:
        brief.print_warning(f"No trending entities found in the last {hours} hours")
        session.close()
        return

    type_filter = f" ({entity_type})" if entity_type else ""
    brief.console.print(f"\n[bold cyan]🔥 Trending Entities{type_filter}[/bold cyan]")
    brief.console.print(f"[dim]Last {hours} hours | Minimum {min_articles} articles[/dim]\n")

    for i, entity in enumerate(trending, 1):
        trend_emoji = "📈" if entity['velocity']['trend'] == 'up' else ("📉" if entity['velocity']['trend'] == 'down' else "➡️")
        type_emoji = {"PERSON": "👤", "ORG": "🏛️", "GPE": "📍", "PRODUCT": "📦", "EVENT": "📅"}.get(entity['type'], "•")

        brief.console.print(f"{i}. {type_emoji} [bold green]{entity['name']}[/bold green] [dim]({entity['type']})[/dim]")
        brief.console.print(f"   Articles: {entity['article_count']} | Mentions: {entity['mention_count']} | {trend_emoji} {entity['velocity']['change_percent']:+.0f}%")
        brief.console.print()

    session.close()


@entity.command('network')
@click.argument('entity_name')
@click.option('--depth', '-d', default=1, help='Network depth (default: 1)')
@click.option('--min-cooccurrence', default=2, help='Minimum co-occurrences (default: 2)')
@click.option('--limit', '-n', default=20, help='Maximum related entities (default: 20)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def entity_network(entity_name, depth, min_cooccurrence, limit, db_path):
    """Show entities that frequently appear with the given entity."""
    from .entity_tracker import EntityTracker

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    tracker = EntityTracker(session)
    result = tracker.get_entity_cooccurrence(
        entity_name,
        depth=depth,
        min_cooccurrence=min_cooccurrence,
        limit=limit
    )

    if 'error' in result:
        brief.print_error(result['error'])
        if result.get('suggestions'):
            brief.print_info(f"Did you mean: {', '.join(result['suggestions'])}")
        session.close()
        return

    entity = result['entity']
    related = result['related_entities']

    brief.console.print(f"\n[bold cyan]🕸️  Entity Network: {entity['name']}[/bold cyan]")
    brief.console.print(f"[dim]Type: {entity['type']} | Articles: {entity['article_count']}[/dim]\n")

    if related:
        brief.console.print(f"[bold yellow]Related Entities ({len(related)} found):[/bold yellow]\n")

        for i, rel in enumerate(related, 1):
            strength_bar = "█" * int(rel['strength'] * 10)  # Visual strength indicator
            type_emoji = {"PERSON": "👤", "ORG": "🏛️", "GPE": "📍", "PRODUCT": "📦", "EVENT": "📅"}.get(rel['type'], "•")

            brief.console.print(f"{i}. {type_emoji} [green]{rel['name']}[/green] [dim]({rel['type']})[/dim]")
            brief.console.print(f"   Co-occurs in {rel['cooccurrence_count']} articles | Strength: {strength_bar} {rel['strength']:.0%}")
            brief.console.print()
    else:
        brief.print_warning(f"No related entities found for {entity_name}")

    session.close()


@entity.command('search')
@click.argument('query')
@click.option('--type', '-t', 'entity_type', help='Filter by entity type (PERSON, ORG, GPE, etc.)')
@click.option('--limit', '-n', default=20, help='Maximum results (default: 20)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def entity_search(query, entity_type, limit, db_path):
    """Search for entities by name."""
    from .entity_tracker import EntityTracker

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    tracker = EntityTracker(session)
    results = tracker.search_entities(query, entity_type=entity_type, limit=limit)

    if not results:
        brief.print_warning(f"No entities found matching '{query}'")
        session.close()
        return

    type_filter = f" ({entity_type})" if entity_type else ""
    brief.console.print(f"\n[bold cyan]🔍 Search Results{type_filter}: '{query}'[/bold cyan]\n")

    for i, entity in enumerate(results, 1):
        type_emoji = {"PERSON": "👤", "ORG": "🏛️", "GPE": "📍", "PRODUCT": "📦", "EVENT": "📅"}.get(entity['type'], "•")

        brief.console.print(f"{i}. {type_emoji} [bold green]{entity['name']}[/bold green] [dim]({entity['type']})[/dim]")
        if entity['canonical_name'] != entity['name']:
            brief.console.print(f"   [dim]Also known as: {entity['canonical_name']}[/dim]")
        brief.console.print(f"   Articles: {entity['article_count']} | Mentions: {entity['total_mentions']}")
        brief.console.print(f"   [dim]First seen: {entity['first_seen'][:10]} | Last seen: {entity['last_seen'][:10]}[/dim]")
        brief.console.print()

    session.close()


@entity.command('stats')
@click.option('--type', '-t', 'entity_type', help='Filter by entity type (PERSON, ORG, GPE, etc.)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def entity_stats(entity_type, db_path):
    """Show statistics about tracked entities."""
    from .entity_tracker import EntityTracker

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    tracker = EntityTracker(session)
    stats = tracker.get_entity_stats(entity_type=entity_type)

    type_filter = f" ({entity_type})" if entity_type else ""
    brief.console.print(f"\n[bold cyan]📊 Entity Statistics{type_filter}[/bold cyan]\n")

    brief.console.print(f"[bold]Total Entities:[/bold] {stats['total_entities']}\n")

    brief.console.print("[bold yellow]Breakdown by Type:[/bold yellow]")
    for entity_type, count in stats['type_breakdown'].items():
        type_emoji = {"PERSON": "👤", "ORG": "🏛️", "GPE": "📍", "PRODUCT": "📦", "EVENT": "📅"}.get(entity_type, "•")
        brief.console.print(f"  {type_emoji} {entity_type}: {count}")

    brief.console.print(f"\n[bold yellow]Most Mentioned Entities:[/bold yellow]")
    for i, entity in enumerate(stats['top_entities'], 1):
        type_emoji = {"PERSON": "👤", "ORG": "🏛️", "GPE": "📍", "PRODUCT": "📦", "EVENT": "📅"}.get(entity['type'], "•")
        brief.console.print(f"{i}. {type_emoji} [green]{entity['name']}[/green] - {entity['mentions']} mentions in {entity['articles']} articles")

    brief.console.print()
    session.close()


@cli.group()
def sentiment():
    """Sentiment analysis commands."""
    pass


@sentiment.command('analyze')
@click.argument('topic')
@click.option('--days', '-d', default=7, help='Days to analyze (default: 7)')
@click.option('--by-source', is_flag=True, help='Compare sentiment across sources')
@click.option('--country', '-c', help='Filter by country')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def sentiment_analyze(topic, days, by_source, country, db_path):
    """Analyze sentiment for a topic or keyword.

    Searches article titles, descriptions, and content for the given topic.
    Examples: Trump, Ukraine, climate change, Gaza, etc.
    """
    from .sentiment_analyzer import SentimentAnalyzer

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    analyzer = SentimentAnalyzer(method='vader')

    if by_source:
        # Compare sentiment across sources
        results = analyzer.aggregate_sentiment_by_source(session, topic, days=days)

        if not results:
            brief.print_warning(f"No articles found for topic '{topic}' in the last {days} days")
            session.close()
            return

        brief.console.print(f"\n[bold cyan]📊 Sentiment Analysis by Source: '{topic}'[/bold cyan]")
        brief.console.print(f"[dim]Last {days} days{' | ' + country.upper() if country else ''}[/dim]\n")

        # Sort by average score
        sorted_sources = sorted(results.items(), key=lambda x: x[1]['avg_score'], reverse=True)

        for source, data in sorted_sources:
            sentiment_emoji = {"positive": "😊", "negative": "😠", "neutral": "😐"}.get(data['sentiment'], "•")
            sentiment_color = {"positive": "green", "negative": "red", "neutral": "yellow"}.get(data['sentiment'], "white")

            brief.console.print(f"{sentiment_emoji} [{sentiment_color}]{data['sentiment'].upper()}[/{sentiment_color}] - {source}")
            brief.console.print(f"   Score: {data['avg_score']:+.3f} | Articles: {data['article_count']}")
            brief.console.print()
    else:
        # Overall sentiment timeline
        timeline = analyzer.get_sentiment_timeline(
            session,
            topic=topic,
            country=country,
            days=days,
            limit=50
        )

        if not timeline:
            brief.print_warning(f"No articles found for topic '{topic}' in the last {days} days")
            session.close()
            return

        brief.console.print(f"\n[bold cyan]📊 Sentiment Timeline: '{topic}'[/bold cyan]")
        brief.console.print(f"[dim]Last {days} days | {len(timeline)} articles{' | ' + country.upper() if country else ''}[/dim]\n")

        # Calculate average sentiment
        avg_score = sum(item['score'] for item in timeline) / len(timeline)
        positive_count = sum(1 for item in timeline if item['sentiment'] == 'positive')
        negative_count = sum(1 for item in timeline if item['sentiment'] == 'negative')
        neutral_count = sum(1 for item in timeline if item['sentiment'] == 'neutral')

        # Overall summary
        if avg_score >= 0.05:
            overall = "POSITIVE"
            overall_color = "green"
        elif avg_score <= -0.05:
            overall = "NEGATIVE"
            overall_color = "red"
        else:
            overall = "NEUTRAL"
            overall_color = "yellow"

        brief.console.print(f"[bold {overall_color}]Overall: {overall} ({avg_score:+.3f})[/bold {overall_color}]")
        brief.console.print(f"😊 Positive: {positive_count} | 😐 Neutral: {neutral_count} | 😠 Negative: {negative_count}\n")

        # Show recent articles
        brief.console.print("[bold yellow]Recent Articles:[/bold yellow]\n")
        for i, item in enumerate(timeline[:10], 1):
            sentiment_emoji = {"positive": "😊", "negative": "😠", "neutral": "😐"}.get(item['sentiment'], "•")
            sentiment_color = {"positive": "green", "negative": "red", "neutral": "yellow"}.get(item['sentiment'], "white")

            date_str = item['date'][:10] if item['date'] else 'Unknown'
            brief.console.print(f"{i}. {sentiment_emoji} [{sentiment_color}]{item['sentiment'].upper()}[/{sentiment_color}] ({item['score']:+.2f}) - {date_str}")
            brief.console.print(f"   [dim]{item['title'][:80]}...[/dim]")
            brief.console.print(f"   [dim]{item['source']}[/dim]")
            brief.console.print()

    session.close()


@sentiment.command('timeline')
@click.argument('entity_or_topic')
@click.option('--days', '-d', default=30, help='Days to analyze (default: 30)')
@click.option('--entity', is_flag=True, help='Track entity (not topic)')
@click.option('--country', '-c', help='Filter by country')
@click.option('--chart', is_flag=True, help='Show ASCII chart (coming soon)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def sentiment_timeline(entity_or_topic, days, entity, country, chart, db_path):
    """Track sentiment shifts over time for a topic or entity."""
    from .sentiment_analyzer import SentimentAnalyzer

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    analyzer = SentimentAnalyzer(method='vader')

    # Get timeline
    if entity:
        timeline = analyzer.get_sentiment_timeline(
            session,
            entity=entity_or_topic,
            country=country,
            days=days,
            limit=100
        )
        title = f"Entity: {entity_or_topic}"
    else:
        timeline = analyzer.get_sentiment_timeline(
            session,
            topic=entity_or_topic,
            country=country,
            days=days,
            limit=100
        )
        title = f"Topic: {entity_or_topic}"

    if not timeline:
        brief.print_warning(f"No sentiment data found for '{entity_or_topic}' in the last {days} days")
        session.close()
        return

    brief.console.print(f"\n[bold cyan]📈 Sentiment Timeline: {title}[/bold cyan]")
    brief.console.print(f"[dim]{len(timeline)} articles over {days} days{' | ' + country.upper() if country else ''}[/dim]\n")

    # Calculate trend (first half vs second half)
    midpoint = len(timeline) // 2
    if midpoint > 0:
        early_avg = sum(item['score'] for item in timeline[midpoint:]) / len(timeline[midpoint:])
        recent_avg = sum(item['score'] for item in timeline[:midpoint]) / len(timeline[:midpoint])
        change = recent_avg - early_avg

        trend_emoji = "📈" if change > 0.05 else ("📉" if change < -0.05 else "➡️")
        trend_color = "green" if change > 0.05 else ("red" if change < -0.05 else "yellow")

        brief.console.print(f"{trend_emoji} [bold {trend_color}]Sentiment Trend: {change:+.3f}[/bold {trend_color}]")
        brief.console.print(f"[dim]Early period avg: {early_avg:+.3f} → Recent period avg: {recent_avg:+.3f}[/dim]\n")

    # Group by day and show progression
    from collections import defaultdict
    from datetime import datetime

    daily_sentiments = defaultdict(list)
    for item in timeline:
        if item['date']:
            date_str = item['date'][:10]
            daily_sentiments[date_str].append(item['score'])

    # Show last 14 days
    sorted_dates = sorted(daily_sentiments.keys(), reverse=True)[:14]
    sorted_dates.reverse()  # Oldest to newest

    if sorted_dates:
        brief.console.print("[bold yellow]Daily Sentiment Trend:[/bold yellow]\n")
        for date in sorted_dates:
            scores = daily_sentiments[date]
            avg_score = sum(scores) / len(scores)

            # Create simple bar chart
            bar_length = int(abs(avg_score) * 20)
            if avg_score >= 0:
                bar = "+" * bar_length
                bar_color = "green"
            else:
                bar = "-" * bar_length
                bar_color = "red"

            brief.console.print(f"{date}: [{bar_color}]{bar}[/{bar_color}] {avg_score:+.2f} ({len(scores)} articles)")

    session.close()


@sentiment.command('compare')
@click.argument('topic')
@click.option('--sources', help='Comma-separated list of sources to compare')
@click.option('--days', '-d', default=7, help='Days to analyze (default: 7)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def sentiment_compare(topic, sources, days, db_path):
    """Compare how different sources frame a topic (sentiment comparison)."""
    from .sentiment_analyzer import SentimentAnalyzer

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    analyzer = SentimentAnalyzer(method='vader')

    # Get aggregated sentiment by source
    results = analyzer.aggregate_sentiment_by_source(session, topic, days=days)

    if not results:
        brief.print_warning(f"No articles found for topic '{topic}' in the last {days} days")
        session.close()
        return

    # Filter by requested sources if specified
    if sources:
        source_list = [s.strip().lower() for s in sources.split(',')]
        results = {k: v for k, v in results.items() if k.lower() in source_list}

        if not results:
            brief.print_warning(f"No matching sources found. Available sources: {', '.join(list(results.keys())[:5])}")
            session.close()
            return

    brief.console.print(f"\n[bold cyan]🔍 Source Sentiment Comparison: '{topic}'[/bold cyan]")
    brief.console.print(f"[dim]Last {days} days | {len(results)} sources[/dim]\n")

    # Sort by sentiment score
    sorted_sources = sorted(results.items(), key=lambda x: x[1]['avg_score'], reverse=True)

    # Show most positive and most negative
    if len(sorted_sources) >= 2:
        most_positive = sorted_sources[0]
        most_negative = sorted_sources[-1]

        diff = most_positive[1]['avg_score'] - most_negative[1]['avg_score']

        brief.console.print(f"[bold green]Most Positive:[/bold green] {most_positive[0]} ({most_positive[1]['avg_score']:+.3f})")
        brief.console.print(f"[bold red]Most Negative:[/bold red] {most_negative[0]} ({most_negative[1]['avg_score']:+.3f})")
        brief.console.print(f"[bold]Spread:[/bold] {diff:.3f}\n")

    # Show all sources
    brief.console.print("[bold yellow]All Sources:[/bold yellow]\n")
    for source, data in sorted_sources:
        sentiment_emoji = {"positive": "😊", "negative": "😠", "neutral": "😐"}.get(data['sentiment'], "•")
        sentiment_color = {"positive": "green", "negative": "red", "neutral": "yellow"}.get(data['sentiment'], "white")

        # Visual bar
        bar_length = int(abs(data['avg_score']) * 20)
        if data['avg_score'] >= 0:
            bar = "█" * bar_length
            bar_color = "green"
        else:
            bar = "█" * bar_length
            bar_color = "red"

        brief.console.print(f"{sentiment_emoji} {source}")
        brief.console.print(f"   [{bar_color}]{bar}[/{bar_color}] {data['avg_score']:+.3f} [{sentiment_color}]{data['sentiment'].upper()}[/{sentiment_color}]")
        brief.console.print(f"   [dim]{data['article_count']} articles[/dim]")
        brief.console.print()

    session.close()



@cli.command('auto-fetch')
@click.option('--max-per-source', '-m', type=int, help='Maximum articles per source (uses config if not specified)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def auto_fetch(max_per_source, db_path):
    """Automatically fetch maximum articles from all configured sources.

    Fetches articles for all configured topics and countries from:
    - GDELT (1000 per topic/country)
    - NewsAPI (100 per topic)
    - Mediastack (100 per topic)
    - Guardian (500 per topic)

    Automatically extracts entities and analyzes sentiment for all new articles.
    """
    from .auto_manager import AutoManager

    brief = BriefGenerator()
    manager = AutoManager(db_path)

    initial_size = manager.get_database_size_mb()
    brief.console.print(f"\n[bold cyan]🤖 Auto-Fetch Starting[/bold cyan]")
    brief.console.print(f"[dim]Database size: {initial_size:.1f} MB[/dim]\n")

    # Show configuration
    config = manager.config
    brief.console.print(f"[yellow]Topics:[/yellow] {', '.join(config.get_topics())}")
    brief.console.print(f"[yellow]Countries:[/yellow] {', '.join(config.get_countries())}")
    brief.console.print(f"[yellow]Max per source:[/yellow] {max_per_source or config.get_max_articles_per_fetch()}\n")

    try:
        stats = manager.auto_fetch_all_sources(max_per_source=max_per_source)

        final_size = manager.get_database_size_mb()

        brief.console.print(f"\n[bold green]✅ Auto-Fetch Complete[/bold green]\n")
        brief.console.print(f"[cyan]Sources used:[/cyan] {', '.join(stats['sources_used'])}")
        brief.console.print(f"[cyan]Total fetched:[/cyan] {stats['total_fetched']}")
        brief.console.print(f"[green]New articles:[/green] {stats['total_saved']}")
        brief.console.print(f"[yellow]Duplicates:[/yellow] {stats['total_duplicates']}")
        brief.console.print(f"[cyan]Database size:[/cyan] {initial_size:.1f} MB → {final_size:.1f} MB (+{final_size - initial_size:.1f} MB)")

        if stats['errors']:
            brief.console.print(f"\n[red]Errors ({len(stats['errors'])}):[/red]")
            for error in stats['errors'][:5]:
                brief.console.print(f"  • {error}")

    except Exception as e:
        brief.print_error(f"Auto-fetch failed: {e}")
    finally:
        manager.close()


@cli.command('cleanup')
@click.option('--dry-run', is_flag=True, help='Show what would be deleted without actually deleting')
@click.option('--force', is_flag=True, help='Skip confirmation prompt')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def cleanup(dry_run, force, db_path):
    """Clean up old articles to free disk space.

    Deletes articles older than the configured retention period (default: 90 days).
    Also removes associated sentiment analyses, entity mentions, translations, and summaries.
    Runs VACUUM to reclaim disk space.
    """
    from .auto_manager import AutoManager

    brief = BriefGenerator()
    manager = AutoManager(db_path)

    initial_size = manager.get_database_size_mb()
    keep_days = manager.get_cleanup_keep_days()

    brief.console.print(f"\n[bold cyan]🧹 Database Cleanup[/bold cyan]")
    brief.console.print(f"[dim]Database size: {initial_size:.1f} MB[/dim]")
    brief.console.print(f"[dim]Retention period: {keep_days} days[/dim]\n")

    # Show what would be deleted
    stats = manager.cleanup_old_articles(dry_run=True)

    if stats['articles'] == 0:
        brief.print_success("✨ No old articles to clean up!")
        manager.close()
        return

    brief.console.print(f"[yellow]Articles to delete:[/yellow] {stats['articles']}")
    brief.console.print(f"[yellow]Related records:[/yellow]")
    brief.console.print(f"  • Sentiment analyses: {stats['sentiments']}")
    brief.console.print(f"  • Entity mentions: {stats['entity_mentions']}")
    brief.console.print(f"  • Translations: {stats['translations']}")
    brief.console.print(f"  • Summaries: {stats['summaries']}")

    if dry_run:
        brief.console.print(f"\n[dim]This is a dry run. No data will be deleted.[/dim]")
        manager.close()
        return

    # Confirm deletion
    if not force:
        import click
        brief.console.print()
        if not click.confirm('Do you want to proceed with cleanup?'):
            brief.print_info("Cleanup cancelled")
            manager.close()
            return

    # Perform cleanup
    brief.console.print(f"\n[yellow]Cleaning up...[/yellow]")
    stats = manager.cleanup_old_articles(dry_run=False)

    final_size = manager.get_database_size_mb()
    freed = initial_size - final_size

    brief.console.print(f"\n[bold green]✅ Cleanup Complete[/bold green]\n")
    brief.console.print(f"[green]Deleted:[/green] {stats['articles']} articles")
    brief.console.print(f"[cyan]Database size:[/cyan] {initial_size:.1f} MB → {final_size:.1f} MB (-{freed:.1f} MB)")

    manager.close()


@cli.command('auto-manage')
@click.option('--fetch/--no-fetch', default=True, help='Fetch new articles')
@click.option('--cleanup/--no-cleanup', default=True, help='Cleanup if size threshold exceeded')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def auto_manage(fetch, cleanup, db_path):
    """Automatically fetch articles and cleanup database if needed.

    This command combines auto-fetch and cleanup:
    1. Fetches new articles from all sources
    2. Checks if database size exceeds threshold
    3. Cleans up old articles if threshold exceeded

    Perfect for running as a cron job or scheduled task.
    """
    from .auto_manager import AutoManager

    brief = BriefGenerator()
    manager = AutoManager(db_path)

    brief.console.print(f"\n[bold cyan]🤖 Auto-Management Starting[/bold cyan]\n")

    result = manager.auto_manage(fetch=fetch, cleanup_if_needed=cleanup)

    # Show fetch results
    if result['fetch_stats']:
        stats = result['fetch_stats']
        brief.console.print(f"[bold green]✅ Fetch Complete[/bold green]")
        brief.console.print(f"  New articles: {stats['total_saved']}")
        brief.console.print(f"  Duplicates: {stats['total_duplicates']}")
        brief.console.print(f"  Size: {result['initial_size_mb']:.1f} MB → {result['size_after_fetch_mb']:.1f} MB\n")

    # Show cleanup results
    if result['cleanup_stats']:
        stats = result['cleanup_stats']
        freed = result['size_after_fetch_mb'] - result['final_size_mb']
        brief.console.print(f"[bold green]✅ Cleanup Complete[/bold green]")
        brief.console.print(f"  Deleted: {stats['articles']} articles")
        brief.console.print(f"  Freed: {freed:.1f} MB\n")
    elif cleanup:
        max_size = manager.get_max_db_size_mb()
        brief.console.print(f"[dim]No cleanup needed (size: {result['final_size_mb']:.1f} MB / {max_size} MB)[/dim]\n")

    brief.console.print(f"[bold cyan]Final database size:[/bold cyan] {result['final_size_mb']:.1f} MB")

    manager.close()


@cli.command('db-status')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def db_status(db_path):
    """Show database size and auto-management configuration."""
    from .auto_manager import AutoManager

    brief = BriefGenerator()
    manager = AutoManager(db_path)

    current_size = manager.get_database_size_mb()
    max_size = manager.get_max_db_size_mb()
    keep_days = manager.get_cleanup_keep_days()

    # Get article counts
    from datetime import datetime, timedelta
    from .database import Article

    session = manager.session
    total_articles = session.query(Article).count()

    cutoff = datetime.utcnow() - timedelta(days=keep_days)
    old_articles = session.query(Article).filter(Article.published_at < cutoff).count()

    brief.console.print(f"\n[bold cyan]📊 Database Status[/bold cyan]\n")

    # Size info
    size_percent = (current_size / max_size) * 100
    size_color = "green" if size_percent < 75 else "yellow" if size_percent < 90 else "red"
    brief.console.print(f"[{size_color}]Database Size:[/{size_color}] {current_size:.1f} MB / {max_size} MB ({size_percent:.1f}%)")

    # Article info
    brief.console.print(f"[cyan]Total Articles:[/cyan] {total_articles:,}")
    brief.console.print(f"[yellow]Old Articles:[/yellow] {old_articles:,} (older than {keep_days} days)")

    # Configuration
    config = manager.config
    brief.console.print(f"\n[bold cyan]Configuration:[/bold cyan]")
    brief.console.print(f"  Topics: {', '.join(config.get_topics())}")
    brief.console.print(f"  Countries: {', '.join(config.get_countries())}")
    brief.console.print(f"  Max fetch per source: {config.get_max_articles_per_fetch()}")
    brief.console.print(f"  Cleanup retention: {keep_days} days")
    brief.console.print(f"  Max DB size: {max_size} MB")

    manager.close()


@cli.group()
def alert():
    """Alert management commands."""
    pass


@alert.command('create')
@click.argument('alert_type', type=click.Choice(['keyword', 'entity', 'topic', 'volume', 'sentiment']))
@click.argument('name')
@click.option('--keywords', '-k', multiple=True, help='Keywords to monitor (for keyword alerts)')
@click.option('--entity', '-e', help='Entity name to monitor (for entity alerts)')
@click.option('--topic', '-t', help='Topic to monitor')
@click.option('--threshold', type=int, help='Volume threshold (for volume alerts)')
@click.option('--sentiment', type=click.Choice(['positive', 'negative', 'neutral']), help='Sentiment type (for sentiment alerts)')
@click.option('--min-articles', type=int, default=1, help='Minimum articles to trigger')
@click.option('--time-window', type=int, default=24, help='Time window in hours')
@click.option('--country', '-c', help='Filter by country')
@click.option('--delivery', '-d', type=click.Choice(['cli', 'email', 'webhook', 'slack', 'discord']), default='cli', help='Delivery method')
@click.option('--config', help='Delivery configuration (JSON)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_create(alert_type, name, keywords, entity, topic, threshold, sentiment, min_articles,
                 time_window, country, delivery, config, db_path):
    """Create a new alert."""
    from .database import DatabaseManager, Alert
    import json

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    # Build conditions based on alert type
    conditions = {}

    if alert_type == 'keyword':
        if not keywords:
            brief.print_error("Keyword alerts require at least one --keywords")
            session.close()
            return
        conditions = {
            'keywords': list(keywords),
            'min_articles': min_articles,
            'time_window_hours': time_window
        }
    elif alert_type == 'entity':
        if not entity:
            brief.print_error("Entity alerts require --entity")
            session.close()
            return
        conditions = {
            'entity_name': entity,
            'min_mentions': min_articles,
            'time_window_hours': time_window
        }
    elif alert_type == 'topic':
        if not topic:
            brief.print_error("Topic alerts require --topic")
            session.close()
            return
        conditions = {
            'topic': topic,
            'min_articles': min_articles,
            'time_window_hours': time_window
        }
    elif alert_type == 'volume':
        conditions = {
            'threshold': threshold or 10,
            'time_window_hours': time_window,
            'topic': topic
        }
    elif alert_type == 'sentiment':
        if not (entity or topic):
            brief.print_error("Sentiment alerts require --entity or --topic")
            session.close()
            return
        if not sentiment:
            brief.print_error("Sentiment alerts require --sentiment")
            session.close()
            return
        conditions = {
            'entity_or_topic': entity or topic,
            'sentiment': sentiment,
            'min_articles': min_articles,
            'time_window_hours': time_window
        }

    # Create alert
    alert = Alert(
        name=name,
        alert_type=alert_type,
        conditions=json.dumps(conditions),
        country=country,
        delivery_method=delivery,
        delivery_config=config,
        enabled=True
    )

    session.add(alert)
    session.commit()

    brief.console.print(f"\n[green]✅ Alert created successfully![/green]")
    brief.console.print(f"  ID: {alert.id}")
    brief.console.print(f"  Name: {name}")
    brief.console.print(f"  Type: {alert_type}")
    brief.console.print(f"  Delivery: {delivery}")

    session.close()


@alert.command('list')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_list(db_path):
    """List all alerts."""
    from .database import DatabaseManager, Alert

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alerts = session.query(Alert).all()

    if not alerts:
        brief.print_info("No alerts configured")
        session.close()
        return

    brief.console.print(f"\n[bold cyan]Configured Alerts ({len(alerts)})[/bold cyan]\n")

    for alert in alerts:
        status_icon = "✅" if alert.enabled else "⏸️"
        status_color = "green" if alert.enabled else "yellow"

        brief.console.print(f"[{status_color}]{status_icon} Alert #{alert.id}: {alert.name}[/{status_color}]")
        brief.console.print(f"   Type: {alert.alert_type}")
        brief.console.print(f"   Delivery: {alert.delivery_method}")

        if alert.last_triggered:
            brief.console.print(f"   Last triggered: {alert.last_triggered.strftime('%Y-%m-%d %H:%M')}")
        brief.console.print(f"   Trigger count: {alert.trigger_count or 0}")
        brief.console.print()

    session.close()


@alert.command('enable')
@click.argument('alert_id', type=int)
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_enable(alert_id, db_path):
    """Enable an alert."""
    from .database import DatabaseManager, Alert

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alert = session.query(Alert).filter_by(id=alert_id).first()
    if not alert:
        brief.print_error(f"Alert #{alert_id} not found")
        session.close()
        return

    alert.enabled = True
    session.commit()

    brief.print_success(f"✅ Alert #{alert_id} '{alert.name}' enabled")
    session.close()


@alert.command('disable')
@click.argument('alert_id', type=int)
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_disable(alert_id, db_path):
    """Disable an alert."""
    from .database import DatabaseManager, Alert

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alert = session.query(Alert).filter_by(id=alert_id).first()
    if not alert:
        brief.print_error(f"Alert #{alert_id} not found")
        session.close()
        return

    alert.enabled = False
    session.commit()

    brief.print_info(f"⏸️  Alert #{alert_id} '{alert.name}' disabled")
    session.close()


@alert.command('delete')
@click.argument('alert_id', type=int)
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_delete(alert_id, db_path):
    """Delete an alert."""
    from .database import DatabaseManager, Alert

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alert = session.query(Alert).filter_by(id=alert_id).first()
    if not alert:
        brief.print_error(f"Alert #{alert_id} not found")
        session.close()
        return

    alert_name = alert.name
    session.delete(alert)
    session.commit()

    brief.print_success(f"🗑️  Alert #{alert_id} '{alert_name}' deleted")
    session.close()


@alert.command('test')
@click.argument('alert_id', type=int)
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_test(alert_id, db_path):
    """Test an alert by evaluating it now."""
    from .database import DatabaseManager, Alert, Article
    from .alert_engine import AlertEngine
    from .alert_delivery import AlertDelivery

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alert = session.query(Alert).filter_by(id=alert_id).first()
    if not alert:
        brief.print_error(f"Alert #{alert_id} not found")
        session.close()
        return

    brief.console.print(f"\n[cyan]🧪 Testing Alert #{alert_id}: {alert.name}[/cyan]\n")

    # Evaluate alert
    engine = AlertEngine(session)
    result = engine.evaluate_alert(alert)

    brief.console.print(f"Alert Type: {alert.alert_type}")
    brief.console.print(f"Triggered: {'✅ Yes' if result['triggered'] else '❌ No'}")

    if result['triggered']:
        brief.console.print(f"Reason: {result['trigger_reason']}")
        brief.console.print(f"Matching Articles: {len(result['matching_articles'])}\n")

        # Get articles
        articles = session.query(Article).filter(
            Article.id.in_(result['matching_articles'][:5])
        ).all()

        brief.console.print("[bold]Sample Articles:[/bold]")
        for article in articles:
            brief.console.print(f"  • {article.title}")
            brief.console.print(f"    {article.source_name} | {article.published_at.strftime('%Y-%m-%d %H:%M') if article.published_at else 'Unknown'}")
            brief.console.print()

        # Test delivery
        if click.confirm('\nDo you want to test delivery?'):
            delivery = AlertDelivery()
            all_articles = session.query(Article).filter(
                Article.id.in_(result['matching_articles'])
            ).all()

            success, error = delivery.deliver(
                alert.name,
                result['trigger_reason'],
                all_articles,
                alert.delivery_method,
                alert.delivery_config
            )

            if success:
                brief.print_success("✅ Delivery successful!")
            else:
                brief.print_error(f"❌ Delivery failed: {error}")
    else:
        brief.print_info("No matching articles found")

    session.close()


@alert.command('history')
@click.argument('alert_id', type=int)
@click.option('--limit', '-n', type=int, default=10, help='Number of triggers to show')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_history(alert_id, limit, db_path):
    """Show alert trigger history."""
    from .database import DatabaseManager, Alert, AlertTrigger

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    alert = session.query(Alert).filter_by(id=alert_id).first()
    if not alert:
        brief.print_error(f"Alert #{alert_id} not found")
        session.close()
        return

    triggers = session.query(AlertTrigger).filter_by(
        alert_id=alert_id
    ).order_by(AlertTrigger.triggered_at.desc()).limit(limit).all()

    brief.console.print(f"\n[cyan]📜 Trigger History: {alert.name}[/cyan]\n")

    if not triggers:
        brief.print_info("No triggers recorded")
        session.close()
        return

    for trigger in triggers:
        import json
        article_ids = json.loads(trigger.article_ids) if trigger.article_ids else []

        status_icon = "✅" if trigger.delivered else "❌"
        brief.console.print(f"{status_icon} {trigger.triggered_at.strftime('%Y-%m-%d %H:%M:%S')}")
        brief.console.print(f"   {trigger.trigger_reason}")
        brief.console.print(f"   Articles: {len(article_ids)}")

        if trigger.delivery_error:
            brief.console.print(f"   [red]Error: {trigger.delivery_error}[/red]")
        brief.console.print()

    session.close()


@alert.command('check')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def alert_check(db_path):
    """Check all enabled alerts and trigger notifications."""
    from .database import DatabaseManager, Article
    from .alert_engine import AlertEngine
    from .alert_delivery import AlertDelivery

    brief = BriefGenerator()
    db = DatabaseManager(db_path)
    session = db.get_session()

    brief.console.print(f"\n[cyan]🔔 Checking all enabled alerts...[/cyan]\n")

    engine = AlertEngine(session)
    delivery = AlertDelivery()

    triggered_alerts = engine.evaluate_all_alerts()

    if not triggered_alerts:
        brief.print_info("No alerts triggered")
        session.close()
        return

    brief.console.print(f"[green]Found {len(triggered_alerts)} triggered alerts[/green]\n")

    for result in triggered_alerts:
        brief.console.print(f"🚨 {result['alert_name']}")
        brief.console.print(f"   {result['trigger_reason']}\n")

        # Get alert and articles
        from .database import Alert
        alert = session.query(Alert).filter_by(id=result['alert_id']).first()
        articles = session.query(Article).filter(
            Article.id.in_(result['matching_articles'])
        ).all()

        # Record trigger
        trigger = engine.record_trigger(
            result['alert_id'],
            result['matching_articles'],
            result['trigger_reason']
        )

        # Deliver notification
        success, error = delivery.deliver(
            alert.name,
            result['trigger_reason'],
            articles,
            alert.delivery_method,
            alert.delivery_config
        )

        # Mark delivery status
        engine.mark_delivered(trigger.id, success, error)

        if success:
            brief.console.print(f"   ✅ Delivered via {alert.delivery_method}\n")
        else:
            brief.console.print(f"   ❌ Delivery failed: {error}\n")

    session.close()


@cli.group()
def daemon():
    """Daemon mode commands for background monitoring."""
    pass


@daemon.command('start')
@click.option('--foreground', '-f', is_flag=True, help='Run in foreground (don\'t daemonize)')
@click.option('--check-interval', '-c', type=int, default=300, help='Alert check interval in seconds (default: 300)')
@click.option('--fetch-interval', '-i', type=int, default=3600, help='Auto-fetch interval in seconds (default: 3600)')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def daemon_start(foreground, check_interval, fetch_interval, db_path):
    """Start the TerraIntel daemon for background monitoring."""
    from .daemon import TerraIntelDaemon

    brief = BriefGenerator()

    daemon = TerraIntelDaemon(db_path=db_path)
    daemon.set_config(check_interval=check_interval, fetch_interval=fetch_interval)

    # Check if already running
    status = daemon.status()
    if status['running']:
        brief.print_error(f"Daemon already running with PID {status['pid']}")
        return

    brief.console.print("[cyan]🚀 Starting TerraIntel daemon...[/cyan]")
    brief.console.print(f"   Check interval: {check_interval}s")
    brief.console.print(f"   Fetch interval: {fetch_interval}s")
    brief.console.print(f"   Log file: {daemon.logfile}")

    if foreground:
        brief.console.print("\n[yellow]Running in foreground mode (Ctrl+C to stop)[/yellow]\n")
        try:
            daemon.run()
        except KeyboardInterrupt:
            brief.console.print("\n[cyan]Daemon stopped[/cyan]")
    else:
        success = daemon.start()
        if success:
            time.sleep(1)  # Give daemon time to start
            status = daemon.status()
            if status['running']:
                brief.console.print(f"\n✅ Daemon started successfully (PID: {status['pid']})")
                brief.console.print(f"   Log file: {daemon.logfile}")
                brief.console.print(f"\n   Use 'terraintel daemon status' to check status")
                brief.console.print(f"   Use 'terraintel daemon logs' to view logs")
                brief.console.print(f"   Use 'terraintel daemon stop' to stop the daemon")
            else:
                brief.print_error("Daemon failed to start. Check logs for details.")
        else:
            brief.print_error("Failed to start daemon")


@daemon.command('stop')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def daemon_stop(db_path):
    """Stop the TerraIntel daemon."""
    from .daemon import TerraIntelDaemon

    brief = BriefGenerator()
    daemon = TerraIntelDaemon(db_path=db_path)

    status = daemon.status()
    if not status['running']:
        brief.print_error("Daemon is not running")
        return

    brief.console.print(f"[cyan]Stopping daemon (PID: {status['pid']})...[/cyan]")

    success = daemon.stop()
    if success:
        brief.console.print("✅ Daemon stopped successfully")
    else:
        brief.print_error("Failed to stop daemon")


@daemon.command('status')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def daemon_status(db_path):
    """Check daemon status."""
    from .daemon import TerraIntelDaemon

    brief = BriefGenerator()
    daemon = TerraIntelDaemon(db_path=db_path)

    status = daemon.status()

    brief.console.print("\n[cyan]📊 TerraIntel Daemon Status[/cyan]\n")

    if status['running']:
        brief.console.print(f"Status: [green]✅ Running[/green]")
        brief.console.print(f"PID: {status['pid']}")
        brief.console.print(f"Log file: {status['logfile']}")

        config = daemon.get_config()
        brief.console.print(f"\nConfiguration:")
        brief.console.print(f"  Check interval: {config['check_interval']}s")
        brief.console.print(f"  Fetch interval: {config['fetch_interval']}s")
        brief.console.print(f"  Database: {config['db_path']}")
    else:
        brief.console.print(f"Status: [red]❌ Not running[/red]")
        if 'error' in status:
            brief.console.print(f"Error: {status['error']}")


@daemon.command('logs')
@click.option('--lines', '-n', type=int, default=50, help='Number of lines to show')
@click.option('--follow', '-f', is_flag=True, help='Follow log output')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def daemon_logs(lines, follow, db_path):
    """View daemon logs."""
    from .daemon import TerraIntelDaemon
    import subprocess

    brief = BriefGenerator()
    daemon = TerraIntelDaemon(db_path=db_path)

    if not os.path.exists(daemon.logfile):
        brief.print_error(f"Log file not found: {daemon.logfile}")
        return

    try:
        if follow:
            # Use tail -f for live following
            subprocess.run(['tail', '-f', '-n', str(lines), daemon.logfile])
        else:
            # Just show last N lines
            subprocess.run(['tail', '-n', str(lines), daemon.logfile])
    except KeyboardInterrupt:
        pass


@daemon.command('restart')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def daemon_restart(db_path):
    """Restart the TerraIntel daemon."""
    from .daemon import TerraIntelDaemon

    brief = BriefGenerator()
    daemon = TerraIntelDaemon(db_path=db_path)

    # Stop if running
    status = daemon.status()
    if status['running']:
        brief.console.print(f"[cyan]Stopping daemon (PID: {status['pid']})...[/cyan]")
        daemon.stop()
        time.sleep(1)

    # Start
    brief.console.print("[cyan]Starting daemon...[/cyan]")
    success = daemon.start()

    if success:
        time.sleep(1)
        status = daemon.status()
        if status['running']:
            brief.console.print(f"✅ Daemon restarted successfully (PID: {status['pid']})")
        else:
            brief.print_error("Daemon failed to start. Check logs for details.")


@cli.command('cluster')
@click.option('--hours', type=int, default=24, help='Look back this many hours')
@click.option('--method', type=click.Choice(['tfidf', 'embeddings']), default='embeddings', help='Clustering method')
@click.option('--min-sources', type=int, default=2, help='Minimum different sources per cluster')
@click.option('--country', help='Filter by country code')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def cluster_articles(hours, method, min_sources, country, db_path):
    """Cluster recent articles to identify same stories from different sources."""
    from .clustering import ArticleClusterer

    brief = BriefGenerator()
    brief.console.print(f"\n[cyan]🔗 Clustering articles from last {hours} hours...[/cyan]\n")

    try:
        db = DatabaseManager(db_path)
        clusterer = ArticleClusterer(db)

        # Cluster articles
        clusters = clusterer.cluster_recent_articles(
            hours=hours,
            method=method,
            min_sources=min_sources,
            country=country
        )

        if not clusters:
            brief.print_info("No clusters found with the specified criteria")
            return

        brief.console.print(f"[green]✓[/green] Found {len(clusters)} story clusters\n")

        # Display clusters
        for cluster in clusters:
            articles = clusterer.get_cluster_articles(cluster.id)

            brief.console.print(f"[bold cyan]Cluster #{cluster.id}:[/bold cyan] {cluster.topic}")
            brief.console.print(f"  Articles: {cluster.article_count} from {len(set(a.source_name for a in articles))} sources")
            brief.console.print(f"  Time range: {cluster.earliest_article.strftime('%Y-%m-%d %H:%M')} - {cluster.latest_article.strftime('%H:%M')}")
            brief.console.print(f"  Source diversity: {cluster.source_diversity:.2%}\n")

            # Show sources
            sources = {}
            for article in articles:
                if article.source_name not in sources:
                    sources[article.source_name] = []
                sources[article.source_name].append(article.title[:80])

            for source, titles in sources.items():
                brief.console.print(f"    [yellow]{source}:[/yellow]")
                for title in titles:
                    brief.console.print(f"      • {title}...")
            brief.console.print()

    except Exception as e:
        brief.print_error(f"Clustering failed: {e}")
        import traceback
        traceback.print_exc()


@cli.command('framing')
@click.argument('cluster_id', type=int)
@click.option('--sources', help='Comma-separated list of sources to compare')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def analyze_framing(cluster_id, sources, db_path):
    """Analyze how different sources frame the same story."""
    from .framing_analyzer import FramingAnalyzer

    brief = BriefGenerator()
    brief.console.print(f"\n[cyan]🎭 Analyzing framing for cluster #{cluster_id}...[/cyan]\n")

    try:
        db = DatabaseManager(db_path)
        analyzer = FramingAnalyzer(db)

        # Parse sources if provided
        source_list = sources.split(',') if sources else None

        # Analyze framing
        framing_analyses = analyzer.analyze_cluster_framing(cluster_id)

        if not framing_analyses:
            brief.print_info("No framing analysis available. Analyzing now...")
            # The analysis is now saved, try again
            framing_analyses = analyzer.analyze_cluster_framing(cluster_id)

        # Get comparison
        comparison = analyzer.compare_source_framing(cluster_id, source_list)

        if not comparison or not comparison.get('sources'):
            brief.print_error("No framing data available for this cluster")
            return

        # Display framing analysis
        brief.console.print("[bold]Sentiment Comparison:[/bold]")
        for source, sentiment in comparison['sentiment_comparison'].items():
            sentiment_label = "positive" if sentiment > 0.2 else "negative" if sentiment < -0.2 else "neutral"
            color = "green" if sentiment > 0.2 else "red" if sentiment < -0.2 else "yellow"
            brief.console.print(f"  {source}: [{color}]{sentiment:.2f} ({sentiment_label})[/{color}]")

        brief.console.print("\n[bold]Framing Categories:[/bold]")
        for source, category in comparison['framing_categories'].items():
            brief.console.print(f"  {source}: [cyan]{category}[/cyan]")

        brief.console.print("\n[bold]Distinctive Language:[/bold]")
        for source, data in comparison['sources'].items():
            words = data.get('distinctive_words', {})
            if words:
                top_words = list(words.keys())[:5]
                brief.console.print(f"  {source}: [yellow]{', '.join(top_words)}[/yellow]")

        brief.console.print("\n[bold]Emphasized Entities:[/bold]")
        for source, data in comparison['sources'].items():
            entities = data.get('emphasized_entities', {})
            if entities:
                top_entities = list(entities.keys())[:3]
                brief.console.print(f"  {source}: [magenta]{', '.join(top_entities)}[/magenta]")

        brief.console.print()

    except Exception as e:
        brief.print_error(f"Framing analysis failed: {e}")
        import traceback
        traceback.print_exc()


@cli.command('sources')
@click.argument('source_name')
@click.option('--days', type=int, default=30, help='Analyze last N days')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def analyze_source(source_name, days, db_path):
    """Analyze long-term bias and framing patterns for a news source."""
    from .framing_analyzer import FramingAnalyzer

    brief = BriefGenerator()
    brief.console.print(f"\n[cyan]📊 Analyzing {source_name} over last {days} days...[/cyan]\n")

    try:
        db = DatabaseManager(db_path)
        analyzer = FramingAnalyzer(db)

        # Analyze source patterns
        patterns = analyzer.analyze_source_bias_patterns(source_name, days)

        if 'error' in patterns:
            brief.print_error(patterns['error'])
            return

        brief.console.print(f"[bold]{source_name} Analysis Report[/bold]")
        brief.console.print(f"Period: Last {patterns['days_analyzed']} days")
        brief.console.print(f"Stories analyzed: {patterns['analysis_count']}\n")

        # Sentiment analysis
        avg_sentiment = patterns['avg_sentiment']
        sentiment_label = "positive" if avg_sentiment > 0.2 else "negative" if avg_sentiment < -0.2 else "neutral"
        color = "green" if avg_sentiment > 0.2 else "red" if avg_sentiment < -0.2 else "yellow"

        brief.console.print("[bold]Sentiment Profile:[/bold]")
        brief.console.print(f"  Average: [{color}]{avg_sentiment:.2f} ({sentiment_label})[/{color}]")
        brief.console.print(f"  Range: {patterns['sentiment_range']['min']:.2f} to {patterns['sentiment_range']['max']:.2f}")

        # Framing analysis
        brief.console.print("\n[bold]Dominant Framing:[/bold]")
        brief.console.print(f"  Primary: [cyan]{patterns['dominant_framing']}[/cyan]")

        brief.console.print("\n[bold]Framing Distribution:[/bold]")
        for category, count in sorted(patterns['framing_distribution'].items(), key=lambda x: x[1], reverse=True):
            brief.console.print(f"  {category}: {count} stories")

        brief.console.print()

    except Exception as e:
        brief.print_error(f"Source analysis failed: {e}")
        import traceback
        traceback.print_exc()


@cli.command('export')
@click.option('--format', '-f', type=click.Choice(['markdown', 'json', 'csv', 'pdf', 'xlsx']), required=True, help='Export format')
@click.option('--output', '-o', required=True, help='Output file path')
@click.option('--hours', type=int, help='Export articles from last N hours')
@click.option('--days', type=int, help='Export articles from last N days')
@click.option('--country', '-c', multiple=True, help='Filter by country code(s)')
@click.option('--topic', multiple=True, help='Filter by topic(s)')
@click.option('--source', help='Filter by source name')
@click.option('--title', help='Report title')
@click.option('--description', help='Report description')
@click.option('--include-content', is_flag=True, help='Include full article content')
@click.option('--include-summary', is_flag=True, default=True, help='Include summaries (default: true)')
@click.option('--include-entities', is_flag=True, default=True, help='Include entity mentions (default: true)')
@click.option('--include-sentiment', is_flag=True, default=True, help='Include sentiment analysis (default: true)')
@click.option('--template', type=click.Choice(['default', 'executive', 'analyst']), default='default', help='PDF template style')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def export_articles(format, output, hours, days, country, topic, source, title, description,
                   include_content, include_summary, include_entities, include_sentiment,
                   template, db_path):
    """Export articles to various formats (Markdown, JSON, CSV, PDF, Excel)."""
    from .exporters import MarkdownExporter, JSONExporter, CSVExporter, PDF_AVAILABLE
    from .database import Article
    from datetime import timedelta
    from sqlalchemy import and_

    brief = BriefGenerator()

    # Check PDF availability
    if format == 'pdf' and not PDF_AVAILABLE:
        brief.print_error("PDF export is not available. Please install system libraries:")
        brief.console.print("\n  macOS: brew install pango")
        brief.console.print("  Ubuntu/Debian: apt-get install libpango-1.0-0")
        brief.console.print("  See: https://doc.courtbouillon.org/weasyprint/stable/first_steps.html\n")
        return

    # Initialize database
    db = DatabaseManager(db_path)
    session = db.get_session()

    try:
        # Build query
        query = session.query(Article)

        # Time filter
        if hours:
            cutoff = datetime.utcnow() - timedelta(hours=hours)
            query = query.filter(Article.published_at >= cutoff)
        elif days:
            cutoff = datetime.utcnow() - timedelta(days=days)
            query = query.filter(Article.published_at >= cutoff)

        # Country filter
        if country:
            query = query.filter(Article.country.in_(country))

        # Topic filter
        if topic:
            topic_conditions = []
            for t in topic:
                topic_conditions.append(Article.topics.like(f'%"{t}"%'))
            query = query.filter(and_(*topic_conditions))

        # Source filter
        if source:
            query = query.filter(Article.source_name.like(f'%{source}%'))

        # Order by published date
        query = query.order_by(Article.published_at.desc())

        # Execute query
        articles = query.all()

        if not articles:
            brief.print_warning("No articles found matching the specified criteria")
            session.close()
            return

        brief.console.print(f"\n[cyan]📤 Exporting {len(articles)} articles to {format.upper()}...[/cyan]\n")

        # Prepare metadata
        from .exporters.base_exporter import BaseExporter
        base_exporter = BaseExporter()
        metadata = base_exporter.prepare_metadata(
            articles,
            title=title or f'TerraIntel Report - {datetime.utcnow().strftime("%B %d, %Y")}',
            description=description
        )

        # Prepare data
        data = {
            'articles': articles,
            'metadata': metadata,
            'include_content': include_content,
            'include_summary': include_summary,
            'include_entities': include_entities,
            'include_sentiment': include_sentiment,
            'template': template,
        }

        # Export based on format
        success = False
        if format == 'markdown':
            exporter = MarkdownExporter()
            success = exporter.export(data, output)
        elif format == 'json':
            exporter = JSONExporter()
            success = exporter.export(data, output)
        elif format == 'csv':
            exporter = CSVExporter()
            success = exporter.export(data, output)
        elif format == 'xlsx':
            exporter = CSVExporter()
            success = exporter.export_multi_sheet(data, output)
        elif format == 'pdf':
            from .exporters import PDFExporter
            exporter = PDFExporter()
            success = exporter.export(data, output)

        if success:
            brief.print_success(f"Successfully exported to: {output}")
            brief.console.print(f"[dim]Format: {format.upper()} | Articles: {len(articles)}[/dim]")
        else:
            brief.print_error("Export failed. Check error messages above.")

    except Exception as e:
        brief.print_error(f"Export failed: {e}")
        import traceback
        traceback.print_exc()

    finally:
        session.close()


@cli.command('web')
@click.option('--host', '-h', default='0.0.0.0', help='Host to bind to')
@click.option('--port', '-p', type=int, default=5000, help='Port to bind to')
@click.option('--debug', '-d', is_flag=True, help='Enable debug mode')
@click.option('--db-path', default='terraintel.db', help='Database file path')
def web_server(host, port, debug, db_path):
    """Start the TerraIntel web dashboard."""
    from .webapp import run_server

    brief = BriefGenerator()

    brief.console.print("\n[cyan]🌐 Starting TerraIntel Web Dashboard...[/cyan]\n")
    brief.console.print(f"   Host: {host}")
    brief.console.print(f"   Port: {port}")
    brief.console.print(f"   Database: {db_path}")
    brief.console.print(f"\n   Dashboard URL: [link]http://{host if host != '0.0.0.0' else 'localhost'}:{port}[/link]\n")

    if debug:
        brief.console.print("[yellow]⚠️  Debug mode is enabled. Do not use in production![/yellow]\n")

    try:
        run_server(host=host, port=port, db_path=db_path, debug=debug)
    except KeyboardInterrupt:
        brief.console.print("\n[cyan]Web server stopped[/cyan]")
    except Exception as e:
        brief.print_error(f"Failed to start web server: {e}")


if __name__ == '__main__':
    cli()
