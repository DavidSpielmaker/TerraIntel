"""The terraintel command."""

import json
import logging
import logging.handlers
import os
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import click
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from sqlalchemy import func, or_

from . import __version__, paths, scheduler, systemd
from .database import Alert, AlertTrigger, Article, Database, Run, Story, WatchItem, WatchMatch
from .settings import API_KEYS, FIELDS, SettingError, Settings, api_key, save_api_key
from .textutil import utcnow

console = Console()


def _database() -> Database:
    paths.ensure_home()
    database = Database()
    backup = database.prepare()
    if backup:
        console.print(f"[dim]Upgraded the database; the previous version is kept at {escape(str(backup))}[/dim]")
    return database


def _log_to_file(verbose: bool) -> None:
    handler = logging.handlers.RotatingFileHandler(paths.log_dir() / "terraintel.log", maxBytes=2_000_000,
                                                   backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    # These log request URLs, and some news APIs take the key in the URL.
    for noisy in ("urllib3", "httpx", "httpcore", "anthropic", "trafilatura", "htmldate"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _fail(message: str) -> None:
    console.print(f"[red]{escape(message)}[/red]", soft_wrap=True)  # so that a command in it can be copied whole
    sys.exit(1)


def _local(when) -> str:
    return when.replace(tzinfo=timezone.utc).astimezone().strftime("%d %b %H:%M") if when else "never"


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__)
def cli():
    """TerraIntel: news from many sources, grouped into stories and briefed."""


# --- Running and reading ---


@cli.command()
@click.option("--trigger", type=click.Choice(["manual", "scheduled", "web"]), default="manual", hidden=True)
@click.option("--verbose", "-v", is_flag=True, help="Write more detail to the log")
def run(trigger, verbose):
    """Fetch news, group it into stories, and make a brief."""
    from .pipeline import AlreadyRunning
    from .pipeline import run as run_pipeline
    database = _database()
    _log_to_file(verbose)
    try:
        summary = run_pipeline(database, trigger, lambda text: console.print(escape(text), style="cyan"))
    except AlreadyRunning as error:
        _fail(f"Not started: {error}")
    color = {"ok": "green", "partial": "yellow", "failed": "red"}[summary["status"]]
    console.print(f"\n[{color}]{summary['new_articles']} new articles, {summary['stories']} stories updated "
                  f"in {summary['seconds']}s[/{color}]")
    for problem in summary["problems"]:
        console.print(f"  [yellow]•[/yellow] {escape(problem)}")
    cost = summary["details"].get("claude", {}).get("cost_usd")
    if cost:
        console.print(f"[dim]Claude cost about ${cost:.2f}[/dim]")
    if summary["status"] == "failed":
        sys.exit(1)
    console.print("\nRead it with [bold]terraintel brief[/bold] or [bold]terraintel web[/bold]")


def _print_story(story, number=None) -> None:
    label = f"{number}. " if number else ""
    console.print(f"\n[bold]{label}{escape(story.headline)}[/bold]")
    if story.summary:
        console.print(escape(story.summary))
    if story.why_it_matters:
        console.print(f"[bold cyan]Why it matters:[/bold cyan] {escape(story.why_it_matters)}")
    if story.coverage_note:
        console.print(f"[bold cyan]How coverage differs:[/bold cyan] {escape(story.coverage_note)}")
    outlets = "1 outlet" if story.source_count == 1 else f"{story.source_count} outlets"
    parts = getattr(story, "stories", [story])
    label = f" · story {parts[0].id}" if len(parts) == 1 else ""
    for part in parts if len(parts) > 1 else []:
        console.print(f"  • {escape(part.headline)} [dim](story {part.id})[/dim]")
    console.print(f"[dim]{story.category} · {outlets} · {_local(story.last_published)}{label}[/dim]")


@cli.command()
@click.option("--hours", type=click.IntRange(1, 720), help="How far back to look")
@click.option("--limit", "-n", type=click.IntRange(1, 100), help="How many stories")
@click.option("--topic", "-t", help="Only this topic")
@click.option("--country", "-c", help="Only stories set in this country (two-letter code)")
def brief(hours, limit, topic, country):
    """Show the most important recent stories."""
    from .brief import top_entries
    from .database import Brief
    with _database().scope() as session:
        settings = Settings(session)
        stories = top_entries(session, settings, hours, limit, topic, country.lower() if country else None)
        if not stories:
            console.print("No stories in this period. Fetch some with [bold]terraintel run[/bold].")
            return
        latest = session.query(Brief).order_by(Brief.id.desc()).first()
        if latest and latest.overview and not (hours or topic or country):
            console.print(f"\n{escape(latest.overview)}")
        for number, story in enumerate(stories, 1):
            _print_story(story, number)


@cli.command()
@click.argument("story_id", type=int)
def story(story_id):
    """Show one story and every article in it."""
    with _database().scope() as session:
        found = session.get(Story, story_id)
        if not found:
            _fail(f"There is no story {story_id}")
        _print_story(found)
        console.print()
        for article in found.articles:
            console.print(f"  {_local(article.published_at)}  [cyan]{escape(article.source_name or '')}[/cyan]  "
                          f"{escape(article.headline)}\n    [dim]article {article.id} · {escape(article.url)}[/dim]")
        console.print("\n[dim]In the wrong story? terraintel move ARTICLE --to STORY, or --own[/dim]")


def _correct(change) -> None:
    """Make one correction, then bring the texts up to date."""
    from . import regroup
    from .ai import Claude
    from .pipeline import AlreadyRunning, exclusive
    with _database().scope() as session:
        try:
            with exclusive():
                result = change(regroup, session)
        except AlreadyRunning:
            _fail("A run is in progress. Try again in a minute.")
        except regroup.Refused as error:
            _fail(str(error))
        with console.status("Rewriting the summaries"):
            problems = regroup.rewrite(session, Claude.from_settings(Settings(session)), result["rewrite"])
        for number in dict.fromkeys(result["rewrite"]):
            found = session.get(Story, number)
            if found:
                size = "1 article" if found.article_count == 1 else f"{found.article_count} articles"
                console.print(f"Story {number}: {escape(found.headline)} [dim]({size})[/dim]")
        for problem in problems:
            console.print(f"[yellow]{escape(problem)}[/yellow]")


@cli.command()
@click.argument("article_ids", type=int, nargs=-1, required=True)
@click.option("--to", "story_id", type=int, help="The story they belong to")
@click.option("--own", is_flag=True, help="Make them a story of their own")
def move(article_ids, story_id, own):
    """Move articles that are in the wrong story. Later runs keep the change."""
    if own == (story_id is not None):
        raise click.UsageError("Say where they go: --to STORY or --own")
    _correct(lambda regroup, session: regroup.move_articles(session, article_ids, story_id))


@cli.command()
@click.argument("story_id", type=int)
@click.argument("other_id", type=int)
def together(story_id, other_id):
    """Show two stories as one entry in the brief from now on."""
    _correct(lambda regroup, session: regroup.share_entry(session, story_id, other_id))


@cli.command()
@click.argument("story_id", type=int)
def apart(story_id):
    """Take a story out of the entry it shares, from now on."""
    _correct(lambda regroup, session: regroup.leave_entry(session, story_id))


@cli.command()
@click.argument("text")
@click.option("--days", type=int, help="Only the last N days")
@click.option("--limit", "-n", default=20, show_default=True)
def search(text, days, limit):
    """Find articles by words in the headline or description."""
    with _database().scope() as session:
        query = session.query(Article).filter(or_(Article.title.icontains(text, autoescape=True),
                                                  Article.description.icontains(text, autoescape=True)))
        if days:
            query = query.filter(Article.published_at >= utcnow() - timedelta(days=days))
        total = query.count()
        for article in query.order_by(Article.published_at.desc()).limit(limit):
            console.print(f"{_local(article.published_at)}  [cyan]{escape(article.source_name or '')}[/cyan]  "
                          f"{escape(article.headline)}\n  [dim]{escape(article.url)}[/dim]")
        console.print(f"\n{total} found" + (f", newest {limit} shown" if total > limit else ""))


@cli.command()
def status():
    """Show the last run, the schedule, and anything that needs attention."""
    from .pipeline import is_running
    with _database().scope() as session:
        console.print(f"Data folder   {escape(str(paths.home()))}")
        console.print(f"Articles      {session.query(func.count(Article.id)).scalar():,}")
        console.print(f"Stories       {session.query(func.count(Story.id)).scalar():,}")
        job = scheduler.status()
        if job["loaded"]:
            console.print(f"Schedule      every day at {', '.join(job['times'])} {job['zone']}")
        else:
            console.print("Schedule      [yellow]off[/yellow] (turn on with: terraintel schedule on)")
        if job["old_job"]:
            console.print("              [yellow]the old, broken daily job is still installed[/yellow]")
        port = systemd.dashboard_port()
        if port:
            console.print(f"Dashboard     always on at http://127.0.0.1:{port}")
        missing = [name for name in API_KEYS if not api_key(name)]
        if missing:
            console.print(f"Missing keys  {', '.join(missing)}")
        if is_running():
            console.print("Running now")
        last = session.query(Run).filter(Run.status != "running").order_by(Run.id.desc()).first()
        if not last:
            console.print("Last run      never")
            return
        color = {"ok": "green", "partial": "yellow"}.get(last.status, "red")
        console.print(f"Last run      {_local(last.started_at)}, {last.trigger}, [{color}]{last.status}[/{color}], "
                      f"{last.new_articles or 0} new articles")
        for problem in last.problem_list:
            console.print(f"              [yellow]•[/yellow] {escape(problem)}")


@cli.command()
@click.option("--port", "-p", default=5050, show_default=True, type=click.IntRange(1024, 65535))
@click.option("--host", default="127.0.0.1", show_default=True, help="Anything else exposes it to your network")
@click.option("--name", "names", multiple=True, help="Also answer to this name, such as the computer's Tailscale name")
@click.option("--open", "open_browser", is_flag=True, help="Open it in your browser")
@click.option("--background", is_flag=True, help="Linux: keep it on, also after you log out or restart")
@click.option("--stop", is_flag=True, help="Linux: turn the background dashboard off")
def web(port, host, names, open_browser, background, stop):
    """Open the dashboard at http://127.0.0.1:5050."""
    from .webapp import serve
    names = [urlsplit(name if "//" in name else f"//{name}").hostname or "" for name in names]
    if not all(re.fullmatch(r"[a-z0-9.-]+", name) for name in names):
        _fail("--name takes a host name, such as mypi.example.ts.net")
    if stop or background:
        if sys.platform == "darwin":
            _fail("The background dashboard is only built for Linux. Here, run: terraintel web --open")
        if host != "127.0.0.1":
            _fail("The background dashboard only answers on this computer. See docs/HOSTING.md for private ways to reach it.")
        try:
            if stop:
                console.print("The background dashboard is off" if systemd.stop_dashboard() else "It was not on")
                return
            _database()
            for line in systemd.keep_dashboard(port, names):
                console.print(escape(line), soft_wrap=True)
        except systemd.JobError as error:
            _fail(str(error))
        return
    _database()
    if host not in ("127.0.0.1", "localhost", "::1"):
        console.print("[yellow]Anyone on your network can now read this and change its settings: "
                      "there is no password.[/yellow]")
    url = f"http://{host}:{port}"
    console.print(f"Dashboard: {url}   (Ctrl-C stops it)")
    if open_browser:
        click.launch(url)
    try:
        serve(host, port, names)
    except OSError as error:
        _fail(f"Could not start on port {port}: {error.strerror or error}")


@cli.command()
@click.option("--days", type=click.IntRange(1), help="Only articles from the last N days (default: all)")
@click.option("--limit", "-n", default=1000, show_default=True, type=click.IntRange(1))
def analyze(days, limit):
    """Have Claude read stored articles it has not read yet."""
    from .ai import Claude
    from .analyze import analyze_with_claude, pending
    from .stories import group_articles, write_stories
    with _database().scope() as session:
        claude = Claude.from_settings(Settings(session))
        if not claude:
            _fail("This needs an Anthropic API key (terraintel key anthropic) and the setting ai_enabled")
        articles = pending(session, days * 24 if days else None, limit)
        if not articles:
            console.print("Claude has already read everything in that period.")
            return
        console.print(f"Claude is reading {len(articles)} articles")
        result = analyze_with_claude(session, claude, articles, lambda done, total: console.print(f"  {done} of {total}"))
        changed = group_articles(session, claude, reread=[a.id for a in articles if a.analyzed_at])
        write_stories(session, claude, changed)
        console.print(f"[green]{result['analyzed']} analyzed[/green], about ${claude.cost:.2f}")
        for problem in result["problems"]:
            console.print(f"  [yellow]•[/yellow] {escape(problem)}")


# --- Settings and keys ---


@cli.group(invoke_without_command=True)
@click.pass_context
def settings(context):
    """Show or change settings."""
    if context.invoked_subcommand:
        return
    with _database().scope() as session:
        table = Table(box=None, pad_edge=False)
        for column in ("Setting", "Value", "What it does"):
            table.add_column(column)
        for key, value in Settings(session).as_dict().items():
            shown = ", ".join(value) if isinstance(value, list) else str(value).lower() if isinstance(value, bool) else str(value)
            table.add_row(key, escape(shown) or "[dim](none)[/dim]", FIELDS[key].help)
        console.print(table)
        console.print("\nChange one with: terraintel settings set NAME VALUE")


@settings.command("set")
@click.argument("name")
@click.argument("value")
def settings_set(name, value):
    """Change one setting. Separate several values with commas."""
    with _database().scope() as session:
        try:
            saved = Settings(session).set(name, value)
        except SettingError as error:
            _fail(str(error))
        console.print(f"{name} is now {escape(', '.join(saved) if isinstance(saved, list) else str(saved))}")
    if name == "schedule_times" and scheduler.is_loaded():
        console.print("Apply it with: terraintel schedule on")


@cli.command()
@click.argument("name", type=click.Choice(sorted(API_KEYS)))
def key(name):
    """Save an API key. You are asked for it, so it stays out of your shell history."""
    paths.ensure_home()
    try:
        save_api_key(name, click.prompt(f"{name} API key", hide_input=True))
    except SettingError as error:
        _fail(str(error))
    console.print("Saved")


@cli.group()
def schedule():
    """Turn the daily run on or off."""


@schedule.command("on")
def schedule_on():
    """Run every day at the times in the schedule_times setting."""
    with _database().scope() as session:
        times = Settings(session).schedule_times
    try:
        for line in scheduler.install(times):
            console.print(escape(line), soft_wrap=True)
    except scheduler.JobError as error:
        _fail(str(error))


@schedule.command("off")
def schedule_off():
    """Stop the daily run."""
    try:
        console.print("The daily run is off" if scheduler.uninstall() else "It was not on")
    except scheduler.JobError as error:
        _fail(str(error))


# --- Watchlist and alerts ---


@cli.group(invoke_without_command=True)
@click.pass_context
def watch(context):
    """Show or change your watchlist."""
    if context.invoked_subcommand:
        return
    with _database().scope() as session:
        for item in session.query(WatchItem).order_by(WatchItem.name):
            count = session.query(func.count(WatchMatch.article_id)).filter_by(watch_id=item.id).scalar()
            console.print(f"[bold]{escape(item.name)}[/bold]  {count} articles  [dim]{item.id}[/dim]\n"
                          f"  {escape(', '.join(item.phrase_list))}")


@watch.command("add")
@click.argument("name")
@click.argument("phrases", nargs=-1)
@click.option("--category", default="Custom", type=click.Choice(["Person", "Organization", "Topic", "Location", "Custom"]))
def watch_add(name, phrases, category):
    """Follow NAME, found by any of PHRASES (default: the name itself)."""
    from .watch import add_item
    with _database().scope() as session:
        try:
            item = add_item(session, name, list(phrases) or [name], category)
        except ValueError as error:
            _fail(str(error))
        console.print(f"Following {escape(name)}: {len(item.matches)} stored articles match")


@watch.command("remove")
@click.argument("item_id")
def watch_remove(item_id):
    """Stop following an item. Its articles stay."""
    with _database().scope() as session:
        item = session.get(WatchItem, item_id)
        if not item:
            _fail(f"There is no watchlist item {item_id}")
        session.delete(item)
        console.print(f"Removed {escape(item.name)}")


@cli.group(invoke_without_command=True)
@click.pass_context
def alert(context):
    """Show or change alerts."""
    if context.invoked_subcommand:
        return
    with _database().scope() as session:
        table = Table(box=None, pad_edge=False)
        for column in ("ID", "Name", "Type", "On", "Fired", "Last"):
            table.add_column(column)
        for row in session.query(Alert).order_by(Alert.id):
            table.add_row(str(row.id), escape(row.name), row.alert_type, "yes" if row.enabled else "no",
                          str(row.trigger_count or 0), _local(row.last_triggered))
        console.print(table)


@alert.command("add")
@click.argument("kind", type=click.Choice(["keyword", "entity", "topic", "volume", "sentiment"]))
@click.argument("name")
@click.argument("value")
@click.option("--min", "minimum", default=1, show_default=True, help="Articles needed before it fires")
@click.option("--hours", default=24, show_default=True, help="How recent the articles must be")
@click.option("--country", help="Only this country (two-letter code)")
@click.option("--tone", type=click.Choice(["negative", "positive", "neutral"]), default="negative", show_default=True)
@click.option("--via", type=click.Choice(["cli", "email", "webhook", "slack", "discord"]), default="cli",
              show_default=True, help="cli is a desktop notification")
@click.option("--config", help="JSON with delivery details, for email and webhooks")
def alert_add(kind, name, value, minimum, hours, country, tone, via, config):
    """Create an alert. VALUE is the keywords, name or topic, or the article count for a volume alert."""
    from .alerts import create_alert
    conditions = {"time_window_hours": hours, "min_articles": minimum}
    conditions |= {
        "keyword": lambda: {"keywords": [v.strip() for v in value.split(",") if v.strip()]},
        "entity": lambda: {"entity_name": value},
        "topic": lambda: {"topic": value.lower()},
        "volume": lambda: {"threshold": value},
        "sentiment": lambda: {"entity_or_topic": value, "sentiment": tone},
    }[kind]()
    try:
        if kind == "volume":
            conditions["threshold"] = int(value)
        with _database().scope() as session:
            created = create_alert(session, name, kind, conditions, country, via, json.loads(config) if config else None)
            console.print(f"Created alert {created.id}")
    except ValueError as error:
        _fail(str(error))


@alert.command("toggle")
@click.argument("alert_id", type=int)
def alert_toggle(alert_id):
    """Turn an alert on or off."""
    with _database().scope() as session:
        row = session.get(Alert, alert_id) or _fail(f"There is no alert {alert_id}")
        row.enabled = not row.enabled
        console.print(f"{escape(row.name)} is {'on' if row.enabled else 'off'}")


@alert.command("remove")
@click.argument("alert_id", type=int)
@click.confirmation_option(prompt="Delete this alert and its history?")
def alert_remove(alert_id):
    """Delete an alert and its history."""
    with _database().scope() as session:
        row = session.get(Alert, alert_id) or _fail(f"There is no alert {alert_id}")
        session.delete(row)
        console.print(f"Deleted {escape(row.name)}")


@alert.command("history")
@click.option("--limit", "-n", default=20, show_default=True)
def alert_history(limit):
    """Show when alerts fired."""
    with _database().scope() as session:
        for row in session.query(AlertTrigger).order_by(AlertTrigger.id.desc()).limit(limit):
            state = "" if row.delivered else f"  [red]not delivered: {escape(row.delivery_error or 'unknown')}[/red]"
            console.print(f"{_local(row.triggered_at)}  [bold]{escape(row.alert.name if row.alert else '?')}[/bold]  "
                          f"{escape(row.trigger_reason or '')}{state}")


# --- Export and import ---


@cli.command()
@click.option("--format", "-f", "kind", required=True, type=click.Choice(["markdown", "json", "csv", "xlsx", "pdf"]))
@click.option("--output", "-o", required=True, type=click.Path(dir_okay=False, writable=True))
@click.option("--hours", type=int, help="Only the last N hours")
@click.option("--days", type=int, help="Only the last N days")
@click.option("--country", "-c", multiple=True, help="Only these outlets' countries")
@click.option("--topic", "-t", multiple=True, help="Only articles with all of these topics")
@click.option("--source", help="Only outlets whose name contains this")
@click.option("--title", help="Report title")
@click.option("--description", help="Report description")
@click.option("--include-content", is_flag=True, help="Include the full text")
@click.option("--template", type=click.Choice(["default", "executive", "analyst"]), default="default", help="PDF style")
def export(kind, output, hours, days, country, topic, source, title, description, include_content, template):
    """Save articles as Markdown, JSON, CSV, Excel or PDF."""
    from . import exporters
    if kind == "pdf" and not exporters.PDF_AVAILABLE:
        _fail(f"PDF export needs extra software: brew install pango, then \"{sys.executable}\" -m pip install weasyprint")
    with _database().scope() as session:
        query = session.query(Article)
        if hours or days:
            query = query.filter(Article.published_at >= utcnow() - timedelta(hours=hours or 0, days=days or 0))
        if country:
            query = query.filter(Article.country.in_([c.lower() for c in country]))
        for name in topic:
            query = query.filter(Article.topics.like(f'%"{name.lower()}"%'))
        if source:
            query = query.filter(Article.source_name.icontains(source, autoescape=True))
        articles = query.order_by(Article.published_at.desc()).all()
        if not articles:
            _fail("No articles match")
        name = {"markdown": "MarkdownExporter", "json": "JSONExporter", "csv": "CSVExporter", "xlsx": "CSVExporter",
                "pdf": "PDFExporter"}[kind]
        exporter = getattr(exporters, name)()
        metadata = exporter.prepare_metadata(
            articles, title=title or f"TerraIntel report, {utcnow():%d %B %Y}", description=description)
        data = {"articles": articles, "metadata": metadata, "include_content": include_content, "include_summary": True,
                "include_entities": True, "include_sentiment": True, "template": template}
        done = exporter.export_multi_sheet(data, output) if kind == "xlsx" else exporter.export(data, output)
        if not done:
            _fail("The export failed")
        console.print(f"Saved {len(articles):,} articles to {escape(output)}")


@cli.command()
@click.argument("folder", type=click.Path(file_okay=False, path_type=Path))
@click.option("--keys", is_flag=True, help="Copy your API keys too")
@click.option("--replace", is_flag=True, help="Replace the copy already in FOLDER")
def backup(folder, keys, replace):
    """Copy your articles, corrections, watchlist and settings to FOLDER. Works during a run."""
    _database()
    copies = {paths.db_path(): folder / "terraintel.db"}
    if keys and paths.env_path().exists():
        copies[paths.env_path()] = folder / ".env"
    if folder.resolve() == paths.home():
        _fail("That is the data folder itself. Choose another one.")
    existing = [target for target in copies.values() if target.exists()]
    if existing and not replace:
        _fail(f"{existing[0]} already exists. Choose another folder, or add --replace.")
    folder.mkdir(parents=True, exist_ok=True)
    for original, target in copies.items():
        # Written next to the old copy first, so a full disk cannot cost you the old one.
        fresh = target.with_name(target.name + ".new")
        fresh.unlink(missing_ok=True)
        os.close(os.open(fresh, os.O_CREAT | os.O_WRONLY, 0o600))
        if original == paths.db_path():
            with closing(sqlite3.connect(original)) as source, closing(sqlite3.connect(fresh)) as copy:
                source.backup(copy)
                copy.execute("PRAGMA journal_mode=DELETE")  # one plain file, with nothing beside it
        else:
            fresh.write_bytes(original.read_bytes())
        fresh.replace(target)
    console.print(f"Saved {copies[paths.db_path()].stat().st_size / 1e6:.0f} MB in {escape(str(folder))}"
                  + (", with your API keys" if len(copies) > 1 else ""))


@cli.command("import")
@click.argument("folder", type=click.Path(exists=True, file_okay=False, path_type=Path))
def import_old(folder):
    """Copy everything from a backup or an older TerraIntel FOLDER. The originals are not changed."""
    from .watch import import_json
    old = folder / "terraintel.db"
    target = paths.db_path()
    paths.ensure_home()
    if old.exists():
        if target.exists():
            with closing(sqlite3.connect(target)) as connection:
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                count = connection.execute("SELECT count(*) FROM articles").fetchone()[0] if "articles" in tables else 0
            if count:
                _fail(f"{target} already holds {count:,} articles. Move it away first if you want to import over it.")
            for leftover in (target, target.with_name(target.name + "-wal"), target.with_name(target.name + "-shm")):
                leftover.unlink(missing_ok=True)
        # A database that was closed properly has no -wal file. SQLite then only opens it read-only as "immutable".
        mode = "mode=ro" if old.with_name("terraintel.db-wal").exists() else "immutable=1"
        with closing(sqlite3.connect(f"{old.resolve().as_uri()}?{mode}", uri=True)) as source, closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
        console.print(f"Copied the database ({old.stat().st_size / 1e6:.0f} MB)")
    env = folder / ".env"
    if env.exists() and not paths.env_path().exists():
        shutil.copyfile(env, paths.env_path())
        os.chmod(paths.env_path(), 0o600)
        console.print("Copied your API keys")
    with _database().scope() as session:
        watchlist = folder / "custom_entities.json"
        if watchlist.exists():
            console.print(f"Copied {import_json(session, watchlist)} watchlist items")
        console.print(f"[green]Ready: {session.query(func.count(Article.id)).scalar():,} articles in "
                      f"{escape(str(paths.home()))}[/green]")
