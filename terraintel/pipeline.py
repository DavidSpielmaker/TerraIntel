"""One run: fetch, store, analyze, group, brief, alert. Everything starts here."""

import fcntl
import json
import logging
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Callable

from . import paths
from .ai import Claude
from .alerts import run_alerts
from .analyze import analyze_basic, analyze_with_claude, pending
from .brief import make_brief
from .database import Database, Run
from .extract import fill_content
from .ingest import only_new, store
from .notify import notify
from .settings import Settings
from .sources import SOURCES, Http, SourceResult
from .stories import group_articles, write_stories
from .textutil import on_site, utcnow
from .watch import match_articles

log = logging.getLogger(__name__)


class AlreadyRunning(Exception):
    """Another run holds the lock."""


@contextmanager
def exclusive():
    """One run or correction at a time. The system releases the lock even if a run is killed."""
    paths.ensure_home()
    with open(paths.lock_path(), "a") as handle:
        # is_running() holds the lock for an instant, so one refusal does not mean a run.
        deadline = time.monotonic() + 2
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if is_running() and time.monotonic() > deadline:
                    raise AlreadyRunning("a run is already in progress") from None
                time.sleep(0.005)
        yield


def is_running() -> bool:
    paths.ensure_home()
    with open(paths.lock_path(), "a") as handle:
        try:
            # Shared, so that two checks at once do not mistake each other for a run.
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def _wait_for_network(seconds: int = 120) -> None:
    """A Mac waking for a scheduled run needs a moment to get online."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("feeds.bbci.co.uk", 443), timeout=5).close()
            return
        except OSError:
            time.sleep(5)


def _fetch(settings) -> list:
    http = Http(second_try=15)

    def one(name: str) -> SourceResult:
        try:
            return SOURCES[name](settings, http)
        except Exception as error:  # a surprise in one source must not lose the others
            log.exception("source %s crashed", name)
            return SourceResult.failed(name, f"unexpected problem ({type(error).__name__})")

    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        results = list(pool.map(one, settings.sources))
    for result in results:  # the news APIs carry many outlets, so look at every article
        result.articles = [a for a in result.articles if not on_site(a.url, settings.excluded_outlets)]
    return results


def run(database: Database, trigger: str = "manual", say: Callable[[str], None] = lambda text: None) -> dict:
    """Do one full run and return a summary. Raises AlreadyRunning."""
    with exclusive():
        if trigger == "scheduled":
            _wait_for_network()
        with database.scope() as session:
            for stale in session.query(Run).filter(Run.status == "running"):
                stale.status, stale.finished_at = "failed", utcnow()
                stale.problems = json.dumps(["The run was interrupted"])
            record = Run(trigger=trigger, status="running", stage="starting")
            session.add(record)
            session.commit()
            return _run(session, record, say)


def _run(session, record: Run, say) -> dict:
    settings = Settings(session)
    problems, details = [], {}
    claude = None

    def stage(name: str, text: str) -> None:
        log.info(text)
        say(text)
        record.stage = name
        session.commit()

    try:
        stage("fetching", f"Reading {len(settings.sources)} kinds of source")
        results = _fetch(settings)
        details["sources"] = [{"name": r.name, "status": r.status, "found": len(r.articles), "note": r.note,
                               "feeds": r.feeds} for r in results]
        problems += [f"{r.name}: {r.note}" for r in results if r.status in ("failed", "partial")]
        if all(r.status in ("failed", "skipped") for r in results):
            raise RuntimeError("no source could be read")

        raw = only_new(session, [a for r in results for a in r.articles])
        stage("reading pages", f"{len(raw)} new articles; fetching their full text")
        details["text"] = fill_content(raw)
        new_ids = store(session, raw, analyze_basic)
        record.new_articles, reread = len(new_ids), []

        claude = Claude.from_settings(settings)
        if claude:
            todo = pending(session, settings.max_age_hours, settings.ai_max_articles)
            stage("analyzing", f"Claude is reading {len(todo)} articles")
            result = analyze_with_claude(session, claude, todo, lambda done, total: say(f"  {done} of {total}"))
            details["analysis"] = {k: v for k, v in result.items() if k != "problems"}
            problems += result["problems"]
            reread = [a.id for a in todo if a.analyzed_at]
            if result["analyzed"] == 0 and result["problems"]:
                claude = None  # nothing worked, so do not repeat the failure in later stages
        elif settings.ai_enabled:
            problems.append("No Anthropic API key is set, so summaries and topics are basic")

        stage("grouping", "Grouping articles into stories")
        changed = group_articles(session, claude, reread=reread)
        record.stories_updated = len(changed)
        if claude:
            stage("writing", "Writing up the main stories")
            result = write_stories(session, claude, changed)
            details["written"] = result["written"]
            problems += result["problems"]

        stage("finishing", "Checking your watchlist and alerts, and making the brief")
        details["watch_matches"] = match_articles(session, new_ids)
        brief = make_brief(session, settings, claude)
        problems += brief["problems"]
        details["brief"] = {"stories": brief["stories"], "path": brief["path"]}
        alerts = run_alerts(session, new_ids)
        problems += alerts["problems"]
        details["alerts"] = alerts["fired"]
        record.status = "partial" if problems else "ok"
    except Exception as error:
        log.exception("run failed")
        session.rollback()
        problems.append(str(error) if isinstance(error, RuntimeError) else f"Unexpected problem: {type(error).__name__}")
        record.status, alerts = "failed", {"desktop": []}

    if claude:
        details["claude"] = claude.usage()
    record.finished_at, record.stage = utcnow(), "done"
    record.problems, record.details = json.dumps(problems), json.dumps(details)
    session.commit()
    summary = {"status": record.status, "new_articles": record.new_articles or 0, "stories": record.stories_updated or 0,
               "problems": problems, "details": details,
               "seconds": round((record.finished_at - record.started_at).total_seconds())}
    log.info("run %s: %s", record.id, {k: summary[k] for k in ("status", "new_articles", "stories", "seconds")})
    if settings.notify and record.trigger == "scheduled":
        _tell_user(summary, alerts["desktop"])
    return summary


def _tell_user(summary: dict, desktop_alerts: list) -> None:
    if summary["status"] == "failed":
        notify("TerraIntel run failed", summary["problems"][-1])
        return
    text = f"{summary['new_articles']} new articles, {summary['details']['brief']['stories']} stories in your brief."
    if desktop_alerts:
        text += f" Alerts: {', '.join(name for name, _ in desktop_alerts)}."
    important = [p for p in summary["problems"] if "Claude" in p or "Anthropic" in p]
    if important:
        text += f" {important[0]}."
    notify("TerraIntel brief is ready", text)
