# TerraIntel

**TerraIntel** is a comprehensive global intelligence platform that transforms raw news data into actionable insights. Combining powerful terminal-based tools with a modern web dashboard, TerraIntel aggregates, analyzes, and monitors news from 60+ countries across multiple data sources, featuring advanced NLP, entity tracking, sentiment analysis, and real-time alerting.

## 🎯 Vision

TerraIntel aims to democratize global intelligence gathering by providing security analysts, researchers, journalists, and policy professionals with enterprise-grade news intelligence tools at an accessible price point. Our vision is to build an open-core SaaS platform that enables anyone to monitor geopolitical events, track entities of interest, detect emerging threats, and understand global sentiment—all through an intuitive interface backed by cutting-edge AI.

### Target Use Cases

- **Security & Threat Intelligence**: Monitor cyber threats, terrorism, geopolitical tensions, and emerging security risks across regions
- **Political Risk Analysis**: Track elections, policy changes, diplomatic developments, and government actions in real-time
- **Corporate Intelligence**: Monitor competitors, track industry trends, and identify market opportunities across global markets
- **Investigative Journalism**: Research stories, track entities, discover patterns, and uncover connections in global events
- **Academic Research**: Analyze media framing, sentiment trends, and topic evolution across countries and time periods

## ✨ Key Features

### Data Aggregation & Processing
- 🌍 **Global Coverage**: Fetch news from 60+ countries via 5 premium sources (RSS, NewsData.io, NewsAPI, Mediastack, Guardian)
- 📰 **Full Article Extraction**: 3-tier extraction system (Newspaper4k → Readability → BeautifulSoup) with 90%+ success rate
- 🔄 **Smart Deduplication**: Automatically detect and remove duplicate stories while identifying highly-covered news
- 💾 **Offline Access**: All content stored locally in SQLite database with full-text search

### Intelligence Analysis
- 🤖 **Entity Extraction & Tracking**: Automatic extraction of people, organizations, locations, and custom entities with mention tracking
- 📊 **Sentiment Analysis**: VADER + TextBlob sentiment scoring on articles with entity-specific sentiment tracking
- 🏷️ **Topic Detection**: Multi-phrase detection with 95%+ accuracy across 13 categories using 847 keywords
- 📈 **Trending Analysis**: Discover trending topics, keywords, and entities based on volume and velocity
- 📌 **Smart Highlights**: Auto-generated summaries of top events and topics from your article collection
- 🔍 **Content Clustering**: Group similar articles and analyze media framing differences across sources

### Monitoring & Alerts
- 🔔 **Custom Alerts**: Keyword-based, entity-based, volume-based, and sentiment-based alerting
- 👤 **Custom Entity Tracking**: Define and track custom entities (companies, products, individuals) with search phrases
- 🎯 **Alert Rules Engine**: Flexible conditions with AND/OR logic, sentiment thresholds, and source filtering
- 📧 **Multi-Channel Delivery**: Email, webhook, and dashboard notifications for triggered alerts

### Multilingual & Geolocation
- 🗣️ **Multilingual Support**: Automatic language detection and translation for 100+ languages
- 🌎 **Geo-Tagging**: Automatic country, state, and city extraction with flag emojis
- 📍 **Regional Drill-Down**: Filter news by city and state for precise local coverage across 200+ major cities

### AI-Powered Enhancements
- 📝 **AI Summarization**: OpenAI/Anthropic-powered article summarization with configurable length
- 🧠 **Semantic Search**: Vector embeddings for similarity search and content clustering
- 🔮 **Topic Evolution**: Track how topics change over time with trend analysis

### User Interface
- 🎨 **Beautiful Terminal UI**: Rich, formatted briefs with country flags, topic tags, and interactive commands
- 🌐 **Modern Web Dashboard**: Dark-themed responsive interface with real-time status indicators
- ⚙️ **Streamlined Settings**: Easy-to-access configuration for sources, topics, countries, and processing options
- 📊 **Interactive Charts**: Visualize sentiment trends, entity mentions, and topic distribution

### Automation & Management
- 🤖 **Background Daemon**: Automated fetching with configurable intervals
- 🔁 **Auto-Management**: Automatic database cleanup based on retention policies and size limits
- 📤 **Export Capabilities**: Export briefs and data to Markdown, JSON, CSV, PDF, and Excel formats
- 🔌 **API Access**: RESTful API for programmatic access to articles, entities, alerts, and statistics

## 🚀 Quick Start

### Installation

1. **Clone or navigate to the TerraIntel directory**:
   ```bash
   cd TerraIntel
   ```

2. **Install the package**:
   ```bash
   pip install -e .
   ```

3. **Configure your API keys** (optional, RSS is free and works out of the box):
   ```bash
   cp .env.example .env
   ```

   Edit `.env` and add your API keys:
   ```
   # Free tier API keys
   NEWSDATA_API_KEY=your_newsdata_key_here    # 200 requests/day free

   # Optional paid API keys
   NEWSAPI_KEY=your_newsapi_key_here
   MEDIASTACK_KEY=your_mediastack_key_here
   GUARDIAN_KEY=your_guardian_key_here

   # AI services (optional)
   OPENAI_API_KEY=your_openai_key_here
   ANTHROPIC_API_KEY=your_anthropic_key_here
   DEEPL_API_KEY=your_deepl_key_here
   ```

4. **Initialize the database**:
   ```bash
   terraintel init
   ```

### Basic Workflow

```bash
# Fetch latest articles from RSS feeds (free, unlimited)
terraintel fetch --source rss --country us

# Or fetch from NewsData.io (200 requests/day free)
terraintel fetch --source newsdata --country us

# View your personalized brief
terraintel brief

# Start the web dashboard
terraintel web --port 5001
# Then visit: http://localhost:5001
```

## 📚 Core Commands

### Data Collection

```bash
# Fetch from RSS feeds (free, unlimited, 80+ sources)
terraintel fetch --source rss --country us --country de

# Fetch from NewsData.io (free tier: 200 req/day)
terraintel fetch --source newsdata --country us

# Fetch from all configured sources
terraintel fetch --source all --country us

# Search for specific keywords across sources
terraintel search "cybersecurity" --max-results 50

# Automated fetching with daemon
terraintel daemon start
terraintel daemon status
terraintel daemon stop
```

### Analysis & Viewing

```bash
# Generate your daily brief
terraintel brief

# Brief with filters
terraintel brief --country de --hours 48
terraintel brief --topic security --limit 30
terraintel brief --state CA --city "San Francisco"

# Analyze trending topics
terraintel trending --hours 24 --top-n 10

# Cluster similar articles
terraintel cluster --hours 24 --method embeddings

# Compare media framing across sources
terraintel framing 42 --sources "bbc,cnn,rt"

# View detailed article
terraintel view 123 --translate
```

### Entity & Alert Management

```bash
# Track custom entities (via web interface or API)
# Visit http://localhost:5001 -> Entities -> Add Custom Entity

# View entity dashboard
# Visit http://localhost:5001/entity/[entity_id]

# Manage alerts (via web interface)
# Visit http://localhost:5001/alerts
```

### Configuration

```bash
# View all settings
terraintel preferences

# Configure preferences
terraintel config brief_size 30
terraintel config default_hours 48
terraintel config excluded_topics sports,entertainment

# Add topics of interest
terraintel topic security
terraintel topic defense
terraintel topic energy

# Add countries to monitor
terraintel country us
terraintel country de
terraintel country jp

# List available options
terraintel countries
terraintel languages
terraintel locations --country us
```

### Database & Export

```bash
# View statistics
terraintel stats

# Export data
terraintel export --format pdf --output report.pdf --hours 24
terraintel export --format xlsx --output data.xlsx --country us

# Database management
terraintel db-status
terraintel cleanup --dry-run
terraintel clear --yes  # WARNING: Deletes all data
```

### Web Dashboard

```bash
# Start web interface
terraintel web --port 5001

# With debug mode
terraintel web --port 5001 --debug

# Custom host/port
terraintel web --host 0.0.0.0 --port 8080
```

## 🌐 Web Dashboard

Access the modern web interface at `http://localhost:5001` after running `terraintel web --port 5001`.

### Dashboard Pages

- **Dashboard** (`/`) - Overview statistics, recent triggers, top entities, sentiment analysis
- **Articles** (`/articles`) - Browse, search, and filter all articles with pagination
- **Alerts** (`/alerts`) - Create and manage alert rules with trigger history
- **Entities** (`/entities`) - Track people, organizations, locations, and custom entities
- **Settings** (`/settings`) - Configure data sources, topics, countries, and processing options

### Settings Configuration

The settings page provides an intuitive interface to configure:

**Data Sources**
- RSS Feeds (Free, unlimited, 80+ sources) - Recommended
- NewsData.io (Free tier: 200 req/day) - Active
- NewsAPI (Paid) - Optional
- Mediastack (Paid) - Optional
- Guardian (Paid) - Optional

**Topics of Interest**
- Politics, Defense, Security, Energy, Economics, Technology, Health, Environment, Business

**Countries to Monitor**
- 60+ countries including US, UK, Germany, France, China, Russia, Japan, India, Australia

**Processing Options**
- Max articles per fetch
- Brief size
- Default lookback period
- Translation toggle
- Summarization toggle

**Advanced Settings**
- Preferred language
- Database retention (days)
- Max database size (MB)
- Auto-fetch toggle

Settings are persisted to localStorage and can be saved/reset via the UI.

## 🎯 Data Sources

| Source | Cost | Rate Limit | Coverage | Full Content |
|--------|------|------------|----------|--------------|
| **RSS Feeds** | Free | Unlimited | 80+ sources, global | ✅ 98% (extracted) |
| **NewsData.io** | Free tier | 200 req/day | 60+ countries | ✅ 90% (extracted) |
| **NewsAPI** | Free tier | 100 req/day | Good for US | ✅ 85% |
| **Mediastack** | Paid | Varies | Global | ✅ 90% |
| **Guardian** | Free tier | 5000 req/day | UK-focused | ✅ 95% |

**Recommendation**: Use RSS + NewsData.io for maximum free coverage with full article content.

## 📊 Topic Categories

TerraIntel automatically detects and tags articles across **13 categories** using **847 keywords**:

1. **Politics** (52 keywords) - Government, elections, legislation, diplomacy
2. **Defense** (55 keywords) - Military, weapons, NATO, warfare
3. **Security** (65 keywords) - Cybersecurity, terrorism, threats, intelligence
4. **Energy** (65 keywords) - Oil, gas, renewables, power grids
5. **Economics** (84 keywords) - Markets, finance, trade, GDP
6. **Business** (66 keywords) - Companies, startups, mergers
7. **Technology** (78 keywords) - AI, software, hardware, innovation
8. **Health** (76 keywords) - Medical, diseases, healthcare
9. **Environment** (52 keywords) - Climate, pollution, conservation
10. **Science** (63 keywords) - Research, discoveries, space
11. **Sports** (69 keywords) - Athletics, tournaments, leagues
12. **Entertainment** (58 keywords) - Movies, music, celebrities, gaming
13. **Law** (64 keywords) - Courts, trials, legal cases

See `TOPIC_KEYWORDS.txt` for the complete keyword lists.

### Topic Detection Method

1. **Text Analysis**: Analyzes title (3x weight), description (2x weight), and content (1x weight)
2. **Keyword Matching**: Matches against 847 keywords with phrase detection
3. **Scoring**: Calculates relevance score for each topic category
4. **Threshold**: Minimum 15% relevance required
5. **Selection**: Up to 3 most relevant topics assigned per article

## 🌍 Supported Countries

TerraIntel supports **60+ countries** including:

🇺🇸 United States (us) • 🇬🇧 United Kingdom (gb) • 🇩🇪 Germany (de) • 🇫🇷 France (fr) • 🇯🇵 Japan (jp) • 🇨🇳 China (cn) • 🇮🇳 India (in) • 🇧🇷 Brazil (br) • 🇦🇺 Australia (au) • 🇨🇦 Canada (ca) • 🇷🇺 Russia (ru) • 🇰🇷 South Korea (kr) • 🇲🇽 Mexico (mx) • 🇮🇹 Italy (it) • 🇪🇸 Spain (es) • 🇸🇪 Sweden (se) • 🇳🇴 Norway (no) • 🇩🇰 Denmark (dk) • 🇫🇮 Finland (fi) • 🇵🇱 Poland (pl) • 🇳🇱 Netherlands (nl) • 🇧🇪 Belgium (be) • 🇨🇭 Switzerland (ch) • 🇦🇹 Austria (at) • And many more...

Run `terraintel countries` for the complete list.

## 📍 Regional Coverage

**US States**: All 50 states with full names and 2-letter codes (NY, CA, TX, etc.)

**Major Cities** (200+):
- **US**: New York, Los Angeles, Chicago, Houston, San Francisco, Seattle, Boston, etc.
- **UK**: London, Birmingham, Manchester, Glasgow, Edinburgh, etc.
- **Germany**: Berlin, Hamburg, Munich, Frankfurt, Cologne, etc.
- **France**: Paris, Lyon, Marseille, Toulouse, etc.
- **Japan**: Tokyo, Osaka, Kyoto, Yokohama, etc.
- **China**: Beijing, Shanghai, Shenzhen, Guangzhou, etc.

## 🏗️ Architecture

```
terraintel/
├── Core Data Pipeline
│   ├── database.py           # SQLAlchemy models (13 tables)
│   ├── rss_fetcher.py        # RSS feed aggregation (80+ sources)
│   ├── newsdata_fetcher.py   # NewsData.io integration
│   ├── fetcher.py            # NewsAPI integration
│   ├── mediastack_fetcher.py # Mediastack integration
│   ├── guardian_fetcher.py   # Guardian API integration
│   └── extractor.py          # 3-tier article extraction
│
├── NLP & Analysis
│   ├── nlp_processor.py      # spaCy entity extraction
│   ├── sentiment_analyzer.py # VADER + TextBlob sentiment
│   ├── topic_detector.py     # 847-keyword topic detection
│   ├── location_extractor.py # City/state extraction + geocoding
│   ├── embeddings.py         # Vector embeddings for clustering
│   └── clustering.py         # Article clustering algorithms
│
├── Intelligence Features
│   ├── custom_entities.py    # Custom entity tracking
│   ├── alert_engine.py       # Alert rules & trigger engine
│   ├── highlights.py         # Smart highlights generation
│   ├── trending.py           # Trending analysis
│   └── framing_analysis.py   # Media bias detection
│
├── AI Services
│   ├── translator.py         # Language detection + translation
│   ├── summarizer.py         # AI summarization (OpenAI/Anthropic)
│   └── query_engine.py       # Natural language querying
│
├── Automation
│   ├── daemon.py             # Background fetch daemon
│   ├── auto_manager.py       # Auto-cleanup & management
│   └── scheduler.py          # Task scheduling
│
├── Interfaces
│   ├── cli.py                # Terminal interface (2600+ lines)
│   ├── brief.py              # Brief generation + display
│   ├── webapp.py             # Flask web application
│   ├── templates/            # Jinja2 templates (dark theme)
│   │   ├── base.html         # Base template with navbar
│   │   ├── index.html        # Dashboard
│   │   ├── articles.html     # Articles browser
│   │   ├── alerts.html       # Alert management
│   │   ├── entities.html     # Entity tracking
│   │   └── settings.html     # Settings configuration
│   └── static/               # CSS, JS, images
│
├── Configuration
│   ├── config.py             # Configuration management
│   └── processor.py          # Article processing pipeline
│
└── Export
    └── export.py             # Multi-format export (MD, JSON, CSV, PDF, XLSX)
```

## 🔧 Advanced Usage

### Security Analyst Workflow

```bash
# Configure for security focus
terraintel config excluded_topics sports,entertainment
terraintel topic security
terraintel topic defense
terraintel topic politics

# Fetch from key regions
terraintel fetch --source all --country us --country ru --country cn

# Start daemon for continuous monitoring
terraintel daemon start --interval 3600  # Fetch every hour

# View security brief
terraintel brief --topic security --limit 30

# Track specific entities (via web UI)
# Visit http://localhost:5001/entities -> Add Custom Entity
# Name: "APT28", Search phrases: "APT28, Fancy Bear, Sofacy"

# Set up alerts (via web UI)
# Visit http://localhost:5001/alerts -> Create Alert
# Type: Keyword, Keyword: "ransomware", Delivery: Email
```

### Journalist Research Workflow

```bash
# Search for investigation topics
terraintel search "corruption" --max-results 100
terraintel search "money laundering" --sources newsapi,guardian

# Cluster related articles
terraintel cluster --hours 168 --min-sources 3

# Analyze media framing
terraintel framing 42 --sources "bbc,cnn,rt,xinhua"

# Track entities across time
# Use web UI to create custom entity for investigation target

# Export findings
terraintel export --format pdf --output investigation.pdf --hours 168
```

### Corporate Intelligence Workflow

```bash
# Track competitors (via web UI)
# Create custom entities for each competitor

# Monitor industry topics
terraintel topic technology
terraintel topic business
terraintel country us --country de --country cn

# Daily automated monitoring
terraintel daemon start --interval 7200

# Generate executive brief
terraintel brief --topic business --limit 20
terraintel export --format xlsx --output daily_intelligence.xlsx
```

## 🐛 Troubleshooting

### No articles in brief
```bash
terraintel stats  # Check if articles exist
terraintel fetch --source rss --country us  # Fetch articles
terraintel brief --hours 72  # Increase time window
```

### Web interface not loading
```bash
# Check if port is in use
lsof -i :5001

# Use different port
terraintel web --port 5002

# Check for errors
terraintel web --debug
```

### Database issues
```bash
# Check database status
terraintel db-status

# Cleanup old articles
terraintel cleanup --dry-run

# Nuclear option (deletes everything)
rm terraintel.db
terraintel init
```

### API key errors
```bash
# Verify .env configuration
cat .env

# Check which keys are configured
terraintel preferences | grep -i api

# Test with free sources (no API key needed)
terraintel fetch --source rss --country us
```

## 📝 Database Schema

**13 Tables**:
- `articles` - Article content and metadata
- `translations` - Translated article versions
- `summaries` - AI-generated summaries
- `entities` - Extracted entities (people, organizations, locations)
- `entity_mentions` - Entity mention tracking
- `custom_entities` - User-defined entities
- `sentiment_analysis` - Sentiment scores
- `alerts` - Alert rule definitions
- `alert_triggers` - Alert trigger history
- `article_clusters` - Clustered articles
- `framing_analysis` - Media bias analysis
- `user_preferences` - User settings
- `daemon_runs` - Daemon execution logs

## 📄 License

MIT License - See LICENSE file for details

## 🤝 Contributing

We welcome contributions! Whether you're fixing bugs, adding features, or improving documentation, your help is appreciated.

## 📧 Support

For issues, questions, or feature requests:
- File an issue on GitHub
- Email: support@terraintel.com (coming soon)
- Documentation: `docs/` folder

---

**TerraIntel** - *Your intelligent window to global events, powered by AI and delivered everywhere.*

Built for analysts. Designed for insight. Open for everyone.
