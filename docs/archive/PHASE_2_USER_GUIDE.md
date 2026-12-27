# Phase 2 User Guide: Alerts & Automation

## Quick Start

### 1. Create Your First Alert

**Keyword Alert** (triggers when specific words appear):
```bash
terraintel alert create keyword "AI News" \
  --keywords "AI,OpenAI,ChatGPT,artificial intelligence" \
  --min-articles 2 \
  --delivery cli
```

**Volume Alert** (triggers on article count):
```bash
terraintel alert create volume "Breaking News" \
  --threshold 20 \
  --time-window 6 \
  --country us \
  --delivery cli
```

**Topic Alert** (triggers on specific topics):
```bash
terraintel alert create topic "Tech News" \
  --topic technology \
  --min-articles 5 \
  --delivery cli
```

### 2. Check Your Alerts

**List all alerts:**
```bash
terraintel alert list
```

**Check if alerts trigger:**
```bash
terraintel alert check
```

**View alert history:**
```bash
terraintel alert history <alert_id>
```

### 3. Start Daemon Mode

**Start daemon in background:**
```bash
terraintel daemon start --check-interval 5 --fetch-interval 60
```

**Check if daemon is running:**
```bash
terraintel daemon status
```

**View daemon logs:**
```bash
terraintel daemon logs --follow
```

**Stop daemon:**
```bash
terraintel daemon stop
```

---

## Alert Types

### 1. Keyword Alerts
Triggers when articles contain specific keywords.

**Example:**
```bash
terraintel alert create keyword "Climate Change" \
  --keywords "climate,global warming,greenhouse,carbon" \
  --min-articles 3 \
  --time-window 24
```

**Parameters:**
- `--keywords`: Comma-separated list (searches title, description, content)
- `--min-articles`: Minimum matching articles to trigger
- `--time-window`: Look back X hours (default: 24)
- `--country`: Filter by country code (optional)

### 2. Entity Alerts
Triggers when specific entities (people, organizations) are mentioned.

**Example:**
```bash
terraintel alert create entity "Elon Musk Watch" \
  --entity "Elon Musk" \
  --min-articles 2
```

**Requires:** Phase 1.1 (Entity Tracking) must be enabled during fetch.

### 3. Topic Alerts
Triggers when articles about specific topics are found.

**Example:**
```bash
terraintel alert create topic "Politics" \
  --topic politics \
  --min-articles 5 \
  --time-window 12
```

**Available topics:** politics, technology, business, health, science, sports, entertainment

### 4. Volume Alerts
Triggers when article volume exceeds a threshold.

**Example:**
```bash
terraintel alert create volume "High Volume" \
  --threshold 50 \
  --time-window 24 \
  --country us
```

**Use cases:**
- Detect breaking news (sudden spike in articles)
- Monitor specific countries
- Track overall news activity

### 5. Sentiment Alerts
Triggers on sentiment changes for entities or topics.

**Example:**
```bash
terraintel alert create sentiment "Negative Climate News" \
  --topic "climate change" \
  --sentiment negative \
  --min-articles 3
```

**Requires:** Phase 1.2 (Sentiment Analysis) must be enabled during fetch.

**Sentiment types:** positive, negative, neutral

---

## Delivery Methods

### CLI (Terminal)
Default method - shows notifications in terminal.

```bash
--delivery cli
```

### Email
Send email notifications (requires SMTP configuration).

```bash
--delivery email \
--config '{"email": "your@email.com", "smtp_server": "smtp.gmail.com", "smtp_port": 587}'
```

### Webhook
POST to any HTTP endpoint.

```bash
--delivery webhook \
--config '{"url": "https://your-app.com/webhook", "secret": "your-secret"}'
```

### Slack
Send to Slack channel.

```bash
--delivery slack \
--config '{"webhook_url": "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"}'
```

### Discord
Send to Discord channel.

```bash
--delivery discord \
--config '{"webhook_url": "https://discord.com/api/webhooks/YOUR/WEBHOOK"}'
```

---

## Alert Management

### Enable/Disable Alerts

**Disable temporarily:**
```bash
terraintel alert disable <alert_id>
```

**Re-enable:**
```bash
terraintel alert enable <alert_id>
```

### Test an Alert
Test without waiting for new articles:

```bash
terraintel alert test <alert_id>
```

### Delete an Alert
Permanently remove:

```bash
terraintel alert delete <alert_id>
```

### View Trigger History

```bash
# Last 10 triggers
terraintel alert history <alert_id>

# Last 20 triggers
terraintel alert history <alert_id> --limit 20
```

---

## Daemon Mode

### What is Daemon Mode?
Daemon mode runs TerraIntel in the background, automatically:
1. Fetching new articles at regular intervals
2. Checking alerts when new articles arrive
3. Sending notifications when alerts trigger

### Starting the Daemon

**Basic start:**
```bash
terraintel daemon start
```

**Custom intervals:**
```bash
terraintel daemon start \
  --check-interval 5 \
  --fetch-interval 30
```

Parameters:
- `--check-interval`: Minutes between alert checks (default: 5)
- `--fetch-interval`: Minutes between article fetches (default: 60)

**Foreground mode** (for testing):
```bash
terraintel daemon start --foreground
```

### Monitoring the Daemon

**Check status:**
```bash
terraintel daemon status
```

Output:
```
Status: ✅ Running
PID: 12345
Check interval: 5 minutes
Fetch interval: 60 minutes
```

**View logs:**
```bash
# Last 50 lines
terraintel daemon logs

# Follow in real-time
terraintel daemon logs --follow

# Last 100 lines
terraintel daemon logs --lines 100
```

### Stopping the Daemon

```bash
terraintel daemon stop
```

### Restarting the Daemon

```bash
terraintel daemon restart
```

---

## Typical Workflows

### Workflow 1: Manual Monitoring
For when you want to manually fetch and check alerts.

```bash
# 1. Fetch articles
terraintel fetch --country us --source gdelt

# 2. Check if any alerts triggered
terraintel alert check

# 3. View specific alert history
terraintel alert history 1
```

### Workflow 2: Automated Monitoring
Set it up once and let it run in the background.

```bash
# 1. Create alerts
terraintel alert create keyword "Breaking News" \
  --keywords "breaking,urgent,developing" \
  --min-articles 3 \
  --delivery cli

# 2. Start daemon
terraintel daemon start --check-interval 5 --fetch-interval 30

# 3. Monitor occasionally
terraintel daemon status
terraintel daemon logs
```

### Workflow 3: Alert Testing
Test alerts before deploying.

```bash
# 1. Create test alert
terraintel alert create keyword "Test" \
  --keywords "test" \
  --min-articles 1

# 2. Fetch some articles
terraintel fetch --country us

# 3. Test the alert
terraintel alert test 1

# 4. Delete if not needed
terraintel alert delete 1
```

---

## Configuration Examples

### Example 1: Monitoring Multiple Topics

```bash
# Create multiple topic alerts
terraintel alert create topic "Politics" --topic politics --min-articles 5
terraintel alert create topic "Tech" --topic technology --min-articles 3
terraintel alert create topic "Business" --topic business --min-articles 5

# Start daemon to monitor all
terraintel daemon start
```

### Example 2: Keyword Monitoring for Research

```bash
# Monitor specific companies
terraintel alert create keyword "Apple Inc" --keywords "Apple,iPhone,iPad,Mac"
terraintel alert create keyword "Microsoft" --keywords "Microsoft,Windows,Azure,Xbox"
terraintel alert create keyword "Google" --keywords "Google,Android,Chrome,Alphabet"

# Check manually after each fetch
terraintel fetch --country us
terraintel alert check
```

### Example 3: Breaking News Detection

```bash
# High volume = breaking news
terraintel alert create volume "Breaking News Detector" \
  --threshold 30 \
  --time-window 3 \
  --delivery cli

# Urgent keywords
terraintel alert create keyword "Urgent News" \
  --keywords "breaking,urgent,developing,alert" \
  --min-articles 5

# Start daemon with frequent checks
terraintel daemon start --check-interval 2 --fetch-interval 15
```

---

## Troubleshooting

### Alerts Not Triggering

**Check alert conditions:**
```bash
terraintel alert list
```

**Test manually:**
```bash
terraintel alert test <alert_id>
```

**Check if articles match:**
```bash
# Search for your keywords
terraintel search "your keyword"
```

### Daemon Not Starting

**Check if already running:**
```bash
terraintel daemon status
```

**Check logs:**
```bash
terraintel daemon logs
```

**Stop and restart:**
```bash
terraintel daemon stop
terraintel daemon start --foreground  # Test in foreground first
```

### Too Many Alerts

**Adjust thresholds:**
```bash
# Increase min-articles or threshold
terraintel alert disable <alert_id>
# Create new alert with higher threshold
```

**Disable noisy alerts:**
```bash
terraintel alert disable <alert_id>
```

---

## Best Practices

### 1. Start with Conservative Thresholds
Don't set thresholds too low or you'll get flooded with notifications.

**Good:**
```bash
--min-articles 5 --time-window 24
```

**Too sensitive:**
```bash
--min-articles 1 --time-window 168
```

### 2. Use Specific Keywords
Broad keywords trigger too often.

**Good:**
```bash
--keywords "OpenAI GPT-4,ChatGPT release,Claude AI"
```

**Too broad:**
```bash
--keywords "AI,technology,news"
```

### 3. Test Before Automating
Always test alerts manually before starting daemon mode.

```bash
# Create alert
terraintel alert create keyword "Test" --keywords "your keywords"

# Fetch articles
terraintel fetch --country us

# Test alert
terraintel alert test 1

# If good, start daemon
terraintel daemon start
```

### 4. Monitor Daemon Logs
Check logs periodically to ensure everything is working.

```bash
terraintel daemon logs --lines 100
```

### 5. Use Specific Delivery for Important Alerts
- CLI: Testing and development
- Email: Important alerts you want to review later
- Slack/Discord: Team notifications
- Webhook: Integration with other systems

---

## Advanced Tips

### Combining Filters
Layer multiple filters for precision:

```bash
terraintel alert create keyword "US Tech Policy" \
  --keywords "regulation,policy,antitrust,privacy" \
  --min-articles 3 \
  --country us \
  --time-window 12
```

### Alert Naming Convention
Use descriptive names for easy management:

```bash
# Good names
"US Politics - Breaking"
"Tech Industry - Daily"
"Climate - High Volume"

# Bad names
"Alert 1"
"Test"
"asdf"
```

### Regular Alert Review
Review and cleanup alerts monthly:

```bash
# List all alerts
terraintel alert list

# Check trigger counts
# Delete alerts that never trigger or trigger too often
terraintel alert delete <unused_alert_id>
```

---

## Summary

**Phase 2 gives you:**
- ✅ 5 types of intelligent alerts
- ✅ 5 delivery methods
- ✅ Background daemon mode
- ✅ Automated monitoring
- ✅ Alert history and analytics

**Next steps:**
1. Create a few alerts for topics you care about
2. Test them with `terraintel alert check`
3. Start daemon mode for automation
4. Monitor logs occasionally

**Need help?**
```bash
terraintel alert --help
terraintel daemon --help
```

Enjoy your automated intelligence monitoring! 🎯
