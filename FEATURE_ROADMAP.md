# TerraIntel Feature Progression Roadmap

## Overview
This roadmap outlines the implementation plan for four major feature extensions that will transform TerraIntel from a news aggregation tool into a comprehensive intelligence platform with automation, advanced analysis, and workflow integration capabilities.

---

## 🧠 Phase 1: Intelligence & Analysis Layer

### Overview
Build advanced analytical capabilities for entity tracking, sentiment analysis, and cross-source comparison to reveal narrative shifts and information quality patterns.

### 1.1 Entity Tracking System
**Priority:** HIGH | **Estimated Effort:** 2-3 weeks

#### Database Schema Extensions
```python
# New tables to add to database.py

class Entity(Base):
    """Track entities (people, organizations, companies) across articles."""
    __tablename__ = 'entities'

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(50))  # 'person', 'organization', 'company', 'location'
    name = Column(String(200), unique=True, nullable=False)
    canonical_name = Column(String(200))  # For name variants (e.g., "US" -> "United States")
    description = Column(Text)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow)
    article_count = Column(Integer, default=0)

    # Relationships
    mentions = relationship("EntityMention", back_populates="entity", cascade="all, delete-orphan")


class EntityMention(Base):
    """Track each mention of an entity in an article."""
    __tablename__ = 'entity_mentions'

    id = Column(Integer, primary_key=True)
    entity_id = Column(Integer, ForeignKey('entities.id'), nullable=False)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    mention_count = Column(Integer, default=1)  # Times mentioned in article
    context = Column(Text)  # Surrounding text snippet
    prominence = Column(Float)  # 0-1 score: title mention = 1.0, body = 0.5
    extracted_at = Column(DateTime, default=datetime.utcnow)

    entity = relationship("Entity", back_populates="mentions")
    article = relationship("Article", back_populates="entity_mentions")
```

#### Implementation Files
**New:** `terraintel/entity_extractor.py`
```python
# Entity extraction using NLP (spaCy or similar)
- Extract named entities from articles
- Classify entity types (PERSON, ORG, GPE, etc.)
- Handle entity disambiguation (same name = same entity?)
- Calculate prominence scores
```

**New:** `terraintel/entity_tracker.py`
```python
# Entity tracking and timeline analysis
- Track entity mentions over time
- Calculate entity "velocity" (trending up/down)
- Generate entity timelines
- Co-occurrence analysis (which entities appear together)
```

#### CLI Commands
```bash
# Track a specific entity
terraintel entity track "OpenAI" --type organization --days 30

# Show entity timeline
terraintel entity timeline "Donald Trump" --chart

# List trending entities
terraintel entity trending --type person --hours 24

# Entity co-occurrence network
terraintel entity network "Ukraine" --depth 2
```

#### Dependencies
- `spacy` + `en_core_web_sm` model (or `en_core_web_trf` for better accuracy)
- OR `transformers` + NER model for more accuracy
- `fuzzywuzzy` for entity name matching

---

### 1.2 Sentiment Analysis
**Priority:** MEDIUM | **Estimated Effort:** 1-2 weeks

#### Database Schema Extensions
```python
class SentimentAnalysis(Base):
    """Store sentiment analysis results for articles."""
    __tablename__ = 'sentiment_analyses'

    id = Column(Integer, primary_key=True)
    article_id = Column(Integer, ForeignKey('articles.id'), nullable=False)
    overall_sentiment = Column(String(20))  # 'positive', 'negative', 'neutral'
    sentiment_score = Column(Float)  # -1.0 to 1.0
    confidence = Column(Float)  # 0.0 to 1.0

    # Entity-specific sentiment (sentiment ABOUT entities)
    entity_sentiments = Column(Text)  # JSON: {entity_name: {sentiment, score}}

    analysis_method = Column(String(50))  # 'vader', 'transformers', 'openai'
    analyzed_at = Column(DateTime, default=datetime.utcnow)

    article = relationship("Article", back_populates="sentiment")
```

#### Implementation Files
**New:** `terraintel/sentiment_analyzer.py`
```python
# Multi-strategy sentiment analysis
- VADER (rule-based, fast) for quick analysis
- Transformers (BERT-based) for accuracy
- Entity-specific sentiment extraction
- Aggregate sentiment by topic/entity/source
```

#### CLI Commands
```bash
# Analyze sentiment for a topic
terraintel sentiment "climate change" --days 7 --by-source

# Track sentiment shifts over time
terraintel sentiment timeline "Federal Reserve" --chart

# Compare sentiment across sources
terraintel sentiment compare "immigration" --sources "nytimes,foxnews,bbc"
```

#### Dependencies
- `vaderSentiment` (fast, rule-based)
- `transformers` + `cardiffnlp/twitter-roberta-base-sentiment` (accurate)

---

### 1.3 Cross-Source Comparison
**Priority:** HIGH | **Estimated Effort:** 2 weeks

#### Database Schema Extensions
```python
class ArticleCluster(Base):
    """Group articles covering the same story from different sources."""
    __tablename__ = 'article_clusters'

    id = Column(Integer, primary_key=True)
    topic = Column(String(200))  # Main topic/event
    earliest_article = Column(DateTime)
    latest_article = Column(DateTime)
    article_count = Column(Integer, default=0)
    source_diversity = Column(Float)  # 0-1: how many different sources
    created_at = Column(DateTime, default=datetime.utcnow)

    articles = relationship("ArticleClusterMember", back_populates="cluster")


class ArticleClusterMember(Base):
    """Link articles to clusters."""
    __tablename__ = 'article_cluster_members'

    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey('article_clusters.id'))
    article_id = Column(Integer, ForeignKey('articles.id'))
    similarity_score = Column(Float)  # How similar to cluster centroid

    cluster = relationship("ArticleCluster", back_populates="articles")
    article = relationship("Article")


class FramingAnalysis(Base):
    """Analyze how different sources frame the same story."""
    __tablename__ = 'framing_analyses'

    id = Column(Integer, primary_key=True)
    cluster_id = Column(Integer, ForeignKey('article_clusters.id'))
    source_name = Column(String(200))

    # Framing indicators
    word_choices = Column(Text)  # JSON: distinctive words used
    entities_emphasized = Column(Text)  # JSON: which entities get focus
    sentiment_slant = Column(Float)  # -1 to 1
    framing_category = Column(String(50))  # 'conflict', 'human_interest', 'economic', etc.

    analyzed_at = Column(DateTime, default=datetime.utcnow)
```

#### Implementation Files
**New:** `terraintel/clustering.py`
```python
# Story clustering and comparison
- Cluster articles by similarity (TF-IDF + cosine similarity or embeddings)
- Identify same story from different sources
- Calculate source diversity metrics
```

**New:** `terraintel/framing_analyzer.py`
```python
# Framing analysis
- Extract distinctive word choices per source
- Identify emphasized vs downplayed entities
- Detect framing patterns (conflict, human interest, etc.)
- Generate comparison reports
```

#### CLI Commands
```bash
# Cluster recent articles
terraintel cluster --hours 24 --min-sources 3

# Show how sources cover a story differently
terraintel framing "inflation report" --compare

# Source credibility/bias analysis
terraintel sources analyze --topic "elections"
```

#### Dependencies
- `scikit-learn` (TF-IDF, clustering)
- `sentence-transformers` (for semantic embeddings - more accurate)

---

## 🔔 Phase 2: Alerting & Automation

### Overview
Transform TerraIntel from pull-based to push-based with automated monitoring, alerts, and scheduled fetching.

### 2.1 Alert System
**Priority:** HIGH | **Estimated Effort:** 2 weeks

#### Database Schema Extensions
```python
class Alert(Base):
    """User-defined alert rules."""
    __tablename__ = 'alerts'

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    alert_type = Column(String(50))  # 'keyword', 'entity', 'topic', 'volume', 'sentiment'

    # Alert conditions (JSON)
    conditions = Column(Text)  # e.g., {"keywords": ["OpenAI"], "min_articles": 3}

    # Filters
    country = Column(String(100))
    topics = Column(Text)  # JSON list
    sources = Column(Text)  # JSON list

    # Delivery settings
    delivery_method = Column(String(50))  # 'cli', 'email', 'webhook', 'slack', 'discord'
    delivery_config = Column(Text)  # JSON: webhook URL, email, etc.

    # Status
    enabled = Column(Boolean, default=True)
    last_triggered = Column(DateTime)
    trigger_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class AlertTrigger(Base):
    """Log of alert activations."""
    __tablename__ = 'alert_triggers'

    id = Column(Integer, primary_key=True)
    alert_id = Column(Integer, ForeignKey('alerts.id'))
    triggered_at = Column(DateTime, default=datetime.utcnow)
    article_ids = Column(Text)  # JSON list of matching articles
    trigger_reason = Column(Text)  # Why it triggered
    delivered = Column(Boolean, default=False)
```

#### Implementation Files
**New:** `terraintel/alert_engine.py`
```python
# Alert evaluation and triggering
- Evaluate alert conditions against new articles
- Keyword matching with regex support
- Volume thresholds (X articles in Y time)
- Entity appearance alerts
- Sentiment change alerts
- Cooldown/rate limiting
```

**New:** `terraintel/alert_delivery.py`
```python
# Multi-channel alert delivery
- CLI notifications (terminal-notifier on macOS, notify-send on Linux)
- Email (SMTP)
- Webhooks (generic POST)
- Slack integration
- Discord integration
- Telegram integration
```

#### CLI Commands
```bash
# Create alerts
terraintel alert create keyword "OpenAI" --min-articles 3 --notify slack
terraintel alert create entity "Elon Musk" --sentiment negative --notify email
terraintel alert create volume --topic "climate" --threshold 10 --hours 1

# Manage alerts
terraintel alert list
terraintel alert enable|disable <alert_id>
terraintel alert test <alert_id>
terraintel alert history <alert_id>

# Configure delivery channels
terraintel alert config slack --webhook-url "https://hooks.slack.com/..."
terraintel alert config email --smtp-server smtp.gmail.com --from alerts@example.com
```

#### Dependencies
- `requests` (webhooks)
- `smtplib` (email - built-in)
- `slack_sdk` (Slack integration)
- `discord.py` (Discord integration)
- `python-telegram-bot` (Telegram integration)

---

### 2.2 Daemon Mode / Background Scheduler
**Priority:** HIGH | **Estimated Effort:** 1-2 weeks

#### Implementation Files
**New:** `terraintel/daemon.py`
```python
# Background service for automated fetching
- APScheduler for job scheduling
- Configurable fetch intervals per country/source
- Alert evaluation on new articles
- Graceful shutdown handling
- Logging and error recovery
```

**New:** `terraintel/daemon_manager.py`
```python
# Daemon lifecycle management
- Start/stop/restart daemon
- Status checking
- PID file management
- Log rotation
```

#### CLI Commands
```bash
# Daemon management
terraintel daemon start --interval 30m  # Fetch every 30 minutes
terraintel daemon stop
terraintel daemon restart
terraintel daemon status
terraintel daemon logs --follow

# Configure schedule
terraintel daemon config --schedule "*/15 * * * *"  # Cron syntax
terraintel daemon config --countries us,gb --topics security,politics

# One-off scheduled tasks
terraintel schedule fetch --at "2024-01-15 14:00" --countries us
```

#### Configuration File
**New:** `~/.terraintel/daemon.yml`
```yaml
daemon:
  fetch_interval: 30m  # or cron: "*/30 * * * *"
  countries: [us, gb, fr]
  topics: [security, politics, energy]

  # Alert checking
  check_alerts: true
  alert_check_interval: 5m

  # Logging
  log_file: ~/.terraintel/daemon.log
  log_level: INFO
  log_max_size: 10MB
  log_backup_count: 5
```

#### Dependencies
- `APScheduler` (job scheduling)
- `python-daemon` (daemonization)
- `watchdog` (file system monitoring, optional)

---

## 📝 Phase 3: Better Summarization (Multi-Article Synthesis)

### Overview
Synthesize information across multiple articles covering the same story into coherent, comprehensive briefs.

### 3.1 Multi-Article Summarization
**Priority:** MEDIUM-HIGH | **Estimated Effort:** 2-3 weeks

#### Database Schema Extensions
```python
class TopicSynthesis(Base):
    """Synthesized summary across multiple articles on the same topic."""
    __tablename__ = 'topic_syntheses'

    id = Column(Integer, primary_key=True)
    topic = Column(String(200), nullable=False)
    cluster_id = Column(Integer, ForeignKey('article_clusters.id'))

    # Synthesized content
    synthesis_text = Column(Text)  # Main synthesis
    key_points = Column(Text)  # JSON list of key points
    source_breakdown = Column(Text)  # JSON: what each source emphasized
    consensus_points = Column(Text)  # JSON: what all sources agree on
    divergent_points = Column(Text)  # JSON: where sources disagree

    # Metadata
    article_count = Column(Integer)
    source_count = Column(Integer)
    synthesis_method = Column(String(50))  # 'extractive', 'abstractive', 'hybrid', 'llm'
    language = Column(String(10))
    created_at = Column(DateTime, default=datetime.utcnow)
```

#### Implementation Files
**New:** `terraintel/synthesis_engine.py`
```python
# Multi-article synthesis strategies

class SynthesisEngine:
    """Generate coherent summaries from multiple articles."""

    def synthesize_extractive(self, articles, max_sentences=10):
        """Extract most important sentences across articles."""
        # TF-IDF or TextRank to rank sentences
        # Deduplicate similar sentences
        # Order chronologically or by importance

    def synthesize_abstractive(self, articles, max_words=300):
        """Generate new summary text (requires LLM)."""
        # Use OpenAI/Anthropic API
        # Prompt engineering for synthesis
        # Handle context limits (chunk if needed)

    def identify_consensus(self, articles):
        """Find what all sources agree on."""
        # Extract claims from each article
        # Find overlapping information
        # Return consensus points

    def identify_divergence(self, articles):
        """Find where sources disagree."""
        # Contrast analysis
        # Identify conflicting claims
        # Source attribution
```

**Extend:** `terraintel/summarizer.py`
```python
# Add multi-article capabilities to existing summarizer
- Integrate with clustering to find related articles
- Call synthesis engine
- Format output for CLI display
```

#### CLI Commands
```bash
# Synthesize articles on a topic
terraintel synthesize "inflation report" --hours 24 --max-sources 10

# Show consensus vs divergence
terraintel synthesize "Ukraine conflict" --show-divergence

# Daily synthesis brief
terraintel brief --mode synthesis --topics security,politics

# Export synthesis as report
terraintel synthesize "climate summit" --export markdown --output ~/reports/
```

#### Sample Output
```markdown
## Inflation Report Analysis
**Sources:** 12 articles from 8 outlets
**Time Range:** Last 24 hours

### Consensus Points
✓ CPI rose 3.2% year-over-year in November
✓ Core inflation (excluding food/energy) decreased to 4.0%
✓ Federal Reserve likely to hold rates steady

### Key Divergences
⚠ **Economic Outlook:**
  - WSJ, Bloomberg: "Soft landing increasingly likely"
  - NYT: "Recession fears persist despite cooling inflation"
  - FT: "Too early to declare victory over inflation"

⚠ **Fed Rate Path:**
  - Reuters, AP: Rate cuts possible by Q2 2024
  - CNBC: No cuts until late 2024

### What Each Source Emphasized
- **Wall Street Journal**: Corporate earnings impact
- **New York Times**: Consumer spending behavior
- **Bloomberg**: Bond market reactions
- **Financial Times**: Global inflation comparisons

### Timeline
1. Nov 14, 8:00 AM - BLS releases CPI data
2. Nov 14, 8:30 AM - Markets rally on news
3. Nov 14, 2:00 PM - Fed officials comment cautiously
```

#### Dependencies
- `sumy` (extractive summarization)
- `transformers` + BART/T5 model (abstractive, if not using API)
- `openai` or `anthropic` (for LLM-based synthesis)
- `rank_bm25` (relevance ranking)

---

### 3.2 Narrative Tracking
**Priority:** MEDIUM | **Estimated Effort:** 1-2 weeks

#### Implementation Files
**New:** `terraintel/narrative_tracker.py`
```python
# Track how narratives evolve over time
- Extract main "storylines" from article clusters
- Track sentiment shifts in narratives
- Identify narrative "peaks" (major developments)
- Detect emerging vs fading narratives
```

#### CLI Commands
```bash
# Track narrative evolution
terraintel narrative track "AI regulation" --days 30 --chart

# Identify narrative peaks
terraintel narrative peaks --hours 72

# Compare competing narratives
terraintel narrative compare "inflation:transitory" "inflation:persistent"
```

---

## 🔌 Phase 4: Export & Integration

### Overview
Enable TerraIntel to integrate into existing workflows with exports, APIs, and webhook integrations.

### 4.1 Export System
**Priority:** HIGH | **Estimated Effort:** 1 week

#### Implementation Files
**New:** `terraintel/exporters/markdown_exporter.py`
```python
# Markdown report generation
- Format articles as markdown
- Include metadata, summaries, translations
- Generate table of contents
- Support templates
```

**New:** `terraintel/exporters/pdf_exporter.py`
```python
# PDF report generation
- Use reportlab or weasyprint
- Professional formatting
- Charts and visualizations
- Cover page with metadata
```

**New:** `terraintel/exporters/json_exporter.py`
```python
# JSON export for programmatic access
- Structured article data
- Include all relationships (summaries, translations, etc.)
- Support filtering and pagination
```

**New:** `terraintel/exporters/csv_exporter.py`
```python
# CSV export for spreadsheet analysis
- Flat structure with main fields
- Configurable columns
- Multiple sheets for complex data
```

#### CLI Commands
```bash
# Export formats
terraintel export --format markdown --output ~/reports/brief-2024-01-15.md
terraintel export --format pdf --output ~/reports/brief-2024-01-15.pdf --template executive
terraintel export --format json --output ~/data/articles.json --hours 24
terraintel export --format csv --output ~/data/articles.csv --country us

# Export with filters
terraintel export --topic security --days 7 --format pdf --include-summaries

# Scheduled exports
terraintel export schedule --daily --time "08:00" --format pdf --email user@example.com
```

#### Templates
**New:** `~/.terraintel/templates/`
```
executive_brief.md      # High-level summary for executives
analyst_report.md       # Detailed report with sources
daily_digest.md         # Daily news digest format
```

#### Dependencies
- `jinja2` (templating)
- `weasyprint` (HTML to PDF)
- `reportlab` (PDF generation alternative)
- `pandas` (CSV export)

---

### 4.2 REST API
**Priority:** MEDIUM | **Estimated Effort:** 2 weeks

#### Implementation Files
**New:** `terraintel/api/server.py`
```python
# FastAPI REST API server
- Article endpoints (list, search, get by ID)
- Topic/entity endpoints
- Alert management endpoints
- Synthesis endpoints
- Authentication (API keys)
```

#### API Endpoints
```
GET    /api/v1/articles              # List articles
GET    /api/v1/articles/{id}         # Get article
POST   /api/v1/articles/search       # Search articles
GET    /api/v1/topics/trending       # Trending topics
GET    /api/v1/entities/{name}       # Entity timeline
POST   /api/v1/synthesis             # Generate synthesis
GET    /api/v1/alerts                # List alerts
POST   /api/v1/alerts                # Create alert
PUT    /api/v1/alerts/{id}           # Update alert
DELETE /api/v1/alerts/{id}           # Delete alert
GET    /api/v1/brief                 # Generate brief
GET    /api/v1/export                # Export data
```

#### CLI Commands
```bash
# API server management
terraintel api start --port 8080 --host 0.0.0.0
terraintel api stop
terraintel api status
terraintel api keys create --name "my-app"
terraintel api keys list
terraintel api keys revoke <key>
```

#### Dependencies
- `fastapi` (API framework)
- `uvicorn` (ASGI server)
- `pydantic` (data validation)
- `python-jose` (JWT tokens for auth)

---

### 4.3 Webhook Integrations
**Priority:** MEDIUM | **Estimated Effort:** 1 week

#### Implementation Files
**New:** `terraintel/webhooks/webhook_manager.py`
```python
# Manage outgoing webhooks
- Trigger on new articles
- Trigger on alerts
- Retry logic and error handling
- Webhook signing for security
```

**New:** `terraintel/webhooks/integrations/`
```
slack_integration.py     # Slack webhooks and bot
discord_integration.py   # Discord webhooks
teams_integration.py     # Microsoft Teams
zapier_integration.py    # Zapier webhook format
```

#### CLI Commands
```bash
# Configure webhooks
terraintel webhook add slack --url "https://hooks.slack.com/..." --channel #intel
terraintel webhook add discord --url "https://discord.com/api/webhooks/..."
terraintel webhook add generic --url "https://myapp.com/webhooks/terraintel"

# Test webhooks
terraintel webhook test <webhook_id>

# Webhook triggers
terraintel webhook configure <webhook_id> --on new_article --filter "topic:security"
```

#### Webhook Payload Format
```json
{
  "event": "new_articles",
  "timestamp": "2024-01-15T14:30:00Z",
  "data": {
    "count": 5,
    "articles": [
      {
        "id": 123,
        "title": "...",
        "url": "...",
        "summary": "...",
        "topics": ["security"],
        "entities": ["OpenAI"]
      }
    ]
  }
}
```

---

## 🗺️ Implementation Roadmap & Priorities

### Phase Sequencing

#### **Sprint 1-2: Foundation (Weeks 1-4)**
1. Database schema extensions (all new tables)
2. Entity extraction & tracking (Phase 1.1)
3. Basic alert system (Phase 2.1)

**Deliverable:** `terraintel entity track`, `terraintel alert create`

---

#### **Sprint 3-4: Intelligence Layer (Weeks 5-8)**
1. Sentiment analysis (Phase 1.2)
2. Article clustering (Phase 1.3)
3. Cross-source framing analysis (Phase 1.3)

**Deliverable:** `terraintel sentiment`, `terraintel framing`, `terraintel cluster`

---

#### **Sprint 5-6: Automation (Weeks 9-12)**
1. Alert delivery channels (Phase 2.1)
2. Daemon mode (Phase 2.2)
3. Scheduled fetching

**Deliverable:** `terraintel daemon start`, multi-channel alerts working

---

#### **Sprint 7-8: Synthesis (Weeks 13-16)**
1. Multi-article summarization (Phase 3.1)
2. Consensus/divergence detection (Phase 3.1)
3. Narrative tracking (Phase 3.2)

**Deliverable:** `terraintel synthesize`, improved `terraintel brief --mode synthesis`

---

#### **Sprint 9-10: Integration (Weeks 17-20)**
1. Export system (Phase 4.1)
2. REST API (Phase 4.2)
3. Webhook integrations (Phase 4.3)

**Deliverable:** `terraintel export`, `terraintel api start`, webhook integrations

---

## 📊 Effort Summary

| Phase | Feature | Priority | Effort | Dependencies |
|-------|---------|----------|--------|--------------|
| 1.1 | Entity Tracking | HIGH | 2-3w | spaCy/transformers |
| 1.2 | Sentiment Analysis | MEDIUM | 1-2w | vaderSentiment, transformers |
| 1.3 | Cross-Source Comparison | HIGH | 2w | scikit-learn, sentence-transformers |
| 2.1 | Alert System | HIGH | 2w | requests, slack_sdk |
| 2.2 | Daemon Mode | HIGH | 1-2w | APScheduler, python-daemon |
| 3.1 | Multi-Article Synthesis | MEDIUM-HIGH | 2-3w | sumy, openai/anthropic |
| 3.2 | Narrative Tracking | MEDIUM | 1-2w | - |
| 4.1 | Export System | HIGH | 1w | jinja2, weasyprint |
| 4.2 | REST API | MEDIUM | 2w | fastapi, uvicorn |
| 4.3 | Webhook Integrations | MEDIUM | 1w | requests |

**Total Estimated Effort:** 16-22 weeks (4-5.5 months)

---

## 🔧 Technical Decisions

### NLP Library Choice
**Recommendation:** Start with **spaCy** for entity extraction (fast, good accuracy), fall back to **transformers** for sentiment (better accuracy)

**Rationale:**
- spaCy is faster and easier to deploy
- Transformers gives best accuracy for sentiment
- Can upgrade to transformers for entities later if needed

### Summarization Strategy
**Recommendation:** **Hybrid approach**
1. Extractive (sumy) for fast, cheap summarization
2. LLM API (OpenAI/Anthropic) for synthesis (optional, user-configured)

**Rationale:**
- Not everyone has/wants to pay for API credits
- Extractive works offline
- LLM synthesis is higher quality but costs money

### API vs Daemon
**Recommendation:** **Daemon is primary**, API is optional addon

**Rationale:**
- Most users will want automated fetching (daemon)
- API is useful for integrations but not core
- Can run both simultaneously if needed

---

## 🎯 Success Metrics

### Phase 1: Intelligence & Analysis
- ✅ Can track 50+ entities across 1000+ articles
- ✅ Sentiment analysis accuracy >75%
- ✅ Framing analysis identifies narrative differences

### Phase 2: Alerting & Automation
- ✅ Daemon runs reliably for 7+ days without intervention
- ✅ Alerts trigger within 5 minutes of matching articles
- ✅ 3+ delivery channels working (CLI, Slack, Email)

### Phase 3: Better Summarization
- ✅ Multi-article synthesis covers 10+ sources coherently
- ✅ Consensus/divergence detection accuracy >80%
- ✅ Synthesis is readable and actionable

### Phase 4: Export & Integration
- ✅ PDF exports are professional-quality
- ✅ API handles 100+ requests/sec
- ✅ Webhooks integrate with Slack, Discord, Zapier

---

## 🚀 Quick Start Recommendations

### If starting today, build in this order:

1. **Week 1-2:** Entity extraction (most impactful for analysts)
2. **Week 3-4:** Alert system (makes tool sticky)
3. **Week 5-6:** Daemon mode (enables automation)
4. **Week 7-8:** Export system (needed for sharing)
5. **Week 9-12:** Multi-article synthesis (differentiator)
6. **Week 13+:** Advanced features (sentiment, framing, API)

This gets you to a **working, differentiated product in ~3 months** with the most valuable features first.

---

## 📝 Next Steps

Ready to start implementation? Here's the immediate action plan:

### Action Items
1. ✅ Review and approve this roadmap
2. ⬜ Install initial dependencies (`spacy`, `APScheduler`, etc.)
3. ⬜ Extend database schema with Entity tables
4. ⬜ Implement basic entity extraction
5. ⬜ Create `terraintel entity track` command
6. ⬜ Write tests for entity extraction

**Let's start with Phase 1.1 (Entity Tracking) - it's high impact and foundational for other features.**
