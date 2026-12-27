"""The dashboard: a local web app over the database."""

import json
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from datetime import timedelta
from typing import Iterable

from flask import Flask, abort, g, jsonify, render_template, request
from sqlalchemy import func, or_
from sqlalchemy.orm import selectinload
from werkzeug.exceptions import HTTPException

from . import links, paths, regroup, scheduler
from .ai import Claude
from .alerts import METHODS, TYPES, create_alert
from .brief import Entry, top_entries
from .database import (Alert, AlertTrigger, Article, Brief, Database, Entity, EntityMention, Run, SentimentAnalysis,
                       Story, WatchItem, WatchMatch)
from .settings import API_KEYS, FIELDS, MODELS, SOURCE_NAMES, TOPICS, SettingError, Settings, api_key, save_api_key
from .textutil import iso_z, norm_country, utcnow
from .watch import CATEGORIES, add_item

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}
POLICY = ("default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
          "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
          "font-src https://fonts.gstatic.com; img-src 'self' data:; "
          "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


# --- How each thing looks as JSON ---


def _sentiment(article):
    s = article.sentiment
    return {"overall": s.overall_sentiment, "score": s.sentiment_score} if s else None


def article_json(article: Article, full: bool = False) -> dict:
    data = {
        "id": article.id, "title": article.headline, "url": article.url, "source": article.source_name,
        "author": article.author, "description": article.summary_text, "published_at": iso_z(article.published_at),
        "country": article.country, "event_country": article.event_country, "category": article.category,
        "topics": article.topic_list, "sentiment": _sentiment(article), "story_id": article.story_id,
    }
    if full:
        data |= {
            "original_title": article.title if article.title != article.headline else None,
            "language": article.detected_language, "content": article.content, "state": article.state, "city": article.city,
            "significance": article.significance, "analyzed_by": article.analyzed_by,
            "entities": [{"id": m.entity.id, "name": m.entity.name, "type": m.entity.entity_type, "mentions": m.mention_count}
                         for m in sorted(article.current_mentions, key=lambda m: -(m.prominence or 0)) if m.entity],
        }
    return data


def story_json(story: Story) -> dict:
    outlets = list(dict.fromkeys(a.source_name for a in story.articles))
    return {
        "id": story.id, "headline": story.headline, "summary": story.summary, "why_it_matters": story.why_it_matters,
        "coverage_note": story.coverage_note, "category": story.category, "topics": story.topic_list,
        "country": story.country, "significance": story.significance, "article_count": story.article_count,
        "source_count": story.source_count, "outlets": outlets[:8], "first_published": iso_z(story.first_published),
        "last_published": iso_z(story.last_published),
    }


def entry_json(entry: Entry) -> dict:
    """An entry in the list of stories. `developments` is filled when it holds more than one."""
    outlets = list(dict.fromkeys(a.source_name for a in entry.articles))
    return story_json(entry.stories[0]) | {
        "headline": entry.headline, "summary": entry.summary, "why_it_matters": entry.why_it_matters,
        "coverage_note": entry.coverage_note, "topics": entry.topic_list, "significance": entry.significance,
        "article_count": entry.article_count, "source_count": entry.source_count, "outlets": outlets[:8],
        "first_published": iso_z(entry.first_published), "last_published": iso_z(entry.last_published),
        "developments": [story_json(s) for s in entry.stories] if len(entry.stories) > 1 else [],
    }


def alert_json(alert: Alert) -> dict:
    return {"id": alert.id, "name": alert.name, "type": alert.alert_type, "conditions": json.loads(alert.conditions or "{}"),
            "country": alert.country, "delivery_method": alert.delivery_method, "enabled": alert.enabled,
            "trigger_count": alert.trigger_count or 0, "last_triggered": iso_z(alert.last_triggered)}


def run_json(run: Run) -> dict:
    details = run.detail_dict
    return {"id": run.id, "started_at": iso_z(run.started_at), "finished_at": iso_z(run.finished_at),
            "trigger": run.trigger, "status": run.status, "stage": run.stage, "new_articles": run.new_articles or 0,
            "stories_updated": run.stories_updated or 0, "problems": run.problem_list,
            "sources": details.get("sources", []), "claude": details.get("claude")}


_FOR_LISTS = (selectinload(Article.summaries), selectinload(Article.translations), selectinload(Article.sentiment))


def create_app(db_path=None, local_only: bool = True, names: Iterable[str] = ()) -> Flask:
    """`names` are extra host names to answer to, for a private proxy such as Tailscale."""
    known = LOCAL_HOSTS | set(names)
    app = Flask(__name__)
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    database = Database(db_path)
    database.prepare()

    @app.before_request
    def guard():
        # Checking Host stops other sites from reaching this one through DNS tricks.
        host = request.host.rsplit(":", 1)[0] if not request.host.endswith("]") else request.host
        if local_only and host.lower() not in known:
            abort(403, "This dashboard only answers on this computer")
        # Browsers will not send this header across sites, so other pages cannot change anything here.
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-TerraIntel") != "1":
            abort(403, "Request not allowed")
        g.session = database.session()

    @app.teardown_request
    def close(_error):
        session = g.pop("session", None)
        if session:
            session.close()

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.errorhandler(Exception)
    def failed(error):
        code = error.code if isinstance(error, HTTPException) else 500
        message = error.description if isinstance(error, HTTPException) else "Something went wrong"
        if code == 500:
            app.logger.exception("request failed")
        if request.path.startswith("/api/"):
            return jsonify(error=message), code
        return render_template("error.html", code=code, message=message), code

    def body() -> dict:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Send a JSON object")
        return data

    def number(name: str, default: int, low: int, high: int) -> int:
        try:
            return max(low, min(high, int(request.args.get(name, default))))
        except ValueError:
            abort(400, f"{name} must be a number")

    def find(model, key):
        return g.session.get(model, key) or abort(404, "Not found")

    # --- Pages ---

    @app.get("/")
    def stories_page():
        return render_template("index.html")

    @app.get("/story/<int:story_id>")
    def story_page(story_id):
        return render_template("story.html", story=find(Story, story_id))

    @app.get("/entity/<item_id>")
    def watch_page(item_id):
        return render_template("entity_dashboard.html", item=find(WatchItem, item_id))

    for name in ("articles", "watchlist", "entities", "alerts", "settings"):
        app.add_url_rule(f"/{name}", f"{name}_page", lambda name=name: render_template(f"{name}.html"))

    # --- Stories and articles ---

    @app.get("/api/stories")
    def stories():
        topic = request.args.get("topic") or None
        found = top_entries(g.session, Settings(g.session), hours=number("hours", 24, 1, 720),
                            limit=number("limit", 40, 1, 200), topic=topic if topic in TOPICS else None,
                            country=norm_country(request.args.get("country")))
        latest = g.session.query(Brief).order_by(Brief.id.desc()).first()
        return jsonify(stories=[entry_json(e) for e in found],
                       overview=latest.overview if latest else None, overview_at=iso_z(latest.created_at) if latest else None)

    @app.get("/api/stories/<int:story_id>")
    def one_story(story_id):
        story = find(Story, story_id)
        latest = links.latest_brief(g.session)
        corrections = links.of(g.session, story_id)
        related = [i for group in (latest.related_list if latest else []) if story_id in group["stories"]
                   for i in group["stories"] if i != story_id]
        names = Counter()
        for article in story.articles:
            for mention in article.current_mentions:
                if mention.entity and mention.entity.origin:
                    names[mention.entity.id, mention.entity.name, mention.entity.entity_type] += 1
        return jsonify(story_json(story) | {
            "articles": [article_json(a) for a in story.articles],
            "related": [story_json(s) for s in g.session.query(Story).filter(Story.id.in_(related))
                        .order_by(Story.last_published.desc())],
            "corrections": [{"id": s.id, "headline": s.headline, "kind": corrections[s.id]}
                            for s in g.session.query(Story).filter(Story.id.in_(corrections)).order_by(Story.id)],
            "entities": [{"id": i, "name": n, "type": t, "articles": c} for (i, n, t), c in names.most_common(15)]})

    # --- Corrections to the grouping. Each is saved at once; the page then asks for new texts. ---

    @contextmanager
    def correcting():
        from .pipeline import AlreadyRunning, exclusive
        try:
            with exclusive():
                yield
        except AlreadyRunning:
            abort(409, "A run is in progress. Try again in a minute.")
        except regroup.Refused as error:
            abort(400, str(error))

    def numbers(values, most: int) -> list:
        if not isinstance(values, list) or not 0 < len(values) <= most or not all(type(v) is int and v > 0 for v in values):
            abort(400, "Send a list of numbers")
        return values

    def one_number(value) -> int:
        return numbers([value], 1)[0]

    @app.get("/api/stories/find")
    def find_stories():
        chosen = [int(i) for i in request.args.get("articles", "").split(",")[:500] if i.isascii() and i.isdigit()]
        found = regroup.find_stories(g.session, request.args.get("q", "").strip()[:200],
                                     number("story", 0, 0, 2**31) or None, chosen)
        return jsonify(stories=[story_json(s) for s in found])

    @app.post("/api/articles/move")
    def move_articles():
        data = body()
        chosen, story_id = numbers(data.get("articles"), 500), data.get("story")
        with correcting():
            return jsonify(regroup.move_articles(g.session, chosen, None if story_id is None else one_number(story_id)))

    @app.post("/api/stories/<int:story_id>/entry")
    def change_entry(story_id):
        other = body().get("with")
        with correcting():
            if other is None:
                return jsonify(regroup.leave_entry(g.session, story_id))
            return jsonify(regroup.share_entry(g.session, story_id, one_number(other)))

    @app.delete("/api/stories/<int:story_id>/corrections/<int:other_id>")
    def forget_correction(story_id, other_id):
        with correcting():
            regroup.forget(g.session, story_id, other_id)
        return jsonify(ok=True)

    @app.post("/api/stories/rewrite")
    def rewrite():
        chosen = numbers(body().get("stories"), 50)
        return jsonify(problems=regroup.rewrite(g.session, Claude.from_settings(Settings(g.session)), chosen))

    @app.get("/api/articles")
    def articles():
        query = g.session.query(Article)
        if text := request.args.get("search", "").strip()[:200]:
            query = query.filter(or_(Article.title.icontains(text, autoescape=True),
                                     Article.description.icontains(text, autoescape=True)))
        if country := norm_country(request.args.get("country")):
            query = query.filter(or_(Article.event_country == country, Article.country == country))
        if (topic := request.args.get("topic")) in TOPICS:
            query = query.filter(Article.topics.like(f'%"{topic}"%'))
        if tone := request.args.get("sentiment"):
            query = query.join(SentimentAnalysis).filter(SentimentAnalysis.overall_sentiment == tone)
        if days := number("days", 0, 0, 3650):
            query = query.filter(Article.published_at >= utcnow() - timedelta(days=days))
        if entity := number("entity", 0, 0, 2**31):
            query = query.filter(Article.entity_mentions.any(EntityMention.entity_id == entity))
        page, size = number("page", 1, 1, 100000), number("per_page", 20, 1, 100)
        total = query.count()
        rows = query.options(*_FOR_LISTS).order_by(Article.published_at.desc()).offset((page - 1) * size).limit(size)
        return jsonify(articles=[article_json(a) for a in rows], total=total, page=page, pages=(total + size - 1) // size)

    @app.get("/api/articles/<int:article_id>")
    def one_article(article_id):
        return jsonify(article_json(find(Article, article_id), full=True))

    @app.get("/api/filters")
    def filters():
        rows = (g.session.query(Article.country, func.count(Article.id)).filter(Article.country.isnot(None))
                .group_by(Article.country).order_by(func.count(Article.id).desc()).all())
        places = (g.session.query(Story.country).filter(Story.country.isnot(None)).distinct().order_by(Story.country).all())
        return jsonify(topics=TOPICS, countries=[c for c, _ in rows], story_countries=[c for (c,) in places])

    # --- Watchlist (called custom entities in earlier versions) ---

    def watch_json(item: WatchItem) -> dict:
        count = g.session.query(func.count(WatchMatch.article_id)).filter_by(watch_id=item.id).scalar()
        recent = (g.session.query(func.count(WatchMatch.article_id)).join(Article, Article.id == WatchMatch.article_id)
                  .filter(WatchMatch.watch_id == item.id, Article.published_at >= utcnow() - timedelta(days=1)).scalar())
        return {"id": item.id, "name": item.name, "category": item.category, "search_phrases": item.phrase_list,
                "enabled": item.enabled, "article_count": count, "recent_count": recent}

    @app.get("/api/custom-entities")
    def watch_items():
        return jsonify(entities=[watch_json(i) for i in g.session.query(WatchItem).order_by(WatchItem.created_at)],
                       categories=CATEGORIES)

    @app.post("/api/custom-entities")
    def add_watch_item():
        data = body()
        phrases = data.get("search_phrases")
        if not isinstance(phrases, list):
            abort(400, "search_phrases must be a list")
        try:
            item = add_item(g.session, str(data.get("name") or ""), [str(p) for p in phrases], str(data.get("category") or ""))
        except ValueError as error:
            abort(400, str(error))
        return jsonify(watch_json(item)), 201

    @app.get("/api/custom-entities/<item_id>")
    def one_watch_item(item_id):
        return jsonify(watch_json(find(WatchItem, item_id)))

    @app.get("/api/custom-entities/<item_id>/articles")
    def watch_articles(item_id):
        find(WatchItem, item_id)
        rows = (g.session.query(Article).join(WatchMatch, WatchMatch.article_id == Article.id)
                .filter(WatchMatch.watch_id == item_id).options(*_FOR_LISTS).order_by(Article.published_at.desc()).limit(5000))
        return jsonify(articles=[article_json(a) for a in rows])

    @app.post("/api/custom-entities/<item_id>/toggle")
    def toggle_watch_item(item_id):
        item = find(WatchItem, item_id)
        item.enabled = not item.enabled
        g.session.commit()
        return jsonify(watch_json(item))

    @app.delete("/api/custom-entities/<item_id>")
    def delete_watch_item(item_id):
        g.session.delete(find(WatchItem, item_id))
        g.session.commit()
        return jsonify(success=True)

    # --- Entities found in articles ---

    @app.get("/api/entities")
    def entities():
        query = g.session.query(Entity)
        # Names from the old extractor are mostly noise, so show them only while there is nothing better.
        current = g.session.query(Entity.id).filter(Entity.origin.isnot(None)).first() is not None
        if current:
            query = query.filter(Entity.origin.isnot(None))
        counts = dict(query.with_entities(Entity.entity_type, func.count(Entity.id)).group_by(Entity.entity_type).all())
        if text := request.args.get("search", "").strip()[:200]:
            query = query.filter(Entity.name.icontains(text, autoescape=True))
        if kind := request.args.get("type"):
            query = query.filter(Entity.entity_type == kind.upper())
        order = {"mentions": Entity.total_mentions, "recent": Entity.last_seen}.get(request.args.get("sort"), Entity.article_count)
        page, size = number("page", 1, 1, 100000), number("per_page", 50, 1, 100)
        total = query.count()
        rows = query.order_by(order.desc(), Entity.id).offset((page - 1) * size).limit(size)
        return jsonify(entities=[{"id": e.id, "name": e.name, "type": e.entity_type, "article_count": e.article_count or 0,
                                  "total_mentions": e.total_mentions or 0, "first_seen": iso_z(e.first_seen),
                                  "last_seen": iso_z(e.last_seen)} for e in rows],
                       old_extractor=not current, counts=counts, total=total, page=page,
                       pages=(total + size - 1) // size)

    # --- Alerts ---

    @app.get("/api/alerts")
    def alerts():
        return jsonify(alerts=[alert_json(a) for a in g.session.query(Alert).order_by(Alert.id)], types=TYPES, methods=METHODS)

    @app.post("/api/alerts")
    def add_alert():
        data = body()
        conditions, config = data.get("conditions"), data.get("delivery_config")
        if not isinstance(conditions, dict) or not (config is None or isinstance(config, dict)):
            abort(400, "conditions must be an object")
        try:
            alert = create_alert(g.session, str(data.get("name") or ""), str(data.get("type") or ""), conditions,
                                 data.get("country") or None, str(data.get("delivery_method") or "cli"), config)
        except ValueError as error:
            abort(400, str(error))
        return jsonify(alert_json(alert)), 201

    @app.get("/api/alerts/<int:alert_id>/triggers")
    def alert_triggers(alert_id):
        find(Alert, alert_id)
        rows = g.session.query(AlertTrigger).filter_by(alert_id=alert_id).order_by(AlertTrigger.id.desc()).limit(50)
        return jsonify(triggers=[{"triggered_at": iso_z(t.triggered_at), "reason": t.trigger_reason, "delivered": t.delivered,
                                  "article_count": len(json.loads(t.article_ids or "[]")), "error": t.delivery_error} for t in rows])

    @app.post("/api/alerts/<int:alert_id>/toggle")
    def toggle_alert(alert_id):
        alert = find(Alert, alert_id)
        alert.enabled = not alert.enabled
        g.session.commit()
        return jsonify(alert_json(alert))

    @app.delete("/api/alerts/<int:alert_id>")
    def delete_alert(alert_id):
        g.session.delete(find(Alert, alert_id))
        g.session.commit()
        return jsonify(success=True)

    # --- Settings, keys, runs ---

    @app.get("/api/settings")
    def get_settings():
        return jsonify(values=Settings(g.session).as_dict(), help={k: f.help for k, f in FIELDS.items()},
                       choices={"topics": TOPICS, "sources": SOURCE_NAMES, "ai_model": MODELS},
                       keys={name: bool(api_key(name)) for name in API_KEYS}, schedule=scheduler.status(),
                       data_folder=str(paths.home()))

    @app.put("/api/settings")
    def put_settings():
        settings = Settings(g.session)
        try:
            settings.update(body())
        except SettingError as error:
            abort(400, str(error))
        return jsonify(values=settings.as_dict())

    @app.put("/api/keys/<name>")
    def put_key(name):
        try:
            save_api_key(name, str(body().get("value") or ""))
        except SettingError as error:
            abort(400, str(error))
        return jsonify(success=True)

    @app.get("/api/status")
    def status():
        from .pipeline import is_running
        running = is_running()
        runs = g.session.query(Run).order_by(Run.id.desc()).limit(10).all()
        current = next((r for r in runs if r.status == "running"), None) if running else None
        last = next((r for r in runs if r.status != "running"), None)
        return jsonify(running=running, stage=current.stage if current else None, last_run=run_json(last) if last else None,
                       runs=[run_json(r) | {"sources": None} for r in runs])

    @app.get("/api/stats")
    def stats():
        day = utcnow() - timedelta(days=1)
        topics = (g.session.query(Story.category, func.count(Story.id)).filter(Story.last_published >= day, Story.category.isnot(None))
                  .group_by(Story.category).all())
        return jsonify(total_articles=g.session.query(func.count(Article.id)).scalar(),
                       recent_articles=g.session.query(func.count(Article.id)).filter(Article.published_at >= day).scalar(),
                       recent_stories=g.session.query(func.count(Story.id)).filter(Story.last_published >= day).scalar(),
                       topics={topic: count for topic, count in topics})

    @app.post("/api/run")
    def start_run():
        from .pipeline import is_running
        if is_running():
            abort(409, "A run is already in progress")
        log = open(paths.log_dir() / "web-run.log", "w")
        subprocess.Popen([sys.executable, "-m", "terraintel", "run", "--trigger", "web"], cwd=paths.home(),
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        log.close()
        return jsonify(started=True), 202

    return app


def serve(host: str = "127.0.0.1", port: int = 5050, names: Iterable[str] = ()) -> None:
    app = create_app(local_only=host in ("127.0.0.1", "localhost", "::1"), names=names)
    app.run(host=host, port=port, threaded=True, load_dotenv=False)  # else Flask reads the .env of the current folder
