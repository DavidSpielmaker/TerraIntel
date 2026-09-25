# TerraIntel Full Content Extraction - Quick Usage Guide

## 🚀 Quick Start (No API Keys Needed!)

### Option 1: RSS Feeds (Recommended - 100% Free)
```bash
# Fetch from UK news sources (BBC, Guardian, etc.)
terraintel fetch --source rss --country gb

# Fetch from US news sources (CNN, ABC, CBS, Fox, etc.)
terraintel fetch --source rss --country us

# Fetch from German news sources
terraintel fetch --source rss --country de

# Fetch from Japanese news sources
terraintel fetch --source rss --country jp
```

**Supported Countries:** us, gb, de, fr, jp, cn, in, au, br, ru, ae
**Articles per fetch:** ~40-100 (depends on country)
**Content:** Full articles extracted automatically
**Cost:** FREE, UNLIMITED

---

### Option 2: GDELT (Free, Global Coverage)
```bash
# Fetch from GDELT
terraintel fetch --source gdelt --country us

# Fetch with city/state filtering
terraintel fetch --source gdelt --country us --city "New York" --state NY

# Fetch from multiple countries
terraintel fetch --source gdelt --country us,gb,de
```

**Supported Countries:** 60+ countries
**Languages:** 65 languages
**Content:** Full articles extracted automatically
**Cost:** FREE, UNLIMITED
**Note:** May hit rate limits under heavy usage

---

### Option 3: NewsData.io (Free Tier - 2,000 articles/day)

#### Setup (One-time)
1. Go to https://newsdata.io/
2. Sign up for free account
3. Get your API key
4. Add to `.env` file:
   ```
   NEWSDATA_API_KEY=your_key_here
   ```

#### Usage
```bash
# Fetch from NewsData.io
terraintel fetch --source newsdata --country us

# Fetch with category filter
terraintel fetch --source newsdata --country us --category politics

# Fetch with language filter
terraintel fetch --source newsdata --country us --category technology

# Available categories:
# business, entertainment, environment, food, health, politics,
# science, sports, technology, top, world
```

**Supported Countries:** 54 countries
**Languages:** 22 languages
**Content:** Full articles from API + extraction fallback
**Cost:** FREE (200 requests/day = 2,000 articles/day)

---

## 🔄 Fetching Strategies

### Strategy 1: Daily Brief (Recommended)
```bash
# Fetch from all free sources once per day
terraintel fetch --source gdelt --country us,gb,de
terraintel fetch --source rss --country us,gb,de

# View your brief
terraintel brief
```

### Strategy 2: Topic-Specific Monitoring
```bash
# Configure topics
terraintel config topics defense,energy,security,politics

# Fetch from RSS (best topic detection)
terraintel fetch --source rss --country us

# View brief filtered by topics
terraintel brief --hours 24
```

### Strategy 3: Maximum Coverage (All Sources)
```bash
# Fetch from all sources at once
terraintel fetch --source all --country us

# This will fetch from:
# - GDELT (if not rate-limited)
# - RSS feeds
# - NewsData.io (if API key configured)
# - Other sources (if API keys configured)
```

---

## 📊 Verifying Full Content

### Check Database Content
```bash
# View article with full content
terraintel view <article_id>

# Check recent articles
terraintel brief --hours 6

# Export to see full content
terraintel export --format json --hours 24 --output recent_articles.json
```

### Database Query (Advanced)
```bash
sqlite3 terraintel.db "SELECT title, LENGTH(content) as content_length FROM articles ORDER BY fetched_at DESC LIMIT 10"
```

Expected output:
```
Title                                    | content_length
-----------------------------------------|---------------
Lebanon enters talks with Israel...      | 10750
BBC joins paramedics on duty...          | 892
Hungary's next PM would pick up...       | 4006
```

---

## 🎯 Best Practices

### 1. Use RSS as Primary Source
- **Why:** 100% free, unlimited, 100% success rate
- **Coverage:** 80+ major news sources
- **Content:** Full articles extracted
- **Speed:** Fast parallel extraction

```bash
terraintel fetch --source rss --country us,gb,de
```

### 2. Add GDELT for Global Coverage
- **Why:** Covers 60+ countries, 65 languages
- **Limitation:** May hit rate limits
- **Use case:** International news, regional filtering

```bash
terraintel fetch --source gdelt --country jp,cn,kr,in
```

### 3. Supplement with NewsData.io (Optional)
- **Why:** Official API with AI tags and sentiment
- **Limitation:** 200 requests/day free tier
- **Use case:** Specific categories, additional sources

```bash
terraintel fetch --source newsdata --country us --category politics
```

---

## ⚙️ Configuration

### Set Default Countries
```bash
terraintel config countries us,gb,de,jp
```

### Set Topics of Interest
```bash
terraintel config topics defense,energy,security,politics,technology
```

### Set Preferred Language for Translation
```bash
terraintel config preferred_language en
```

### Disable Translation/Summarization for Faster Fetching
```bash
terraintel fetch --source rss --country us --no-translate --no-summarize
```

---

## 🐛 Troubleshooting

### Issue: "GDELT rate limit exceeded"
**Solution:** Use RSS instead
```bash
terraintel fetch --source rss --country us
```

### Issue: "NewsData.io key not configured"
**Solution:** Either:
1. Add API key to `.env` file, OR
2. Use free sources (RSS, GDELT)
```bash
terraintel fetch --source rss --country us
```

### Issue: "No articles found"
**Possible causes:**
1. Check internet connection
2. Try different country code
3. Use `--source all` to try all sources

```bash
terraintel fetch --source all --country us
```

### Issue: "Content length is 0 or very short"
**Check:**
1. Verify articles with: `terraintel view <article_id>`
2. Run test:
```bash
python3 -c "from terraintel.rss_fetcher import RSSFetcher; r = RSSFetcher(); print(len(r.fetch_from_feed('http://feeds.bbci.co.uk/news/world/rss.xml', max_articles=1)[0].get('content', '')))"
```

---

## 📈 Performance Tips

### Faster Fetching (Skip Translation/Summarization)
```bash
terraintel fetch --source rss --country us --no-translate --no-summarize
```

### Limit Articles per Fetch
```bash
terraintel config max_articles_per_fetch 25
```

### Parallel Fetching (Multiple Countries)
```bash
terraintel fetch --source rss --country us,gb,de,fr,jp
```

---

## 💡 Advanced Use Cases

### 1. Regional Intelligence Monitoring
```bash
# Monitor specific US state
terraintel fetch --source gdelt --country us --state NY --city "New York"

# View brief for that region
terraintel brief --hours 24
```

### 2. Topic-Specific Alerts
```bash
# Configure alerts
terraintel alert keyword --keyword "cybersecurity" --channel email

# Fetch and auto-detect
terraintel fetch --source rss --country us
```

### 3. Cross-Source Analysis
```bash
# Fetch from multiple sources
terraintel fetch --source all --country us

# View clustering analysis
terraintel trending --hours 24
```

### 4. Export for External Analysis
```bash
# Export full content to JSON
terraintel export --format json --hours 48 --output analysis.json

# Export to Excel with full content
terraintel export --format excel --hours 24 --output report.xlsx

# Export to PDF report
terraintel export --format pdf --hours 24 --output intelligence_brief.pdf
```

---

## 🎓 Examples

### Example 1: Daily Intelligence Brief
```bash
# Morning routine
terraintel fetch --source rss --country us,gb
terraintel fetch --source gdelt --country cn,ru,ir
terraintel brief --hours 24

# Export for sharing
terraintel export --format pdf --hours 24 --output daily_brief.pdf
```

### Example 2: Topic Monitoring
```bash
# Configure topics
terraintel config topics energy,defense,cybersecurity

# Fetch
terraintel fetch --source rss --country us,gb,de

# View trending
terraintel trending --topic energy --hours 48
```

### Example 3: Entity Tracking
```bash
# Track specific entities
terraintel entity track --name "NATO" --type ORG
terraintel entity track --name "Vladimir Putin" --type PERSON

# Fetch new articles
terraintel fetch --source all --country us,ru,ua

# View entity timeline
terraintel entity timeline --name "NATO" --days 7
```

---

## 📞 Need Help?

### Quick Checks
1. ✅ Database initialized? Run `terraintel init`
2. ✅ Using latest code? Pull latest changes
3. ✅ Virtual environment activated? Run `source .venv/bin/activate`

### Test Commands
```bash
# Test RSS fetcher
python3 -c "from terraintel.rss_fetcher import RSSFetcher; print('✓ RSS working')"

# Test database
sqlite3 terraintel.db "SELECT COUNT(*) FROM articles"

# Test full content
terraintel view $(sqlite3 terraintel.db "SELECT id FROM articles LIMIT 1")
```

### Support Resources
- Documentation: `/Users/davidspielmaker/Documents/TerraIntel/README.md`
- Implementation Details: `/Users/davidspielmaker/Documents/TerraIntel/FULL_CONTENT_ENHANCEMENT.md`
- Issue Tracker: Create issue in repository

---

## ✅ Checklist for First Use

- [ ] Database initialized (`terraintel init`)
- [ ] Virtual environment activated
- [ ] Test RSS fetch: `terraintel fetch --source rss --country gb --no-translate --no-summarize`
- [ ] Verify content: `terraintel view <article_id>`
- [ ] Configure topics: `terraintel config topics <your_topics>`
- [ ] Set up brief: `terraintel brief`
- [ ] (Optional) Add NewsData.io API key to `.env`

**You're ready to go! Start with RSS for guaranteed full content.**
