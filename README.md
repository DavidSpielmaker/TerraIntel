# TerraIntel

A personal news brief that runs on your own Mac, Raspberry Pi or Linux server. Each morning it reads dozens of RSS feeds and up to four news APIs, groups reports of the same event into one story, ranks the stories, and gives you a single page to read: in the terminal, in a local dashboard, and as a Markdown file.

![The TerraIntel dashboard at night, with your priority topics, the top story and an overview of the day](docs/images/dashboard.png)

- **One story, many outlets.** Twenty reports of one event become a single entry with a summary, why it matters, and links to every outlet.
- **Shows where outlets disagree.** When two reports contradict each other on a fact, such as a death toll, the story says who reports what.
- **Keeps situations together.** Separate developments in one situation share an entry, with each development listed under it.
- **Correctable.** If a grouping is wrong, move the article. Every later run respects it.
- **Cheap to run.** Claude Haiku reads and writes for about $0.35 per 1,000 articles.
- **Yours.** Articles, keys and settings stay in a folder on your computer. There is no account to create.

Claude is optional. Without an Anthropic API key everything still works, with plainer summaries and rougher topics.

## Quick start

You need macOS or Linux, and Python 3.11 or newer.

```bash
git clone https://github.com/DavidSpielmaker/TerraIntel.git
cd TerraIntel
./install.sh
```

Then, if you want Claude's summaries, save a key from the [Claude Console](https://platform.claude.com/). You are asked for it, and it is not shown:

```bash
terraintel key anthropic
```

Fetch the news, then read it:

```bash
terraintel run
terraintel web --open
```

To get a brief every morning at 07:00:

```bash
terraintel schedule on
```

**[All commands and dashboard controls](docs/COMMANDS.md)**

**[Run it on a Raspberry Pi or a small server](docs/HOSTING.md)**, so a sleeping laptop never misses a morning.

The dashboard has a day and a night theme. **Change topics**, at the top of its first page, sets which topics rank higher and which stay out.

The program and its data are installed to `~/Library/Application Support/TerraIntel`, because macOS does not let scheduled jobs read `~/Documents`. On Linux the folder is `~/.local/share/terraintel`. Run `./install.sh` again after changing the code.

## How a run works

```mermaid
flowchart LR
    A[RSS feeds and<br>news APIs] --> B[Store new<br>articles]
    B --> C[Claude reads<br>each one]
    C --> D[Group into<br>stories]
    D --> E[Write up<br>and rank]
    E --> F[Brief, dashboard<br>and alerts]
    G[Your corrections] --> D
    G --> E
```

1. **Fetch.** Every source returns the same kind of record. A source that fails is reported and the rest carry on.
2. **Read.** New articles get their full text from the page. Outlets that refuse are left alone after three tries.
3. **Analyze.** Claude returns a structured record for each article: English headline and summary, topics, place, names, tone, and a significance rating from 1 to 10.
4. **Group.** Articles are compared by their distinctive words. Clear matches become one story, and Claude settles the close calls.
5. **Brief.** Stories are ranked by significance, number of outlets, your topics, and age. Claude finds the ones that belong to one situation, and they share an entry.
6. **Alert.** Each alert reports an article once. Scheduled runs end in one notification.

Every run is recorded with its problems, so a silent failure shows up in `terraintel status` and in the dashboard.

## Design notes

**A model's answer to a hard question varies, so the design does not depend on a single one.** On real news, asking the same close question twice sometimes gave two answers, and a wrong merge once hid a major story inside another. So:

- Two stories merge on Claude's word only if it says yes twice, with the pair shown in both orders. A wrong merge hides a story, while a wrong split only repeats one, so doubt means "keep apart".
- Which stories share an entry is decided by most of three answers. Close calls stay as the previous brief had them, so entries rarely flicker from day to day.
- Whatever the reader corrected overrules all of it.

**Cheap work first.** Word statistics (TF-IDF) settle the clear cases for free, and only close calls go to the model.

**Failures are visible.** A source, page or API that fails is recorded and shown, and the run carries on with what it has. Upgrades back up the database first and only ever add to it.

**The dashboard assumes hostile text.** Headlines come from the open web, so pages insert them only as text, under a strict content security policy. It answers only on your own computer, and only its own pages can change anything.

## Cost

The default model is Claude Haiku 5.5. A real run on 26 December 2026 read 511 articles and wrote up the main stories for $0.17. At 500–800 articles a day that comes to roughly $5–10 a month. Each run shows its cost when it ends, and `ai_max_articles` caps how many articles one run sends.

## Privacy

Article text is sent to Anthropic when Claude is on. Beyond that, TerraIntel only contacts the news sites and APIs it reads, and wherever you choose to send alerts. The dashboard loads its fonts from Google, and the chart on a watchlist item's page loads Chart.js from jsDelivr. Keys are kept in `.env` in the data folder, readable only by you. The dashboard has no password, so avoid `--host`. [Private ways to reach it](docs/HOSTING.md#5-read-it-from-your-other-devices) from other devices are in the hosting guide.

## Develop

```bash
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest
TERRAINTEL_HOME=/tmp/terraintel-dev .venv/bin/terraintel run
```

The tests use no network and no keys. `TERRAINTEL_HOME` keeps a development copy away from your real data.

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
| `terraintel/scheduler.py`, `systemd.py` | Background jobs on macOS and Linux |
