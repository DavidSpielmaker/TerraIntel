# TerraIntel

A personal news intelligence brief. TerraIntel reads dozens of RSS feeds (which ones depends on your countries and topics) and up to four news APIs, groups articles about the same event into stories, ranks them, and shows you what matters: in the terminal, in a local dashboard, and as a Markdown file each day.

With an Anthropic API key, Claude also translates, summarizes and rates every article, and writes up the main stories. Without one, everything still works with plainer summaries and rougher topics.

## Install

Needs Python 3.11 or newer.

```bash
./install.sh
```

This puts the program and all its data in `~/Library/Application Support/TerraIntel` and adds a `terraintel` command. It has to live outside `~/Documents`, because macOS does not let scheduled jobs read that folder. Run it again after changing the code.

To bring over articles, watchlist and keys from an earlier version (the originals are only read):

```bash
terraintel import /path/to/old/TerraIntel
```

## Use

| Command | What it does |
|---|---|
| `terraintel run` | Fetch news, group it into stories, make a brief |
| `terraintel brief` | Show the top stories (`--hours`, `--topic`, `--country`) |
| `terraintel move`, `together`, `apart` | Correct a grouping (see below) |
| `terraintel story 123` | Show one story and all its coverage |
| `terraintel web --open` | Open the dashboard at http://127.0.0.1:5050 |
| `terraintel schedule on` | Run every day, at 07:00 unless you change `schedule_times` |
| `terraintel status` | Show the last run, its problems, and the schedule |
| `terraintel settings` | Show settings; change one with `settings set NAME VALUE` |
| `terraintel key anthropic` | Save an API key |
| `terraintel watch` | Follow people, places and subjects |
| `terraintel alert` | Get notified about keywords, names, topics or volume |
| `terraintel export -f xlsx -o news.xlsx --days 7` | Save as Markdown, JSON, CSV, Excel or PDF |
| `terraintel analyze` | Have Claude read stored articles it has not read yet |

Add `--help` to any of them for details.

PDF export needs `brew install pango` and `"$HOME/Library/Application Support/TerraIntel/app/bin/pip" install weasyprint`.

## When a grouping is wrong

Every correction is saved, and later runs keep it. Most can be undone right after with the Undo button, or later under **Your corrections** on the story's page.

| What is wrong | In the dashboard | In the terminal |
|---|---|---|
| An article is in the wrong story | On the story's page choose **Change grouping**, tick the articles, **Move ticked articles**. Or open the article and choose **Wrong story?** | `terraintel move ARTICLE --to STORY`, or `--own` for a new story |
| Two stories are the same event | **Change grouping**, then **Merge with another story** | `terraintel move` with all its articles |
| A story does not belong in a shared entry | The **×** next to it | `terraintel apart STORY` |
| Two stories should share an entry | **Change grouping**, then **Share an entry with** | `terraintel together STORY OTHER` |

You cannot change a grouping during a run, which takes about a minute. The Markdown file of an earlier brief is not changed.

## How a run works

1. **Fetch.** Every source returns the same kind of record. A source that fails is reported and the rest carry on.
2. **Read.** New articles get their full text from the page. Outlets that refuse are left alone after three tries.
3. **Analyze.** Claude returns a structured record per article: English headline and summary, topics, place, names, tone, and a 1–10 significance rating.
4. **Group.** Articles are compared by their distinctive words. Clear matches become one story; Claude settles the close calls, and has to give the same answer twice.
5. **Brief.** Stories are ranked by significance, number of outlets, your topics, and age. Claude then finds the ones that belong to one situation, such as an election result and the protests over it, and they share a single entry with each development listed under it. It is asked three times and most answers decide; close calls stay as the last brief had them. Without Claude, or when you filter by topic or country, every story is listed on its own. What you corrected yourself always wins.
6. **Alert.** Each alert reports an article once. Scheduled runs end in one notification.

Every run is recorded with its problems, so a silent failure shows up in `terraintel status` and in the dashboard.

## Cost

The default model is Claude Haiku 5.5. A real run on 26 December 2026 read 511 articles and wrote up the main stories for $0.17, or about $0.35 per 1,000 articles. At 500–800 articles a day that comes to roughly $5–10 a month. The cost of each run is shown when it ends. `ai_max_articles` caps how many articles one run sends.

## Privacy and safety

The dashboard answers only on your own computer and has no password, so avoid `--host`. Article text is sent to Anthropic when Claude is on. Keys are kept in `.env` in the data folder, readable only by you.

## Develop

```bash
uv venv && uv pip install -e '.[dev]'
TERRAINTEL_HOME=/tmp/terraintel-dev .venv/bin/terraintel run
.venv/bin/pytest
```

| Path | Purpose |
|---|---|
| `terraintel/pipeline.py` | One run, start to finish |
| `terraintel/sources/`, `data/feeds.json` | Where articles come from |
| `terraintel/extract.py` | Article text from web pages |
| `terraintel/analyze.py`, `ai.py` | What Claude is asked, and how |
| `terraintel/stories.py` | Grouping and write-ups |
| `terraintel/links.py`, `regroup.py` | Your corrections to the grouping |
| `terraintel/brief.py`, `alerts.py`, `watch.py` | What you see |
| `terraintel/webapp.py`, `templates/`, `static/` | The dashboard |
| `terraintel/scheduler.py` | The launchd job |

Documents about the earlier version are in `docs/archive`.
