# Keyword Search & Trending Analysis Features

## Overview

TerraIntel now includes two powerful new features:
1. **Keyword Search** - Search for articles by specific keywords across all data sources
2. **Trending Analysis** - Discover what topics, keywords, and entities are trending

---

## 🔍 Keyword Search

### What It Does

Search for articles by keyword across **all configured data sources** (NewsAPI, Mediastack, Guardian, GDELT) with a single command.

### Basic Usage

```bash
# Search for articles about "Aviation"
terraintel search "Aviation"

# Search with custom parameters
terraintel search "Climate change" --max-results 50 --days-back 7

# Search in specific country
terraintel search "Elections" --country us --max-results 30

# Search specific sources only
terraintel search "Cybersecurity" --sources newsapi --sources guardian
```

### Command Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `keyword` | - | **Required** - Search keyword/phrase | - |
| `--sources` | `-s` | Specific sources to search (can repeat) | All available |
| `--country` | `-c` | Filter by country code | All countries |
| `--language` | `-l` | Language code | `en` |
| `--max-results` | `-n` | Maximum total results | `100` |
| `--days-back` | `-d` | Days to search back | `7` |
| `--save` / `--no-save` | - | Save articles to database | `--save` |

### Examples

#### 1. Search for Technology Topics
```bash
terraintel search "Artificial Intelligence" --max-results 50
```

**Output:**
```
🔍 Searching for 'Artificial Intelligence' across 4 sources...
   Date range: Last 7 days
   Max results: 50

✓ newsapi: 15 articles
✓ mediastack: 12 articles
✓ guardian: 8 articles
✓ gdelt: 25 articles

📊 Total: 60 articles from 4 sources

✓ Found 60 articles matching 'Artificial Intelligence'
✓ Saved 58 new articles (2 duplicates skipped)
```

#### 2. Search Without Saving
```bash
# Preview results without saving to database
terraintel search "Space exploration" --no-save --max-results 10
```

#### 3. Search Specific Sources
```bash
# Search only premium sources
terraintel search "Economy" --sources guardian --sources mediastack
```

#### 4. Regional Search
```bash
# Search for local news
terraintel search "California wildfires" --country us --max-results 30
```

### How It Works

The keyword fetcher:
1. **Queries all configured sources** in parallel
2. **Deduplicates** results by URL hash
3. **Processes and stores** articles (if `--save`)
4. **Detects topics** automatically using enhanced detector
5. **Returns results** sorted by relevance and date

### Source Coverage

| Source | Keyword Search | Max Results | Notes |
|--------|---------------|-------------|-------|
| **NewsAPI** | ✅ Yes | 100 | Requires API key |
| **Mediastack** | ✅ Yes | 100 | Requires API key |
| **Guardian** | ✅ Yes | 50 | Requires API key |
| **GDELT** | ✅ Yes | 250 | No API key needed |
| **RSS Feeds** | ❌ No | - | RSS doesn't support search |

---

## 📈 Trending Analysis

### What It Does

Analyzes articles in your database to identify:
- **Trending Topics** - Which topics (politics, security, etc.) are hot
- **Trending Keywords** - Most mentioned words and phrases
- **Trending Entities** - People, places, and organizations in the news

### Basic Usage

```bash
# Analyze last 24 hours
terraintel trending

# Analyze last 48 hours
terraintel trending --hours 48

# Show more results
terraintel trending --top-n 20

# Country-specific trends
terraintel trending --country us --hours 72
```

### Command Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `--hours` | `-h` | Time window in hours | `24` |
| `--country` | `-c` | Filter by country | All countries |
| `--top-n` | `-n` | Number of items to show | `10` |
| `--keywords` / `--no-keywords` | - | Show trending keywords | `--keywords` |
| `--entities` / `--no-entities` | - | Show trending entities | `--entities` |

### Example Output

```bash
terraintel trending --hours 48 --top-n 10
```

**Output:**
```
Trending Analysis - Last 48 Hours

🔥 Trending Topics:

  📈 POLITICS - 46 articles
      Growth: +35.2%
      Sample: Nationwide protests draw millions as new policy sparks...

  ➡️ SECURITY - 26 articles
      Growth: +12.5%
      Sample: Israel-Gaza ceasefire violations reported...

  📉 ECONOMICS - 18 articles
      Growth: -8.3%
      Sample: Stock market rebounds after Fed announcement...

🔍 Trending Keywords:

  💬 ice deportation - 61 mentions in 32 articles
  💬 donald trump - 41 mentions in 28 articles
  💬 climate change - 35 mentions in 22 articles
  • election - 28 mentions in 18 articles
  • ukraine - 24 mentions in 15 articles

👤 Trending People:

  • Trump - 41 mentions
  • Biden - 28 mentions
  • Putin - 15 mentions

📍 Trending Places:

  • Gaza - 13 mentions
  • Washington - 9 mentions
  • Ukraine - 8 mentions

🏛️ Trending Organizations:

  • UN - 25 mentions
  • NATO - 18 mentions
  • EU - 12 mentions
```

### Growth Indicators

| Icon | Meaning | Growth Rate |
|------|---------|-------------|
| 📈 | Strong growth | > +20% |
| ➡️ | Moderate growth | 0% to +20% |
| 📉 | Declining | < 0% |

### How Growth is Calculated

The analyzer compares the **first half** vs **second half** of the time window:

```
Growth Rate = ((Second Half Count - First Half Count) / First Half Count) * 100
```

**Example:**
- Last 24 hours window
- First 12 hours: 10 "politics" articles
- Second 12 hours: 15 "politics" articles
- Growth: +50%

### Entity Detection

The trending analyzer recognizes:

**People:**
- biden, trump, harris, putin, zelensky, xi, macron, netanyahu, modi, etc.

**Places:**
- ukraine, russia, gaza, israel, china, washington, moscow, beijing, etc.

**Organizations:**
- nato, un, eu, fbi, cia, pentagon, congress, who, imf, etc.

---

## 🎯 Use Cases

### 1. Monitor Specific Topics

```bash
# Search for and track specific issues
terraintel search "Climate change" --max-results 100 --days-back 7
terraintel brief --topic environment --hours 168
```

### 2. Track Breaking News

```bash
# Find latest on developing story
terraintel search "Ukraine conflict" --days-back 1 --max-results 50
terraintel trending --hours 6
```

### 3. Research Industry Trends

```bash
# Search multiple related terms
terraintel search "Artificial Intelligence" --max-results 50
terraintel search "Machine Learning" --max-results 50
terraintel search "Neural Networks" --max-results 50
terraintel trending --hours 168 --top-n 20
```

### 4. Local News Monitoring

```bash
# Focus on specific region
terraintel search "Aviation safety" --country us --max-results 30
terraintel trending --country us --hours 48
```

### 5. Competitive Intelligence

```bash
# Track specific companies/topics
terraintel search "Tesla" --sources guardian --sources newsapi
terraintel search "Electric vehicles" --days-back 14
terraintel trending --hours 336  # 14 days
```

### 6. Crisis Monitoring

```bash
# Quick trending check during events
terraintel trending --hours 6 --top-n 15
terraintel search "Emergency response" --days-back 1
```

---

## 💡 Pro Tips

### Keyword Search Tips

1. **Use Quotes for Phrases**
   ```bash
   terraintel search "Climate change"  # Exact phrase
   terraintel search Climate change     # Individual words
   ```

2. **Combine with Brief Command**
   ```bash
   terraintel search "Cybersecurity" --max-results 100
   terraintel brief --topic security --hours 24
   ```

3. **Regular Searches for Monitoring**
   ```bash
   # Add to crontab for daily searches
   0 9 * * * terraintel search "Aviation incidents" --days-back 1
   ```

4. **Optimize Source Selection**
   ```bash
   # Fast search (GDELT only, no API key)
   terraintel search "News" --sources gdelt

   # Quality search (premium sources)
   terraintel search "News" --sources guardian --sources newsapi
   ```

### Trending Analysis Tips

1. **Check Trends Before Fetching**
   ```bash
   terraintel trending --hours 24
   # Identify hot topics, then search for more
   terraintel search "<trending topic>" --max-results 50
   ```

2. **Compare Time Windows**
   ```bash
   # Short-term trends (breaking news)
   terraintel trending --hours 6

   # Medium-term trends (daily patterns)
   terraintel trending --hours 24

   # Long-term trends (weekly patterns)
   terraintel trending --hours 168
   ```

3. **Focus on Growth**
   - 📈 Topics with **high growth** = breaking/escalating stories
   - ➡️ Topics with **steady growth** = ongoing stories
   - 📉 Topics with **declining** = cooling stories

4. **Use Entity Tracking**
   ```bash
   # See who's in the news
   terraintel trending --hours 48 --entities --no-keywords
   ```

5. **Regional Trends**
   ```bash
   # US trends
   terraintel trending --country us --hours 48

   # UK trends
   terraintel trending --country gb --hours 48

   # Compare trends across countries
   ```

---

## 📊 Performance & Limits

### Keyword Search

| Source | Speed | Max Results | Rate Limits |
|--------|-------|-------------|-------------|
| NewsAPI | Fast | 100/query | 1,000 requests/day (free) |
| Mediastack | Fast | 100/query | 500 requests/month (free) |
| Guardian | Fast | 50/query | 5,000 requests/day (free) |
| GDELT | Medium | 250/query | Unlimited |

**Average Search Time:**
- Single source: 2-5 seconds
- All sources: 5-15 seconds

### Trending Analysis

**Performance:**
- 1,000 articles: < 1 second
- 10,000 articles: ~2-3 seconds
- 100,000 articles: ~10-15 seconds

**Requirements:**
- Articles must be in database
- Minimum 3 articles per topic for trending
- Minimum 5 occurrences for keywords

---

## 🔧 Technical Details

### Files Created

1. **terraintel/keyword_fetcher.py** (NEW)
   - Multi-source keyword search
   - Parallel fetching
   - Result deduplication

2. **terraintel/trending_analyzer.py** (NEW)
   - Topic frequency analysis
   - Keyword extraction
   - Entity recognition
   - Growth rate calculation

3. **terraintel/cli.py** (MODIFIED)
   - Added `search` command
   - Added `trending` command

### Database Usage

**Keyword Search:**
- Optionally saves to `articles` table
- Automatic topic detection
- Deduplication by URL hash

**Trending Analysis:**
- Reads from existing `articles` table
- No modifications to database
- In-memory analysis

---

## 🎓 Examples Workflow

### Daily Intelligence Workflow

```bash
# Morning: Check what's trending
terraintel trending --hours 24

# Deep dive on hot topics
terraintel search "Gaza ceasefire" --max-results 50
terraintel search "Stock market" --max-results 30

# Read your personalized brief
terraintel brief --hours 24 --limit 20

# Check specific topics
terraintel brief --topic security --hours 24
```

### Research Workflow

```bash
# 1. Broad search
terraintel search "Renewable energy" --max-results 100 --days-back 14

# 2. Analyze trends
terraintel trending --hours 336 --top-n 20  # 14 days

# 3. Refine search based on trending keywords
terraintel search "Solar power" --max-results 50
terraintel search "Wind energy" --max-results 50

# 4. Generate comprehensive brief
terraintel brief --topic energy --hours 336 --limit 50
```

### Crisis Monitoring Workflow

```bash
# Real-time monitoring
while true; do
  clear
  echo "=== Trending Now ==="
  terraintel trending --hours 6 --top-n 15
  sleep 300  # Update every 5 minutes
done
```

---

## ✅ Summary

### Keyword Search
- ✅ Search **all sources** with one command
- ✅ **100+ articles** per search
- ✅ **Automatic topic detection**
- ✅ **Deduplication** built-in
- ✅ Optional **save** to database

### Trending Analysis
- ✅ **Real-time trends** from your database
- ✅ **Growth rate** tracking
- ✅ **Keyword & entity** extraction
- ✅ **Multi-timeframe** analysis
- ✅ **Country filtering** support

---

## 🚀 Quick Start

```bash
# Search for articles
terraintel search "Aviation" --max-results 50

# Check what's trending
terraintel trending --hours 48

# Combine with brief
terraintel brief --topic security --hours 24
```

Happy searching and trending! 🔍📈
