"""Upgrading a database made by the earlier version."""

import sqlite3

from terraintel.database import SCHEMA_VERSION, Article, Brief, Database, Story

OLD_SCHEMA = """
CREATE TABLE articles (id INTEGER PRIMARY KEY, source_id VARCHAR(100), source_name VARCHAR(200), title TEXT NOT NULL,
  author VARCHAR(200), url VARCHAR(500) NOT NULL UNIQUE, url_hash VARCHAR(64) NOT NULL UNIQUE, content TEXT, description TEXT,
  published_at DATETIME, fetched_at DATETIME, detected_language VARCHAR(10), country VARCHAR(100), state VARCHAR(100),
  city VARCHAR(100), latitude FLOAT, longitude FLOAT, category VARCHAR(50), topics TEXT);
CREATE TABLE entities (id INTEGER PRIMARY KEY, entity_type VARCHAR(50), name VARCHAR(200) NOT NULL, canonical_name VARCHAR(200),
  description TEXT, first_seen DATETIME, last_seen DATETIME, article_count INTEGER, total_mentions INTEGER);
INSERT INTO articles (title, url, url_hash, country, category, published_at) VALUES
  ('One', 'https://a.com/1', 'h1', 'US', 'Politics', '2026-04-01 00:00:00.000000'),
  ('Two', 'https://a.com/2', 'h2', 'us', 'US news', '2026-04-02 00:00:00.000000'),
  ('Three', 'https://a.com/3', 'h3', NULL, NULL, NULL);
"""


def test_upgrade_keeps_every_article_and_backs_up_first(tmp_path):
    path = tmp_path / "terraintel.db"
    with sqlite3.connect(path) as old:
        old.executescript(OLD_SCHEMA)
    database = Database(path)
    backup = database.prepare()

    with sqlite3.connect(backup) as copy:
        assert copy.execute("SELECT country FROM articles ORDER BY id").fetchall() == [("US",), ("us",), (None,)]
    with database.scope() as session:
        rows = session.query(Article).order_by(Article.id).all()
        assert [(a.title, a.country, a.category) for a in rows] == [("One", "us", "politics"), ("Two", "us", "society"), ("Three", None, None)]
        story = Story(headline="Works")
        rows[0].story = story
        rows[0].significance = 7
    assert database.version() == SCHEMA_VERSION
    assert database.prepare() is None


def test_briefs_saved_before_related_stories_still_load(tmp_path):
    path = tmp_path / "terraintel.db"
    Database(path).prepare()
    with sqlite3.connect(path) as old:
        old.executescript("ALTER TABLE briefs DROP COLUMN related; INSERT INTO briefs (overview, story_ids) VALUES ('Kept', '[1]');"
                          "PRAGMA user_version = 1;")
    database = Database(path)
    assert database.prepare() is not None
    with database.scope() as session:
        brief = session.query(Brief).one()
        assert (brief.overview, brief.story_id_list, brief.related_list) == ("Kept", [1], [])


def test_new_database_needs_no_backup(tmp_path):
    assert Database(tmp_path / "new.db").prepare() is None


def test_failed_work_is_rolled_back(database):
    try:
        with database.scope() as session:
            session.add(Story(headline="Half done"))
            session.flush()
            raise RuntimeError
    except RuntimeError:
        pass
    with database.scope() as session:
        assert session.query(Story).count() == 0
