"""Text helpers, settings, paths and keys."""

import stat
from datetime import datetime, timezone

import pytest

from terraintel import paths, textutil
from terraintel.database import UserPreference
from terraintel.settings import SettingError, Settings, api_key, save_api_key


def test_clean_text_removes_markup_and_double_escaping():
    dirty = "<p>Fish &amp;amp; chips</p><script>alert(1)</script><style>p{}</style><br>Next&nbsp;line"
    assert textutil.clean_text(dirty) == "Fish & chips\nNext line"
    assert textutil.clean_text("&lt;img src=x onerror=alert(1)&gt;Hi") == "Hi"
    assert textutil.clean_text(None) == ""


def test_canonical_url_drops_tracking_but_keeps_identity():
    a = textutil.canonical_url("https://WWW.bbc.com/news/x?at_medium=RSS&id=4&utm_source=a#top")
    assert a == "https://www.bbc.com/news/x?id=4"


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "http://localhost/x", "http://127.0.0.1/",
                                 "http://192.168.1.1/admin", "http://printer.local/", "ftp://a.com/x", "", None])
def test_only_public_web_addresses_are_fetched(url):
    assert not textutil.is_web_url(url)


def test_dates_become_naive_utc():
    assert textutil.to_utc("2026-12-26T12:00:00Z") == datetime(2026, 12, 26, 12)
    assert textutil.to_utc("2026-12-26T12:00:00+02:00") == datetime(2026, 12, 26, 10)
    assert textutil.to_utc(datetime(2026, 1, 1, tzinfo=timezone.utc)).tzinfo is None
    assert textutil.to_utc("yesterday") is None
    assert textutil.iso_z(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02T03:04:05Z"


def test_phrases_match_whole_words_only():
    pattern = textutil.phrase_pattern(["AI", "Trump", "Gaza Strip"])
    assert pattern.search("New AI rules")
    assert pattern.search("the gaza  strip")
    assert not pattern.search("he said ai and paid")
    assert not pattern.search("trumpet solo")
    assert textutil.phrase_pattern(["", " "]) is None


def test_settings_reject_bad_values_and_save_nothing(session):
    settings = Settings(session)
    with pytest.raises(SettingError, match="brief_hours"):
        settings.update({"brief_stories": 5, "brief_hours": 100000})
    assert Settings(session).brief_stories == 15
    for name, value in [("countries", "usa1"), ("topics", "gossip"), ("schedule_times", "25:00"), ("sources", ""),
                        ("excluded_outlets", "fox news"), ("nope", 1)]:
        with pytest.raises(SettingError):
            settings.set(name, value)


def test_settings_round_trip(session):
    Settings(session).update({"countries": "US, uk", "ai_enabled": "off", "schedule_times": "18:30,07:00", "topics": ["energy"]})
    saved = Settings(session)
    assert (saved.countries, saved.ai_enabled, saved.schedule_times, saved.topics) == (["us", "gb"], False, ["07:00", "18:30"], ["energy"])


def test_unusable_stored_value_falls_back_to_default(session):
    session.add(UserPreference(key="brief_hours", value="lots"))
    session.commit()
    assert Settings(session).brief_hours == 24


def test_saving_a_key_keeps_the_others_and_is_private():
    paths.ensure_home()
    paths.env_path().write_text("# mine\nNEWSAPI_KEY=old-value-1\nOTHER=keep\n")
    save_api_key("newsapi", "new-value-22")
    save_api_key("guardian", "guardian-333")
    text = paths.env_path().read_text()
    assert "# mine" in text and "OTHER=keep" in text and "old-value" not in text
    assert api_key("newsapi") == "new-value-22" and api_key("guardian") == "guardian-333"
    assert stat.S_IMODE(paths.env_path().stat().st_mode) == 0o600


@pytest.mark.parametrize("value", ["", "short", "two\nLINES=injected", "has space in it"])
def test_malformed_keys_are_refused(value):
    with pytest.raises(SettingError):
        save_api_key("newsapi", value)


def test_placeholder_key_counts_as_missing():
    paths.ensure_home()
    paths.env_path().write_text("NEWSAPI_KEY=your_newsapi_key_here\n")
    assert api_key("newsapi") is None
