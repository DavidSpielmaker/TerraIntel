"""Corrections by the reader, and that later runs keep them."""

import json

import pytest
from click.testing import CliRunner

from terraintel import brief, links, pipeline, regroup, stories, webapp
from terraintel.cli import cli
from terraintel.database import Article, Brief, Story
from terraintel.regroup import Refused, move_articles
from terraintel.stories import group_articles, write_stories

WRITE = {"X-TerraIntel": "1"}


@pytest.fixture
def quake(session, add):
    """Three reports of one earthquake, and one of another event that was filed with them."""
    rows = [add("Naples earthquake damages old town", source) for source in ("BBC", "CNN", "DW")]
    rows.append(add("Naples earthquake drill planned for schools", "Il Post"))
    group_articles(session)
    for row in rows:
        row.story = rows[0].story
    session.commit()
    session.query(Story).filter(~Story.articles.any()).delete(synchronize_session=False)  # the one just emptied
    stories.summarize_facts(rows[0].story, rows)
    session.commit()
    return rows


@pytest.fixture
def pair(session, add):
    """Two unrelated stories, and a brief that shows them as one entry."""
    a, b = add("Ferry strike in Lisbon", "BBC"), add("Museum reopens in Oslo", "CNN")
    group_articles(session)
    group = {"stories": [a.story_id, b.story_id], "headline": "Both", "summary": "S", "why_it_matters": None}
    session.add(Brief(related=json.dumps([group])))
    session.commit()
    return a.story, b.story


def unrelated(add):
    """A word that every article has does not count as a likeness, so there must be others."""
    for title in ("Chess title for teenager", "Maple syrup output falls", "Farmers try new maize"):
        add(title)


def always_merge(monkeypatch):
    """Make everything look alike, and Claude say yes to every pair."""
    monkeypatch.setattr(stories, "JOIN", 0.0)
    monkeypatch.setattr(stories, "MERGE", 0.0)
    monkeypatch.setattr(stories, "ASK", 0.0)
    monkeypatch.setattr(stories, "_ask_about_pairs", lambda _claude, pairs: [True] * len(pairs))


def test_an_article_gets_its_own_story_and_later_runs_leave_it_there(session, quake, add, monkeypatch):
    old = quake[0].story_id
    result = move_articles(session, [quake[3].id])
    assert quake[3].story_id == result["story"] != old and result["came_from"] == old
    assert (session.get(Story, old).article_count, session.get(Story, result["story"]).article_count) == (3, 1)
    assert session.get(Story, result["story"]).headline == "Naples earthquake drill planned for schools"
    unrelated(add)
    always_merge(monkeypatch)
    group_articles(session, claude=object(), reread=[a.id for a in quake])
    assert quake[3].story_id == result["story"] and quake[0].story_id == old
    move_articles(session, [quake[3].id], old)  # and back again
    assert session.get(Story, old).article_count == 4 and session.query(Story).count() == 4 and links.never_merge(session) == {}


def test_moving_every_article_merges_two_stories(session, quake, add):
    other = add("Strong tremor shakes Naples", "AFP")
    group_articles(session, claude=None)
    source, target = move_articles(session, [quake[3].id])["story"], quake[0].story_id
    session.add(Brief(related=json.dumps([{"stories": [source, other.story_id], "headline": "H", "summary": "S"}])))
    result = move_articles(session, [quake[3].id], target)
    assert result["came_from"] is None and session.get(Story, source) is None
    assert links.latest_brief(session).related_list[0]["stories"] == [target, other.story_id]


def test_a_correction_outlives_the_story_it_named(session, add, monkeypatch):
    """Kept apart from story B, which a run then merges into C: it stays apart from C."""
    a, b, c = add("Lisbon ferry vote"), add("Oslo museum vote"), add("Vote in Chile", "CNN")
    d = add("Vote in Chile", "DW")
    unrelated(add)
    group_articles(session)
    assert c.story_id == d.story_id
    links.put(session, a.story_id, b.story_id, links.UNRELATED)
    kept, first, gone = a.story_id, c.story_id, b.story_id
    always_merge(monkeypatch)
    group_articles(session, claude=object(), reread=[b.id])
    assert b.story_id == first and session.get(Story, gone) is None
    assert a.story_id == kept and links.of(session, kept) == {first: links.UNRELATED}


def test_moves_that_make_no_sense_are_refused(session, quake, add):
    old = add("Something from last month", hours=24 * 20)
    for ids, target in (([], None), ([999], None), ([quake[0].id], 999), ([quake[0].id], quake[0].story_id),
                        ([a.id for a in quake], None), ([old.id], quake[0].story_id)):
        with pytest.raises(Refused):
            move_articles(session, ids, target)
    assert session.query(Story).count() == 1 and quake[0].story.article_count == 4


def test_a_story_leaves_its_entry_and_can_come_back(session, settings, pair):
    a, b = pair
    assert [len(e.stories) for e in brief.top_entries(session, settings)] == [2]
    regroup.leave_entry(session, a.id)
    assert [len(e.stories) for e in brief.top_entries(session, settings)] == [1, 1]
    every = [[[a.id, b.id]]] * 3
    assert brief._agree(every, [a.id, b.id], [[a.id, b.id]], (), links.in_brief(session)) == []  # Claude is overruled
    with pytest.raises(Refused):
        regroup.leave_entry(session, a.id)
    regroup.share_entry(session, a.id, b.id)
    assert [len(e.stories) for e in brief.top_entries(session, settings)] == [2]
    assert brief._agree([[], [], []], [a.id, b.id], [], (), links.in_brief(session)) == [[a.id, b.id]]


def test_corrections_count_without_claude_and_from_far_down_the_list(session, settings, pair, monkeypatch):
    a, b = pair
    regroup.leave_entry(session, a.id)
    regroup.share_entry(session, a.id, b.id)
    monkeypatch.setattr(brief, "CANDIDATES", 1)
    settings.brief_stories = 1
    result = brief.make_brief(session, settings, None)
    assert result["stories"] == 1 and sorted(links.latest_brief(session).related_list[0]["stories"]) == sorted([a.id, b.id])


def test_never_wins_over_always(session):
    told = {(1, 2): True, (2, 3): True, (1, 3): False}
    assert brief._agree([[[1, 2, 3]]] * 3, [1, 2, 3], [], (), told) == [[1, 2]]


def test_texts_are_rewritten_for_what_changed(session, quake, pair, monkeypatch):
    class Writer:
        def ask(self, answer, _system, _prompt, **_kwargs):
            if answer is brief.EntryText:
                return answer(headline="New entry", summary="Fresh", why_it_matters="")
            return answer(headline="New story", summary="Fresh", why_it_matters="", differences=[])
    untouched = pair[0].headline
    moved = move_articles(session, [quake[3].id])
    linked = regroup.share_entry(session, quake[0].story_id, pair[0].id)
    assert regroup.rewrite(session, Writer(), [*moved["rewrite"], *linked["rewrite"]]) == []
    assert quake[0].story.headline == "New story" and pair[0].headline == untouched  # one report: nothing to combine
    assert [(g["headline"], len(g["stories"])) for g in links.latest_brief(session).related_list] == [("New entry", 3)]


def test_a_text_about_articles_that_moved_is_thrown_away(session, database, quake):
    class Slow:
        def ask(self, answer, *_args, **_kwargs):
            with database.scope() as other:
                other.get(Article, quake[3].id).story_id = None
            return answer(headline="Outdated", summary="S", why_it_matters="", differences=[])
    story = quake[0].story
    story.written_for = 0
    session.commit()
    write_stories(session, Slow(), [story.id])
    session.expire_all()
    assert story.headline != "Outdated"


def test_find_puts_the_most_similar_first(session, quake, add):
    add("Chess title for teenager in Chennai"), add("Tremor near Naples closes schools", "AFP")
    add("Naples earthquake of last month", hours=24 * 30)
    group_articles(session)
    found = regroup.find_stories(session, story_id=quake[0].story_id, article_ids=[quake[3].id])
    assert "Tremor near Naples" in found[0].headline and quake[0].story_id not in [s.id for s in found]
    assert not any("last month" in s.headline for s in found)
    assert [s.headline for s in regroup.find_stories(session, "chess chennai")] == ["Chess title for teenager in Chennai"]


def test_the_dashboard_makes_and_undoes_corrections(database, session, quake):
    web = webapp.create_app(database.path).test_client()
    old = quake[0].story_id
    move = {"articles": [quake[3].id], "story": None}
    assert web.post("/api/articles/move", json=move).status_code == 403
    new = web.post("/api/articles/move", json=move, headers=WRITE).json["story"]
    assert web.get(f"/api/stories/{old}").json["corrections"][0]["kind"] == "different"
    assert [s["id"] for s in web.get(f"/api/stories/find?story={old}").json["stories"]] == [new]
    assert web.post(f"/api/stories/{old}/entry", json={"with": new}, headers=WRITE).status_code == 200
    assert web.post(f"/api/stories/{old}/entry", json={"with": None}, headers=WRITE).json["others"] == [new]
    assert web.delete(f"/api/stories/{old}/corrections/{new}", headers=WRITE).status_code == 200
    assert web.post("/api/stories/rewrite", json={"stories": [old]}, headers=WRITE).json == {"problems": []}
    for bad in ({}, {"articles": []}, {"articles": ["1"]}, {"articles": [True]}, {"articles": [quake[0].id], "story": "x"}):
        assert web.post("/api/articles/move", json=bad, headers=WRITE).status_code == 400, bad
    with pipeline.exclusive():
        refused = web.post("/api/articles/move", json=move, headers=WRITE)
    assert refused.status_code == 409 and "run is in progress" in refused.json["error"]


def test_the_terminal_makes_corrections(session, quake):
    run = CliRunner().invoke
    old = quake[0].story_id
    assert f"article {quake[3].id}" in run(cli, ["story", str(old)]).output
    assert run(cli, ["move", str(quake[3].id)]).exit_code == 2
    assert "(1 article)" in run(cli, ["move", str(quake[3].id), "--own"]).output
    session.expire_all()
    new = quake[3].story_id
    assert new != old and run(cli, ["together", str(old), str(new)]).exit_code == 0
    assert run(cli, ["apart", str(new)]).exit_code == 0
    assert "no story 999" in run(cli, ["move", str(quake[0].id), "--to", "999"]).output
    session.expire_all()
    assert links.of(session, new) == {old: links.UNRELATED}
