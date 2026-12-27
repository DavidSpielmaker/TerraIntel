"""Whole runs, scheduling, notifications and the command line."""

import fcntl
import plistlib
import shutil
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from click.testing import CliRunner

from terraintel import notify, paths, pipeline, scheduler
from terraintel.cli import cli
from terraintel.database import Article, Brief, Run, Story
from terraintel.settings import Settings
from terraintel.sources import RawArticle, SourceResult
from terraintel.textutil import utcnow

TITLES = ["Boko Haram attack kills 56 soldiers in Chad", "Chad says Boko Haram attack killed 56 soldiers",
          "Museum in Oslo reopens after long renovation", "Lisbon tram drivers call off planned walkout"]


@pytest.fixture
def sources(monkeypatch):
    """Replace every source with one that returns fixed articles."""
    def fetch(_settings, _http):
        return SourceResult("rss", [RawArticle(f"https://s{i}.com/a", t, f"Outlet {i}", "rss", published_at=utcnow(), content=t + ". " * 700)
                                    for i, t in enumerate(TITLES)])

    table = {"rss": fetch, "guardian": lambda *_: SourceResult.failed("guardian", "the key or login was rejected (401)")}
    monkeypatch.setattr(pipeline, "SOURCES", table)
    return table


@pytest.fixture
def notices(monkeypatch):
    sent = []
    monkeypatch.setattr(pipeline, "notify", lambda title, text: sent.append((title, text)))
    monkeypatch.setattr(pipeline, "_wait_for_network", lambda: None)
    return sent


@pytest.fixture
def two_sources(session):
    Settings(session).update({"sources": ["rss", "guardian"], "ai_enabled": False})


def test_run_from_fetch_to_brief(database, session, sources, notices, two_sources):
    summary = pipeline.run(database, "scheduled")
    assert summary["status"] == "partial" and summary["new_articles"] == 4
    assert summary["problems"] == ["guardian: the key or login was rejected (401)"]
    assert session.query(Story).count() == 3
    assert session.query(Brief).one().story_id_list
    assert len(list(paths.briefs_dir().glob("*.md"))) == 1
    assert notices == [("TerraIntel brief is ready", "4 new articles, 3 stories in your brief.")]
    assert pipeline.run(database, "manual")["new_articles"] == 0
    assert session.query(Article).count() == 4 and len(notices) == 1


def test_excluded_outlets_are_dropped_from_every_source(database, session, sources, notices, two_sources):
    Settings(session).update({"excluded_outlets": "https://www.s1.com/news, com.example"})
    assert pipeline.run(database)["new_articles"] == 3
    assert not session.query(Article).filter(Article.source_name == "Outlet 1").count()


def test_total_failure_is_recorded_and_announced(database, session, sources, notices, two_sources):
    sources["rss"] = lambda *_: 1 / 0
    summary = pipeline.run(database, "scheduled")
    assert summary["status"] == "failed" and "no source could be read" in summary["problems"]
    assert session.query(Run).one().status == "failed"
    assert notices == [("TerraIntel run failed", "no source could be read")]


def test_a_crash_midway_is_recorded(database, session, sources, notices, two_sources, monkeypatch):
    def crash(*_, **__):
        raise KeyError("x")

    monkeypatch.setattr(pipeline, "group_articles", crash)
    assert pipeline.run(database)["status"] == "failed"
    run = session.query(Run).one()
    assert run.finished_at and run.problem_list[-1] == "Unexpected problem: KeyError"


def test_missing_key_is_mentioned(database, session, sources, notices):
    Settings(session).update({"sources": ["rss"]})
    assert "No Anthropic API key" in pipeline.run(database)["problems"][0]


def test_only_one_run_at_a_time(database, sources, notices, two_sources):
    assert not pipeline.is_running()
    with pipeline.exclusive():
        assert pipeline.is_running()
        with pytest.raises(pipeline.AlreadyRunning):
            pipeline.run(database)
    assert not pipeline.is_running()


def test_checking_for_a_run_never_looks_like_one():
    """The dashboard polls this, and it once made real runs refuse to start."""
    until = time.monotonic() + 0.5

    def check():
        return sum(pipeline.is_running() for _ in iter(lambda: time.monotonic() < until, False))

    with ThreadPoolExecutor(4) as pool:
        checks = [pool.submit(check) for _ in range(4)]
        assert sum(c.result() for c in checks) == 0


def test_a_run_waits_for_a_check_to_finish():
    paths.ensure_home()
    checking = open(paths.lock_path(), "a")
    fcntl.flock(checking, fcntl.LOCK_SH)
    release = threading.Timer(0.2, checking.close)
    release.start()
    with pipeline.exclusive():
        assert pipeline.is_running()
    release.join()


def test_interrupted_run_is_closed_by_the_next(database, session, sources, notices, two_sources):
    session.add(Run(status="running", trigger="scheduled"))
    session.commit()
    pipeline.run(database)
    session.expire_all()
    assert session.query(Run).order_by(Run.id).first().problem_list == ["The run was interrupted"]


def test_notification_text_is_never_part_of_the_script(monkeypatch):
    calls = []
    monkeypatch.setattr(notify.sys, "platform", "darwin")
    monkeypatch.setattr(notify.subprocess, "run", lambda command, **_: calls.append(command))
    evil = '" & (do shell script "touch /tmp/x") & "'
    assert notify.notify("Title", evil)
    script = [part for flag, part in zip(calls[0], calls[0][1:]) if flag == "-e"]
    assert not any("do shell script" in line for line in script) and calls[0][-1] == evil


def test_job_runs_this_program_at_the_chosen_times():
    job = plistlib.loads(plistlib.dumps(scheduler.build_plist(["07:00", "18:30"])))
    assert job["StartCalendarInterval"] == [{"Hour": 7, "Minute": 0}, {"Hour": 18, "Minute": 30}]
    assert job["ProgramArguments"][2:] == [sys.executable, "-m", "terraintel", "run", "--trigger", "scheduled"]


def test_schedule_refuses_protected_folders_and_replaces_the_old_job(monkeypatch, tmp_path):
    monkeypatch.setattr(scheduler.sys, "platform", "darwin")
    monkeypatch.setattr(scheduler, "protected_folder", lambda path: "Documents")
    with pytest.raises(scheduler.JobError, match="Documents"):
        scheduler.install(["07:00"])
    assert not scheduler.plist_path().exists()

    monkeypatch.setattr(scheduler, "protected_folder", lambda path: None)
    calls = []
    monkeypatch.setattr(scheduler, "_launchctl", lambda *a: calls.append(a[0]) or type("R", (), {
        "returncode": 0 if a[0] == "bootstrap" else 1, "stdout": "", "stderr": ""})())
    old = scheduler.plist_path(scheduler.OLD_LABEL)
    old.parent.mkdir(parents=True)
    old.write_text("old")
    scheduler.install(["07:00"])
    assert not old.exists() and (paths.backups_dir() / f"{scheduler.OLD_LABEL}.plist").read_text() == "old"
    assert scheduler.plist_path().exists() and calls[-1] == "bootstrap"


def test_protected_folder_detection(monkeypatch, tmp_path):
    monkeypatch.setattr(scheduler.Path, "home", lambda: tmp_path)
    assert scheduler.protected_folder(str(tmp_path / "Documents" / "x" / "y")) == "Documents"
    assert scheduler.protected_folder(str(tmp_path / "Library" / "x")) is None


# --- The command line ---


def call(*arguments, **options):
    return CliRunner().invoke(cli, list(arguments), catch_exceptions=False, **options)


def test_reading_commands(database, sources, notices, two_sources):
    assert "Fetch some" in call("brief").output
    assert "4 new articles" in call("run").output
    assert "Boko Haram" in call("brief", "-n", "1").output
    assert "Museum" in call("search", "oslo").output
    assert "https://" in call("story", "1").output
    assert "guardian: the key" in call("status").output
    assert call("story", "999").exit_code == 1


def test_settings_watch_and_alert_commands(database):
    assert "brief_hours" in call("settings").output
    assert call("settings", "set", "brief_hours", "48").exit_code == 0
    assert call("settings", "set", "brief_hours", "zero").exit_code == 1
    assert "Following Gaza" in call("watch", "add", "Gaza").output
    assert "Created alert 1" in call("alert", "add", "topic", "Power", "energy").output
    assert call("alert", "add", "volume", "Bad", "many").exit_code == 1
    assert "off" in call("alert", "toggle", "1").output
    assert call("alert", "remove", "1", input="n\n").exit_code == 1
    assert "Deleted" in call("alert", "remove", "1", input="y\n").output


def test_import_copies_without_changing_the_original(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    with sqlite3.connect(old / "terraintel.db") as connection:
        connection.executescript("CREATE TABLE articles (id INTEGER PRIMARY KEY, title TEXT, url TEXT, url_hash TEXT, country TEXT, "
                                 "category TEXT, description TEXT, published_at DATETIME); INSERT INTO articles (title, url, url_hash, country) "
                                 "VALUES ('Gaza talks', 'https://a.com', 'h', 'US');")
    (old / ".env").write_text("NEWSAPI_KEY=abcdefgh1\n")
    (old / "custom_entities.json").write_text('[{"id": "a1", "name": "Gaza", "search_phrases": ["Gaza"]}]')
    before = (old / "terraintel.db").read_bytes()
    result = call("import", str(old))
    assert result.exit_code == 0 and "Ready: 1 articles" in result.output
    assert (old / "terraintel.db").read_bytes() == before
    assert paths.env_path().read_text() == "NEWSAPI_KEY=abcdefgh1\n"
    assert "Gaza  1 articles" in call("watch").output
    again = call("import", str(old))
    assert again.exit_code == 1 and "already holds" in again.output


def test_a_backup_moves_everything_to_another_computer(database, session, tmp_path, monkeypatch):
    session.add(Article(title="Ferry strike ends", url="https://a.com", url_hash="h", published_at=utcnow()))
    session.commit()
    Settings(session).update({"topics": ["energy"]})
    paths.env_path().write_text("NEWSAPI_KEY=abcdefgh1\n")
    copy = tmp_path / "my backup"
    assert call("backup", str(copy)).exit_code == 0 and [f.name for f in copy.iterdir()] == ["terraintel.db"]
    again = call("backup", str(copy), "--keys")
    assert again.exit_code == 1 and "--replace" in again.output
    assert call("backup", str(copy), "--keys", "--replace").exit_code == 0
    assert (copy / ".env").stat().st_mode & 0o777 == 0o600 and {f.name for f in copy.iterdir()} == {"terraintel.db", ".env"}
    assert call("backup", str(paths.home()), "--replace").exit_code == 1

    monkeypatch.setenv("TERRAINTEL_HOME", str(tmp_path / "pi"))
    assert "Ready: 1 articles" in call("import", str(copy)).output
    assert paths.env_path().read_text() == "NEWSAPI_KEY=abcdefgh1\n" and "energy" in call("settings").output


def test_import_reads_a_plain_copy_of_the_data_folder(database, session, tmp_path, monkeypatch):
    session.add(Article(title="Ferry strike ends", url="https://a.com", url_hash="h", published_at=utcnow()))
    session.commit()
    session.close()
    database.engine.dispose()
    copy = tmp_path / "copy"
    copy.mkdir()
    shutil.copy(database.path, copy)
    monkeypatch.setenv("TERRAINTEL_HOME", str(tmp_path / "pi"))
    assert "Ready: 1 articles" in call("import", str(copy)).output
