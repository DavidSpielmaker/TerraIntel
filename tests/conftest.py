"""Every test gets its own data folder and database, and cannot touch the network or the desktop."""

import socket
from datetime import timedelta
from types import SimpleNamespace

import pytest

from terraintel import notify, scheduler, systemd
from terraintel.database import Article, Database
from terraintel.settings import API_KEYS, FIELDS
from terraintel.textutil import url_hash, utcnow


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("TERRAINTEL_HOME", str(tmp_path / "home"))
    for variable in API_KEYS.values():
        monkeypatch.delenv(variable, raising=False)

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(notify.subprocess, "run", refuse)
    monkeypatch.setattr(scheduler, "_launchctl", lambda *a: SimpleNamespace(returncode=1, stdout="", stderr=""))
    monkeypatch.setattr(systemd, "_systemctl", lambda *a: SimpleNamespace(returncode=1, stdout="", stderr=""))
    monkeypatch.setattr(systemd, "_loginctl", lambda *a: SimpleNamespace(returncode=1, stdout="", stderr=""))
    monkeypatch.setattr(systemd, "units_dir", lambda: tmp_path / "units")
    monkeypatch.setattr(scheduler, "plist_path", lambda label=scheduler.LABEL: tmp_path / "agents" / f"{label}.plist")


@pytest.fixture
def database(tmp_path):
    db = Database(tmp_path / "home" / "terraintel.db")
    db.prepare()
    return db


@pytest.fixture
def session(database):
    session = database.session()
    yield session
    session.close()


@pytest.fixture
def settings():
    return SimpleNamespace(**{name: field.default for name, field in FIELDS.items()})


@pytest.fixture
def add(session):
    """add('Title', source='BBC', hours=2, ...) stores one article."""
    count = 0

    def make(title, source="BBC News", hours=1, **fields):
        nonlocal count
        count += 1
        url = fields.pop("url", f"https://example.com/{count}")
        article = Article(title=title, source_name=source, url=url, url_hash=url_hash(url),
                          published_at=utcnow() - timedelta(hours=hours), fetched_at=utcnow(), **fields)
        session.add(article)
        session.commit()
        return article

    return make
