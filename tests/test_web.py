"""The dashboard's API, its guards, and exports."""

import csv
import json
import re
from pathlib import Path

import openpyxl
import pytest

from terraintel import exporters, webapp
from terraintel.database import Brief, Entity, EntityMention, SentimentAnalysis, Summary
from terraintel.settings import api_key
from terraintel.stories import group_articles

WRITE = {"X-TerraIntel": "1"}


@pytest.fixture
def web(database):
    app = webapp.create_app(database.path)
    return app.test_client()


@pytest.fixture
def article(session, add):
    article = add("=HYPERLINK(\"http://x\") <script>alert(1)</script>", "Evil & Co", topics='["energy"]', category="energy", country="us",
                  content="Body", description="About oil")
    article.summaries = [Summary(language="en", summary_text="A summary", summary_method="basic")]
    article.sentiment = SentimentAnalysis(overall_sentiment="negative", sentiment_score=-0.5, confidence=None)
    article.entity_mentions = [EntityMention(entity=Entity(name="OPEC", entity_type="ORG", origin="claude", article_count=1), mention_count=2),
                               EntityMention(entity=Entity(name="Opec'S Oil", entity_type="ORG", article_count=1), mention_count=1)]
    session.commit()
    group_articles(session)
    return article


@pytest.mark.parametrize("path", ["/", "/articles", "/watchlist", "/entities", "/alerts", "/settings", "/story/1"])
def test_pages_load_with_a_strict_policy(web, article, path):
    response = web.get(path)
    assert response.status_code == 200
    assert "<script>alert(1)" not in response.text and " onclick=" not in response.text
    script_rule = response.headers["Content-Security-Policy"].split("script-src")[1].split(";")[0]
    assert "unsafe" not in script_rule


def test_other_sites_cannot_reach_or_change_anything(web):
    assert web.get("/api/stats", headers={"Host": "evil.example"}).status_code == 403
    assert web.post("/api/custom-entities", json={"name": "x", "search_phrases": ["xy"]}).status_code == 403
    assert web.put("/api/settings", json={"brief_hours": 5}).status_code == 403
    assert web.get("/api/stats", headers={"Host": "127.0.0.1:5050"}).status_code == 200


def test_story_and_article_data(web, article):
    story = web.get("/api/stories").json["stories"][0]
    detail = web.get(f"/api/stories/{story['id']}").json
    assert detail["articles"][0]["source"] == "Evil & Co" and [e["name"] for e in detail["entities"]] == ["OPEC"]
    full = web.get(f"/api/articles/{article.id}").json
    assert full["content"] == "Body" and full["published_at"].endswith("Z") and [e["name"] for e in full["entities"]] == ["OPEC"]
    assert web.get("/api/articles/999").json == {"error": "Not found"}


def test_related_stories_are_one_entry_with_links(web, article, session, add):
    other = add("Quiet day in Lisbon", country="gb")
    group_articles(session)
    ids = [article.story_id, other.story_id]
    session.add(Brief(related=json.dumps([{"stories": ids, "headline": "Both", "summary": "S", "why_it_matters": None}])))
    session.commit()
    listed = web.get("/api/stories").json["stories"]
    assert [s["headline"] for s in listed] == ["Both"] and {d["id"] for d in listed[0]["developments"]} == set(ids)
    assert len(web.get("/api/stories?topic=energy").json["stories"][0]["developments"]) == 0
    assert [s["id"] for s in web.get(f"/api/stories/{ids[0]}").json["related"]] == [ids[1]]


def test_article_filters(web, article, add):
    add("100% renewable grid", topics='["energy"]', country="gb")
    add("Quiet day", country="gb")

    def titles(query):
        return len(web.get(f"/api/articles?{query}").json["articles"])

    assert (titles("search=100%25"), titles("country=gb"), titles("topic=energy"), titles("sentiment=negative")) == (1, 2, 2, 1)
    assert titles("country=gb&topic=energy") == 1
    assert web.get("/api/articles?page=x").status_code == 400
    assert web.get("/api/articles?per_page=100000").status_code == 200


def test_entities_hide_the_old_extractor(web, article):
    data = web.get("/api/entities").json
    assert [e["name"] for e in data["entities"]] == ["OPEC"] and data["old_extractor"] is False


def test_settings_are_saved_on_the_server(web):
    assert web.put("/api/settings", json={"topics": ["energy"], "brief_stories": 7}, headers=WRITE).status_code == 200
    values = web.get("/api/settings").json["values"]
    assert (values["topics"], values["brief_stories"]) == (["energy"], 7)
    refused = web.put("/api/settings", json={"topics": ["gossip"]}, headers=WRITE)
    assert refused.status_code == 400 and "gossip" in refused.json["error"]


def test_choosing_topics_changes_the_stories_and_nothing_else(web, article):
    assert web.get("/api/stats").json["topics"] == {"energy": 1}
    before = web.get("/api/settings").json["values"]
    choice = {"topics": [], "excluded_topics": ["energy"]}
    assert web.put("/api/settings", json=choice, headers=WRITE).status_code == 200
    assert web.get("/api/settings").json["values"] == before | choice
    assert web.get("/api/stories").json["stories"] == [] and len(web.get("/api/stories?topic=energy").json["stories"]) == 1
    assert web.get("/api/stats").json["topics"] == {"energy": 1}  # the panel still says what is hidden


@pytest.mark.parametrize("path", ["/", "/articles", "/watchlist", "/entities", "/alerts", "/settings", "/story/1", "/nowhere"])
def test_every_page_has_the_theme_switch_and_finds_its_files(web, article, path):
    page = web.get(path).text
    head = page.split("</head>")[0]
    assert head.index("js/theme.js") < head.index("css/app.css")  # so the chosen theme shows from the start
    assert 'data-theme-choice="day"' in page and 'data-theme-choice="night"' in page
    for name in re.findall(r'(?:src|href)="(/static/[^"]+)"', page):
        assert web.get(name).status_code == 200, name


def test_scripts_only_use_elements_their_page_has(web, article):
    pages = {"stories": "/", "settings": "/settings", "articles": "/articles", "watchlist": "/watchlist", "entities": "/entities",
             "alerts": "/alerts", "story": "/story/1"}
    folder = Path(webapp.__file__).parent / "static" / "js"
    for name, path in pages.items():
        script = (folder / f"{name}.js").read_text()
        present = set(re.findall(r'id="([^"]+)"', web.get(path).text)) | set(re.findall(r"id: '([^']+)'", script))
        assert set(re.findall(r"\$\('#([\w-]+)'\)", script)) <= present, name


def test_keys_can_be_set_but_never_read_back(web):
    assert web.put("/api/keys/newsapi", json={"value": "very-secret-1"}, headers=WRITE).status_code == 200
    assert api_key("newsapi") == "very-secret-1"
    response = web.get("/api/settings")
    assert response.json["keys"]["newsapi"] is True and "very-secret" not in response.text
    assert web.put("/api/keys/nope", json={"value": "very-secret-1"}, headers=WRITE).status_code == 400


def test_watchlist_and_alerts(web, article):
    created = web.post("/api/custom-entities", json={"name": "Oil", "search_phrases": ["oil"], "category": "Topic"}, headers=WRITE)
    assert created.status_code == 201 and created.json["article_count"] == 1
    item = created.json["id"]
    assert len(web.get(f"/api/custom-entities/{item}/articles").json["articles"]) == 1
    assert web.get(f"/entity/{item}").status_code == 200
    assert web.post(f"/api/custom-entities/{item}/toggle", headers=WRITE).json["enabled"] is False
    assert web.delete(f"/api/custom-entities/{item}", headers=WRITE).status_code == 200
    assert web.post("/api/custom-entities", json={"name": "", "search_phrases": []}, headers=WRITE).status_code == 400

    alert = web.post("/api/alerts", json={"name": "Oil", "type": "keyword", "conditions": {"keywords": ["oil"]}}, headers=WRITE)
    assert alert.status_code == 201
    assert web.get(f"/api/alerts/{alert.json['id']}/triggers").json == {"triggers": []}
    assert web.post("/api/alerts", json={"name": "x", "type": "keyword", "conditions": {}}, headers=WRITE).status_code == 400


def test_run_button_starts_one_run(web, monkeypatch):
    started = []
    monkeypatch.setattr(webapp.subprocess, "Popen", lambda command, **_: started.append(command))
    assert web.post("/api/run", headers=WRITE).status_code == 202
    assert started[0][1:] == ["-m", "terraintel", "run", "--trigger", "web"]
    assert web.get("/api/status").json["running"] is False


# --- Exports ---


def export(name, article, path, method="export", **options):
    exporter = getattr(exporters, name)()
    data = {"articles": [article], "metadata": exporter.prepare_metadata([article], title="Report")} | options
    assert getattr(exporter, method)(data, str(path))


def test_markdown_and_json_exports(article, tmp_path):
    export("MarkdownExporter", article, tmp_path / "a.md")
    text = (tmp_path / "a.md").read_text()
    assert "A summary" in text and "OPEC" in text and "Opec'S Oil" not in text and "Negative (Score: -0.50)" in text
    export("JSONExporter", article, tmp_path / "a.json", include_content=True)
    data = json.loads((tmp_path / "a.json").read_text())["articles"][0]
    assert data["content"] == "Body" and data["topics"] == ["energy"] and data["sentiment"]["overall"] == "negative"


def test_spreadsheets_do_not_run_formulas_from_headlines(article, tmp_path):
    export("CSVExporter", article, tmp_path / "a.csv")
    with open(tmp_path / "a.csv", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["title"].startswith("'=HYPERLINK") and row["summary"] == "A summary"
    export("CSVExporter", article, tmp_path / "a.xlsx", method="export_multi_sheet")
    book = openpyxl.load_workbook(tmp_path / "a.xlsx")
    assert book.sheetnames == ["Articles", "Entities", "Sentiment", "Metadata"]
    assert all(cell.data_type != "f" for sheet in book for line in sheet for cell in line)


def test_keys_are_not_read_from_the_folder_it_starts_in(monkeypatch):
    seen = {}
    monkeypatch.setattr(webapp.Flask, "run", lambda _app, **options: seen.update(options))
    webapp.serve("127.0.0.1", 5099)
    assert seen["load_dotenv"] is False
