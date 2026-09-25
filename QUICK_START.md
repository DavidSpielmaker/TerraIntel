# TerraIntel Quick Start Guide

## ✅ Fixed and Ready to Use!

The database schema issue has been resolved. TerraIntel is now fully operational with all 5 data sources!

---

## 🚀 Get Started in 3 Steps

### 1. Initialize Database
```bash
terraintel init
```

### 2. Fetch Articles (No API Keys Needed!)
```bash
# RECOMMENDED: Fetch from ALL sources (maximum coverage)
terraintel fetch --source all --country us

# This fetches from:
#   - RSS feeds (free, no API key)
#   - GDELT (free, no API key)
#   - NewsAPI (if configured)
#   - Mediastack (if configured)
#   - Guardian (if configured)

# Or fetch from individual sources:
terraintel fetch --source rss --country us
terraintel fetch --source gdelt --country us
```

### 3. View Your Brief
```bash
terraintel brief --limit 10
```

---

## 📊 What Just Happened?

You successfully fetched **10 new articles** from RSS feeds!

Check your stats:
```bash
terraintel stats
```

---

## 🎯 Available Sources (No API Keys Required)

### 1. RSS Feeds ⭐ RECOMMENDED
```bash
terraintel fetch --source rss --country us
terraintel fetch --source rss --country gb
terraintel fetch --source rss --country de
```

**Why RSS?**
- ✅ FREE and unlimited
- ✅ No API keys needed
- ✅ 80+ curated international sources
- ✅ Direct from publishers (BBC, Reuters, CNN, etc.)

### 2. GDELT
```bash
terraintel fetch --source gdelt --country us
terraintel fetch --source gdelt --country us --city "New York"
terraintel fetch --source gdelt --country us --state California
```

**Why GDELT?**
- ✅ FREE and unlimited
- ✅ City/state filtering
- ✅ 65 languages
- ✅ Real-time updates

---

## 🔑 Optional: Add API Keys for More Sources

### Mediastack (7,500+ sources)
1. Get free key: https://mediastack.com
2. Add to `.env`: `MEDIASTACK_API_KEY=your_key`
3. Use: `terraintel fetch --source mediastack --country us`

### The Guardian (Premium content)
1. Get free key: https://open-platform.theguardian.com
2. Add to `.env`: `GUARDIAN_API_KEY=your_key`
3. Use: `terraintel fetch --source guardian`

### NewsAPI
1. Get free key: https://newsapi.org
2. Add to `.env`: `NEWSAPI_KEY=your_key`
3. Use: `terraintel fetch --source newsapi --country us`

---

## 💡 Pro Tips

### Fetch from Multiple Countries
```bash
terraintel fetch --source rss --country us --country gb --country de
```

### Get Maximum Coverage
```bash
# Fetch from ALL available sources
terraintel fetch --source all --country us
```

### View Specific Topics
```bash
terraintel brief --topic security
terraintel brief --topic politics
terraintel brief --topic technology
```

### Regional Filtering (GDELT only)
```bash
terraintel fetch --source gdelt --country us --city "Washington"
terraintel brief --city "Washington" --topic politics
```

---

## 📈 Available Countries

**RSS Feeds Available For:**
- 🇺🇸 US - NPR, CNN, Washington Post, New York Times
- 🇬🇧 UK - BBC, The Guardian, Financial Times, The Independent
- 🇩🇪 Germany - Deutsche Welle, Der Spiegel
- 🇫🇷 France - France 24, Le Monde
- 🇯🇵 Japan - Japan Times, NHK World
- 🇨🇳 China - China Daily, South China Morning Post
- 🇮🇳 India - Times of India, The Hindu
- 🇦🇺 Australia - ABC News, Sydney Morning Herald
- 🇷🇺 Russia - RT News, TASS
- Plus: Brazil, UAE, and more...

**All Countries Supported by:**
- GDELT (65 languages, all countries)
- NewsAPI (60+ countries)
- Mediastack (50+ countries)
- Guardian (UK focus, international coverage)

---

## 🎬 Example Workflow

```bash
# Morning: Fetch latest news
terraintel fetch --source rss --country us --country gb

# View your personalized brief
terraintel brief --hours 24 --limit 20

# Deep dive on specific topics
terraintel brief --topic security --limit 15

# Regional focus
terraintel fetch --source gdelt --country us --city "New York"
terraintel brief --city "New York" --topic politics
```

---

## ⚠️ SSL Certificate Warnings

You may see SSL warnings for some RSS feeds (NPR, Washington Post, NYT). This is normal and doesn't affect functionality. The articles are still successfully fetched from other sources.

---

## 📚 Full Documentation

- **Complete Feature List**: See `README.md`
- **Data Sources Details**: See `DATA_SOURCES_ENHANCEMENT.md`
- **Configuration Options**: Run `terraintel config`

---

## ✨ You're All Set!

Start exploring global news with TerraIntel. No API keys needed to get started!

```bash
# Fetch some articles
terraintel fetch --source rss --country us

# View your brief
terraintel brief
```

Happy monitoring! 🌍📰
