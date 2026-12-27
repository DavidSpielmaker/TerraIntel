"""Grouping, ranking, watchlist and alerts."""

import json
import time
from datetime import datetime

import pytest

from terraintel import brief, stories
from terraintel.ai import AIFailed
from terraintel.alerts import create_alert, evaluate, run_alerts
from terraintel.brief import top_stories
from terraintel.database import Alert, AlertTrigger, Story, WatchItem, WatchMatch
from terraintel.stories import group_articles
from terraintel.textutil import utcnow
from terraintel.watch import add_item, import_json, match_articles

FILLER = ["Museum in Oslo reopens after long renovation", "Farmers in Kenya try drought resistant maize",
          "Lisbon tram drivers call off planned walkout", "New ferry route links two Greek islands",
          "Chess prodigy wins youth title in Chennai", "Quebec maple syrup output falls this spring"]


@pytest.fixture
def world(add):
    """Unrelated articles, so that common words weigh little."""
    return [add(title, f"Outlet {i}") for i, title in enumerate(FILLER)]


def test_same_event_is_one_story_and_others_are_not(session, add, world):
    a = add("Boko Haram attack kills 56 soldiers in Chad", "BBC News")
    b = add("Chad says Boko Haram attack killed 56 soldiers", "France 24")
    c = add("Boko Haram kills dozens of Chad soldiers near Niger border", "NPR")
    d = add("Chad holds first parliamentary election in a decade", "NPR")
    group_articles(session)
    assert a.story_id == b.story_id == c.story_id
    assert d.story_id != a.story_id
    assert (a.story.article_count, a.story.source_count) == (3, 3)
    assert len({w.story_id for w in world}) == len(world)


def test_later_articles_join_the_existing_story(session, add, world):
    first = add("Landslides kill 17 in northern Ecuador", "BBC News", hours=10)
    group_articles(session)
    story_id = first.story_id
    later = add("Ecuador landslides kill at least 17", "The Guardian", hours=1)
    changed = group_articles(session)
    assert later.story_id == story_id and changed == [story_id]
    assert group_articles(session) == []


def test_old_news_does_not_join(session, add, world):
    old = add("Landslides kill 17 in northern Ecuador", hours=24 * 5)
    group_articles(session)
    new = add("Landslides kill 17 in northern Ecuador", "The Guardian", hours=1)
    group_articles(session)
    assert new.story_id != old.story_id


def test_adverts_stay_out_of_stories(session, add, world):
    advert = add("Best mattress deals this weekend", is_news=False)
    group_articles(session)
    assert advert.story_id is None


def test_claude_settles_close_calls(session, add, world, monkeypatch):
    monkeypatch.setattr(stories, "JOIN", 0.99)
    monkeypatch.setattr(stories, "MERGE", 0.99)
    a = add("Landslides kill 17 in northern Ecuador", "BBC News")
    b = add("Ecuador landslides leave 17 dead", "The Guardian")
    asked = []
    monkeypatch.setattr(stories, "_ask_about_pairs", lambda _claude, pairs: asked.extend(pairs) or [True] * len(pairs))
    group_articles(session, claude=object())
    assert asked and a.story_id == b.story_id


def test_stories_catch_up_when_claude_reads_their_articles_later(session, add, world):
    article = add("Landslides kill 17 in northern Ecuador")
    advert = add("Best mattress deals this weekend")
    group_articles(session)
    story_id, advert_story = article.story_id, advert.story_id
    article.significance, article.analyzed_at, advert.is_news = 7, article.fetched_at, False
    session.commit()
    assert group_articles(session) == []
    assert group_articles(session, reread=[article.id, advert.id]) == [story_id]
    assert article.story.significance == 7
    assert advert.story_id is None and session.get(Story, advert_story) is None


def test_two_saved_stories_merge_once_they_turn_out_alike(session, add, world, monkeypatch):
    big = [add("Landslides kill 17 in northern Ecuador", "BBC News"), add("Ecuador landslides kill 17 in north", "NPR")]
    group_articles(session)
    monkeypatch.setattr(stories, "JOIN", 9)
    monkeypatch.setattr(stories, "MERGE", 9)
    small = add("Ecuador landslides leave 17 dead in the north", "The Guardian")
    group_articles(session)
    lost, kept = small.story_id, big[0].story_id
    assert lost != kept
    monkeypatch.setattr(stories, "MERGE", 0.4)
    assert group_articles(session, reread=[small.id]) == [kept]
    assert small.story_id == kept and small.story.article_count == 3
    assert session.get(Story, lost) is None


def test_story_prompt_keeps_the_newest_report_and_goes_in_order(session, add):
    from types import SimpleNamespace

    articles = [add("Strike reported", "MEE", hours=9, content="long " * 200), add("Chief killed, group confirms", "MEE", hours=1)]
    articles += [add(f"Report {i}", f"Outlet {i}", hours=10 + i) for i in range(12)]
    prompt = stories._story_prompt(SimpleNamespace(articles=articles))
    assert prompt.count("<report ") == stories.REPORTS
    assert prompt.index("Strike reported") < prompt.index("Chief killed, group confirms")
    assert prompt.rstrip().split("<report ")[-1].count("Chief killed") == 1


def test_claude_alone_cannot_merge_two_established_stories(session, add, world, monkeypatch):
    """One wrong answer once folded a ten-article story into another and hid it from the brief."""
    kyiv = [add("Russia hits Kyiv with missiles after truce", f"K{i}") for i in range(3)]
    finland = [add("Finland shoots down Russia missile over border", f"F{i}") for i in range(3)]
    group_articles(session)
    assert kyiv[0].story_id != finland[0].story_id
    monkeypatch.setattr(stories, "ASK", 0.01)
    asked = []
    monkeypatch.setattr(stories, "_ask_about_pairs", lambda _claude, pairs: asked.extend(pairs) or [True] * len(pairs))
    group_articles(session, claude=object(), reread=[kyiv[0].id])
    assert any("Kyiv" in a + b and "Finland" in a + b for a, b in asked)
    assert kyiv[0].story_id != finland[0].story_id


def test_a_close_call_needs_the_same_answer_twice():
    from types import SimpleNamespace

    class Wavering:
        def ask(self, _model, _system, prompt):
            first = prompt.split("\nA: ")[1:]  # sure about pair one, and says yes to pair two in one order only
            return SimpleNamespace(answers=[SimpleNamespace(pair=i, same_event=text[0] != "z") for i, text in enumerate(first, 1)])

    assert stories._ask_about_pairs(Wavering(), [("a", "b"), ("c", "z")]) == [True, False]


def test_related_stories_share_one_entry(session, settings):
    def story(headline, significance, **fields):
        row = Story(headline=headline, category="society", topics="[]", article_count=1, source_count=1, significance=significance,
                    first_published=utcnow(), last_published=utcnow(), summary=headline.lower(), **fields)
        session.add(row)
        session.flush()
        return row

    a = story("Ship seen", 8, coverage_note="Count: 1 or 2.", why_it_matters="War risk.")
    b, c, d = story("Quake", 7), story("Planes move", 6), story("Vote", 5)
    group = {"stories": [c.id, a.id, 999], "headline": "Build-up", "summary": "All of it.", "why_it_matters": None}
    entries = brief.fold([a, b, c, d], [group], 2)
    assert [e.headline for e in entries] == ["Build-up", "Quake"]
    assert [s.headline for s in entries[0].stories] == ["Ship seen", "Planes move"] and entries[0].coverage_note == "Count: 1 or 2."
    assert entries[0].why_it_matters == "War risk."  # the lead story's, when the group has none of its own
    assert [e.headline for e in brief.fold([b, c, d], [group], 9)] == ["Quake", "Planes move", "Vote"]  # one left: shown as itself
    text = brief.to_markdown(entries, None, utcnow())
    assert "## 1. Build-up" in text and "- Ship seen (" in text and "- Planes move (" in text


def groups_from(*answers):
    """A stand-in for Claude that gives each of these answers once, in any order. An exception is raised."""
    from types import SimpleNamespace
    waiting = list(answers)

    def ask(*_args, **_kwargs):
        answer = waiting.pop()
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(groups=[SimpleNamespace(stories=numbers) for numbers in answer])
    return SimpleNamespace(ask=ask)


@pytest.fixture
def listed():
    from types import SimpleNamespace
    return [SimpleNamespace(id=10 + i, headline=f"Story {i}", summary="", why_it_matters=None) for i in range(1, 6)]


def test_most_answers_decide_which_stories_are_related(listed):
    assert brief.find_related(groups_from([[1, 2, 4]], [[1, 2]], [[1, 2], [3, 5]]), listed) == [[11, 12]]
    assert brief.find_related(groups_from([[1, 2, 4]], [[4, 2, 1]], []), listed) == [[11, 12, 14]]


def test_a_close_call_stays_as_the_last_brief_had_it(listed):
    once = [[[1, 2]], [], []]
    assert brief.find_related(groups_from(*once), listed) == []
    assert brief.find_related(groups_from(*once), listed, before=[[12, 11, 99]]) == [[11, 12]]
    assert brief.find_related(groups_from([], [], []), listed, before=[[11, 12]]) == []  # no answer supports it any more
    twice, known = [[[1, 2, 3]], [[1, 2, 3]], [[1, 2]]], [11, 12, 13]
    assert brief.find_related(groups_from(*twice), listed, before=[[11, 12]], known=known) == [[11, 12]]  # 13 was kept apart
    assert brief.find_related(groups_from(*twice), listed, before=[[11, 12]], known=known[:2]) == [[11, 12, 13]]  # 13 is new
    assert brief.find_related(groups_from(*[[[1, 2, 3]]] * 3), listed, before=[[11, 12]], known=known) == [[11, 12, 13]]


def test_one_shared_story_does_not_chain_two_groups(listed):
    assert brief.find_related(groups_from([[1, 2, 3]], [[1, 2, 3], [4, 5]], [[3, 4, 5]]), listed) == [[11, 12, 13], [14, 15]]


def test_nonsense_and_failed_answers_are_left_out(listed):
    assert brief.find_related(groups_from([[1, 1], [0, 99], [2, 3, -1]], [[2, 3]], AIFailed("busy")), listed) == [[12, 13]]
    with pytest.raises(AIFailed):
        brief.find_related(groups_from(*[AIFailed("busy")] * 3), listed)


def test_a_group_claude_cannot_write_keeps_its_top_story(session, settings):
    from types import SimpleNamespace

    def refuse(*_args, **_kwargs):
        raise AIFailed("busy")
    rows = [Story(headline=h, summary=h, category="society", topics="[]", article_count=1, source_count=1, significance=5,
                  first_published=utcnow(), last_published=utcnow()) for h in ("First", "Second")]
    session.add_all(rows)
    session.flush()
    related, problems = brief.write_entries(SimpleNamespace(ask=refuse), rows, [[r.id for r in rows]])
    entries = brief.fold(rows, related, 9)
    assert [(e.headline, e.summary, len(e.stories)) for e in entries] == [("First", "First", 2)] and len(problems) == 1


def test_close_calls_follow_a_story_that_was_just_merged(session, add, world, monkeypatch):
    monkeypatch.setattr(stories, "JOIN", 9)
    monkeypatch.setattr(stories, "ASK", 0.05)
    a = add("Landslides kill 17 in northern Ecuador", "BBC News")
    b = add("Landslides kill 17 in northern Ecuador", "NPR")
    c = add("Ecuador mourns landslides victims", "The Guardian")
    asked = []
    monkeypatch.setattr(stories, "_ask_about_pairs", lambda _claude, pairs: asked.extend(pairs) or [True] * len(pairs))
    group_articles(session, claude=object())
    assert a.story_id == b.story_id == c.story_id
    assert len(asked) == len(set(asked))


def test_ranking_prefers_coverage_significance_and_chosen_topics(session, settings):
    def story(headline, **fields):
        session.add(Story(**({"headline": headline, "category": "society", "topics": "[]", "article_count": 1, "source_count": 1,
                              "last_published": utcnow()} | fields)))

    story("wide", source_count=9, article_count=9)
    story("minor")
    story("major", significance=9)
    story("mine", category="energy", topics='["energy"]')
    story("sport", category="sports", topics='["sports"]', significance=10)
    session.commit()
    settings.excluded_topics = ["sports"]
    assert [s.headline for s in top_stories(session, settings)] == ["major", "wide", "mine", "minor"]
    assert [s.headline for s in top_stories(session, settings, topic="sports")] == ["sport"]
    assert len(top_stories(session, settings, limit=2)) == 2


def test_brief_carries_the_local_date(session, settings, monkeypatch):
    monkeypatch.setenv("TZ", "America/Denver")
    time.tzset()
    try:
        monkeypatch.setattr(brief, "utcnow", lambda: datetime(2026, 12, 27, 4, 28))
        path = brief.make_brief(session, settings, None)["path"]
        assert str(path).endswith("2026-12-26-2128.md")
        assert "26 December 2026" in open(path, encoding="utf-8").read()
    finally:
        monkeypatch.undo()
        time.tzset()


def test_watchlist_finds_stored_and_new_articles(session, add):
    add("Gaza talks resume")
    add("Trumpet festival opens")
    item = add_item(session, "Gaza", ["Gaza", "Gaza Strip"], "Location")
    assert len(item.matches) == 1
    new = add("Aid reaches the Gaza Strip")
    assert match_articles(session, [new.id]) == 1
    assert match_articles(session, [new.id]) == 0
    session.delete(item)
    session.commit()
    assert session.query(WatchMatch).count() == 0
    with pytest.raises(ValueError):
        add_item(session, "Empty", ["  "])


def test_old_watchlist_file_is_imported_once(session, tmp_path):
    path = tmp_path / "custom_entities.json"
    path.write_text(json.dumps([{"id": "abc", "name": "Gaza", "search_phrases": ["Gaza"], "category": "Location",
                                 "created_at": "2026-04-15T00:32:16.587379", "enabled": False}]))
    assert (import_json(session, path), import_json(session, path)) == (1, 0)
    assert session.get(WatchItem, "abc").enabled is False


def test_an_alert_reports_each_article_once(session, add):
    alert = create_alert(session, "Trump", "keyword", {"keywords": ["Trump"]})
    a = add("Trump signs bill")
    add("Trumpet solo")
    assert run_alerts(session, [a.id])["desktop"] == [("Trump", "1 new article: Trump")]
    assert run_alerts(session, [a.id])["fired"] == []
    b = add("Trump speaks")
    assert [x.id for x in evaluate(session, alert)["articles"]] == [b.id]


def test_keywords_crammed_into_one_string_still_work(session, add):
    session.add(Alert(name="AI", alert_type="keyword", enabled=True, conditions='{"keywords": ["AI,OpenAI,ChatGPT"], "min_articles": 2}'))
    session.commit()
    add("New AI rules")
    assert run_alerts(session, [1])["fired"] == []
    add("OpenAI ships a model")
    assert run_alerts(session, [1, 2])["fired"] == ["AI"]


def test_volume_alert_speaks_once_per_window(session, add):
    create_alert(session, "Busy", "volume", {"threshold": 3, "time_window_hours": 6})
    for i in range(3):
        add(f"Item {i}")
    assert run_alerts(session, [])["fired"] == ["Busy"]
    assert run_alerts(session, [])["fired"] == []


def test_broken_alert_does_not_stop_the_others(session, add):
    session.add(Alert(name="Broken", alert_type="keyword", conditions="{oops", enabled=True))
    create_alert(session, "Energy", "topic", {"topic": "energy"})
    a = add("Oil price", topics='["energy"]')
    outcome = run_alerts(session, [a.id])
    assert outcome["fired"] == ["Energy"] and "Broken" in outcome["problems"][0]


def test_failed_delivery_is_recorded(session, add):
    create_alert(session, "Hook", "keyword", {"keywords": ["oil"]}, method="slack", config={})
    a = add("Oil price jumps")
    outcome = run_alerts(session, [a.id])
    assert "not delivered" in outcome["problems"][0]
    assert session.query(AlertTrigger).one().delivered is False


@pytest.mark.parametrize("arguments", [("", "keyword", {"keywords": ["a"]}), ("x", "nope", {}), ("x", "keyword", {}),
                                       ("x", "topic", {"topic": "gossip"})])
def test_invalid_alerts_are_refused(session, arguments):
    with pytest.raises(ValueError):
        create_alert(session, *arguments)
