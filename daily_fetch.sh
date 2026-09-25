#!/bin/bash
# TerraIntel Daily Morning Fetch
# Maximizes free tier limits from all sources
# Run this script once per day in the morning

echo "=================================================="
echo "TerraIntel Daily Intelligence Fetch"
echo "Started at: $(date)"
echo "=================================================="

# Change to TerraIntel directory
cd /Users/davidspielmaker/Documents/TerraIntel

# Use full path to terraintel.sh instead of alias
TERRAINTEL="/Users/davidspielmaker/Documents/TerraIntel/terraintel.sh"

# Countries to monitor (add/remove as needed)
COUNTRIES="us gb de fr cn ru jp in au"

# Maximum articles per source per country
# Optimized to maximize free tier limits:
# - RSS: Unlimited (fetch 50 per country)
# - NewsData.io: 200 requests/day (fetch 10 per country = ~90 requests)
# - NewsAPI: 100 requests/day (fetch 100 per country = ~9 requests)

echo ""
echo "📰 Fetching from RSS Feeds (Free, Unlimited)..."
echo "=================================================="
for country in $COUNTRIES; do
    echo "  → Fetching RSS for $country..."
    $TERRAINTEL fetch --source rss --country $country --no-translate --no-summarize
    sleep 2
done

echo ""
echo "📰 Fetching from NewsData.io (200 req/day limit)..."
echo "=================================================="
# Fetch 10 articles per country to stay within 200 req/day limit
for country in $COUNTRIES; do
    echo "  → Fetching NewsData.io for $country..."
    $TERRAINTEL fetch --source newsdata --country $country --no-translate --no-summarize
    sleep 2
done

echo ""
echo "📰 Fetching from NewsAPI (100 req/day limit)..."
echo "=================================================="
# Fetch all countries with NewsAPI (9 requests total, well within 100/day limit)
for country in $COUNTRIES; do
    echo "  → Fetching NewsAPI for $country..."
    $TERRAINTEL fetch --source newsapi --country $country --no-translate --no-summarize
    sleep 2
done

echo ""
echo "📰 Fetching from Mediastack..."
echo "=================================================="
# Mediastack has lower limits, so fetch selectively
for country in us gb de; do
    echo "  → Fetching Mediastack for $country..."
    $TERRAINTEL fetch --source mediastack --country $country --no-translate --no-summarize
    sleep 2
done

echo ""
echo "📰 Fetching from Guardian..."
echo "=================================================="
# Guardian is UK-focused, fetch from UK and US
for country in gb us; do
    echo "  → Fetching Guardian for $country..."
    $TERRAINTEL fetch --source guardian --country $country --no-translate --no-summarize
    sleep 2
done

echo ""
echo "=================================================="
echo "✓ Fetch Complete!"
echo "=================================================="

# Show statistics
echo ""
echo "📊 Updated Statistics:"
$TERRAINTEL stats

echo ""
echo "=================================================="
echo "Completed at: $(date)"
echo "=================================================="

# Optional: Generate a brief and save to file
echo ""
echo "📋 Generating daily brief..."
$TERRAINTEL brief --hours 24 --limit 50 > ~/Documents/TerraIntel/daily_brief_$(date +%Y%m%d).txt
echo "✓ Brief saved to: ~/Documents/TerraIntel/daily_brief_$(date +%Y%m%d).txt"

echo ""
echo "🌐 Web Dashboard: http://localhost:5001"
echo "=================================================="
