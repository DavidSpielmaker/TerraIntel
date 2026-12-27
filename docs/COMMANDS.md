# Commands and controls

Once the daily run is on (`terraintel schedule on`), nothing here is required day to day. All commands work from any folder. Add `--help` to any of them for its options. To run TerraIntel on a Raspberry Pi or a server, see [HOSTING.md](HOSTING.md).

`STORY` and `ARTICLE` stand for numbers. `terraintel brief` shows story numbers, and `terraintel story` shows article numbers.

## Every day

| To do this | Run |
|---|---|
| Read today's brief | `terraintel brief` |
| Open the dashboard at http://127.0.0.1:5050 (Ctrl-C stops it) | `terraintel web --open` |
| Keep the dashboard on all the time (Linux only), or turn that off | `terraintel web --background`, `terraintel web --stop` |
| Fetch news now | `terraintel run` |
| See the last run, its problems and the schedule | `terraintel status` |

## Look closer

| To do this | Run |
|---|---|
| See one story and its articles | `terraintel story 123` |
| Look back further, or show more or fewer stories | `terraintel brief --hours 72 --limit 30` |
| See only one topic | `terraintel brief --topic energy` |
| See only stories set in one country | `terraintel brief --country fi` |
| Search every stored article | `terraintel search "grid outage" --days 7` |
| Export articles | `terraintel export -f xlsx -o news.xlsx --days 7` |

Export formats are `markdown`, `json`, `csv`, `xlsx` and `pdf`. `--topic`, `--country`, `--source` and `--hours` narrow what is exported, and `--include-content` adds the full text. PDF needs two extra installs:

```bash
brew install pango
"$HOME/Library/Application Support/TerraIntel/app/bin/pip" install weasyprint
```

## Choose your topics

| To do this | In the dashboard | In the terminal |
|---|---|---|
| Rank topics higher | **Change topics** at the top of the Stories page, then **Priority** | `terraintel settings set topics politics,security,energy` |
| Leave topics out | **Change topics**, then **Hide** | `terraintel settings set excluded_topics sports,entertainment` |

The dashboard saves each choice at once and ranks the stories again. In the terminal, the list you give replaces the old one. Stories with a priority topic have an orange label. A hidden topic still shows its stories when you pick it in the topic menu above the stories.

## Dashboard controls

- **Day** and **Night**, at the top right, switch the theme. The browser remembers your choice, and night is the default.
- **Fetch news**, on the Stories and Settings pages, starts a run. The panel next to it shows the last run and when the next one is due.
- Under **More stories**, choose a headline to open its summary in place.

## Correct a grouping

Every correction is saved, and later runs keep it.

| What is wrong | In the dashboard | In the terminal |
|---|---|---|
| An article is in the wrong story | On the story's page choose **Change grouping**, tick the articles, then **Move ticked articles**. Or open the article and choose **Wrong story?** | `terraintel move ARTICLE --to STORY`, or `terraintel move ARTICLE --own` for a new story |
| Two stories are the same event | **Change grouping**, then **Merge with another story** | `terraintel move` with all of one story's articles |
| A story does not belong in a shared entry | The **×** next to it | `terraintel apart STORY` |
| Two stories should share an entry | **Change grouping**, then **Share an entry with** | `terraintel together STORY STORY` |

- In the dashboard, **Undo** appears right after each change. Later, **Your corrections** on the story's page lists them, and **Forget this** drops one.
- You cannot change a grouping during a run, which takes about a minute.
- The Markdown file of an earlier brief is not changed.

## Follow and get alerts

| To do this | Run |
|---|---|
| Follow a person, place or subject | `terraintel watch add "Port of Rotterdam"` |
| Follow it under other names too | `terraintel watch add "European Union" "EU" "Brussels"` |
| See the watchlist, with the numbers used to remove items | `terraintel watch` |
| Stop following something | `terraintel watch remove ITEM` |
| Get an alert for keywords | `terraintel alert add keyword "Chip news" "semiconductor"` |
| Get an alert when a topic is busy | `terraintel alert add topic "Energy" energy --min 10` |
| See alerts, with their numbers | `terraintel alert` |
| See when alerts fired | `terraintel alert history` |
| Switch an alert off or on | `terraintel alert toggle ALERT` |
| Delete an alert | `terraintel alert remove ALERT` |

Alerts can watch a `keyword`, `entity`, `topic`, `volume` or `sentiment`. They arrive as desktop notifications unless you choose another way with `--via`.

## Settings and keys

| To do this | Run |
|---|---|
| See every setting and what it does | `terraintel settings` |
| Change one | `terraintel settings set brief_stories 20` |
| Leave out an outlet, wherever its articles come from | `terraintel settings set excluded_outlets example.com` |
| Save or replace an API key (you are asked for it, and it is not shown) | `terraintel key anthropic` |
| Turn the daily run on or off | `terraintel schedule on`, `terraintel schedule off` |

The keys are `anthropic`, `guardian`, `newsapi`, `newsdata` and `mediastack`. All of them are optional.

## Now and then

| To do this | Run |
|---|---|
| Have Claude read stored articles it has not read yet | `terraintel analyze --limit 500` |
| Save a copy of everything but your keys (`--keys` adds them) | `terraintel backup FOLDER` |
| Read in a backup or an earlier version (it is only read) | `terraintel import FOLDER` |
| Apply changes to the code, from the source folder | `./install.sh` |
