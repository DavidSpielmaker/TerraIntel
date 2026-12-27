"""Alerts: decide which ones fire for the articles a run brought in."""

import json
import logging
from datetime import timedelta
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from .alert_delivery import AlertDelivery
from .database import Alert, AlertTrigger, Article, EntityMention
from .settings import TOPICS
from .textutil import norm_country, phrase_pattern, utcnow

log = logging.getLogger(__name__)

TYPES = ["keyword", "entity", "topic", "volume", "sentiment"]
METHODS = ["cli", "email", "webhook", "slack", "discord"]


def _number(conditions: dict, *names: str, default: int) -> int:
    for name in names:
        try:
            return max(1, int(conditions[name]))
        except (KeyError, TypeError, ValueError):
            continue
    return default


def _phrases(values) -> List[str]:
    """Accept a list or a comma-separated string, or (from the old CLI) a list holding one."""
    values = [values] if isinstance(values, str) else values or []
    return [part.strip() for value in values for part in str(value).split(",") if part.strip()]


def _about(article: Article) -> str:
    return "\n".join(filter(None, [article.title, article.headline, article.description, article.summary_text]))


def _already_reported(session: Session, alert: Alert, since) -> set:
    rows = session.query(AlertTrigger.article_ids).filter(
        AlertTrigger.alert_id == alert.id, AlertTrigger.triggered_at >= since)
    return {article_id for (ids,) in rows for article_id in json.loads(ids or "[]")}


def evaluate(session: Session, alert: Alert, new_ids: Optional[set] = None) -> Optional[Dict]:
    """Return {'articles', 'reason'} when the alert should fire, else None.

    Each article is reported once per alert. `new_ids` limits the check to what a
    run brought in; without it, everything in the alert's time window counts.
    """
    conditions = json.loads(alert.conditions or "{}")
    kind = alert.alert_type
    hours = _number(conditions, "time_window_hours", default=24)
    since = utcnow() - timedelta(hours=hours)

    query = session.query(Article).filter(Article.published_at >= since)
    if norm_country(alert.country):
        code = norm_country(alert.country)
        query = query.filter(func.coalesce(Article.event_country, Article.country) == code)
    topic = str(conditions.get("topic") or "").strip().lower()
    if kind in ("topic", "volume") and topic:
        query = query.filter(Article.topics.like(f'%"{topic}"%'))
    query = query.options(selectinload(Article.summaries), selectinload(Article.translations))

    if kind == "volume":
        # A volume alert speaks once per window, not at every run while it stays busy.
        if alert.last_triggered and alert.last_triggered >= since:
            return None
        threshold = _number(conditions, "threshold", default=10)
        articles = query.order_by(Article.published_at.desc()).all()
        if len(articles) < threshold:
            return None
        about = f" about {topic}" if topic else ""
        return {"articles": articles, "reason": f"{len(articles)} articles{about} in {hours}h (threshold {threshold})"}

    needed = _number(conditions, "min_articles", "min_mentions", default=1)
    if kind == "keyword":
        phrases = _phrases(conditions.get("keywords"))
        pattern = phrase_pattern(phrases)
        test, label = (lambda a: pattern and pattern.search(_about(a))), ", ".join(phrases)
    elif kind == "entity":
        name = str(conditions.get("entity_name") or "")
        pattern = phrase_pattern([name])
        query = query.options(selectinload(Article.entity_mentions).selectinload(EntityMention.entity))
        test = (lambda a: pattern and (pattern.search(_about(a))
                                       or any(pattern.search(m.entity.name) for m in a.current_mentions)))
        label = name
    elif kind == "topic":
        if not topic:
            return None
        test, label = (lambda a: True), topic
    elif kind == "sentiment":
        name, tone = str(conditions.get("entity_or_topic") or ""), conditions.get("sentiment", "negative")
        pattern = phrase_pattern([name])
        query = query.options(selectinload(Article.sentiment))
        test = (lambda a: pattern and a.sentiment and a.sentiment.overall_sentiment == tone
                and pattern.search(_about(a)))
        label = f"{name} ({tone})"
    else:
        log.warning("alert %s has an unknown type: %s", alert.id, kind)
        return None

    reported = _already_reported(session, alert, since)
    matches = [a for a in query.order_by(Article.published_at.desc())
               if a.id not in reported and (new_ids is None or a.id in new_ids) and test(a)]
    if len(matches) < needed:
        return None
    noun = "article" if len(matches) == 1 else "articles"
    return {"articles": matches, "reason": f"{len(matches)} new {noun}: {label}"}


def run_alerts(session: Session, new_ids: List[int], deliver: bool = True) -> dict:
    """Evaluate every enabled alert, record what fired, and deliver it.

    Desktop alerts are returned under 'desktop' so the caller can put them in one
    notification instead of a burst of them.
    """
    outcome = {"fired": [], "desktop": [], "problems": []}
    for alert in session.query(Alert).filter(Alert.enabled.is_(True)).all():
        try:
            hit = evaluate(session, alert, set(new_ids))
        except Exception as error:
            log.exception("alert %s failed", alert.id)
            outcome["problems"].append(f"Alert \"{alert.name}\" could not be checked ({type(error).__name__})")
            continue
        if not hit:
            continue
        now = utcnow()
        trigger = AlertTrigger(alert_id=alert.id, triggered_at=now, trigger_reason=hit["reason"], delivered=False,
                               article_ids=json.dumps([a.id for a in hit["articles"]]))
        session.add(trigger)
        alert.last_triggered, alert.trigger_count = now, (alert.trigger_count or 0) + 1
        session.commit()
        outcome["fired"].append(alert.name)
        if (alert.delivery_method or "cli") == "cli":
            outcome["desktop"].append((alert.name, hit["reason"]))
            trigger.delivered = True
        elif deliver:
            ok, error = AlertDelivery().deliver(alert.name, hit["reason"], hit["articles"],
                                                alert.delivery_method, alert.delivery_config)
            trigger.delivered, trigger.delivery_error = ok, error
            if not ok:
                outcome["problems"].append(f"Alert \"{alert.name}\" was not delivered: {error}")
        session.commit()
    return outcome


def create_alert(session: Session, name: str, kind: str, conditions: dict, country: Optional[str] = None,
                 method: str = "cli", config: Optional[dict] = None) -> Alert:
    """Validate and save a new alert."""
    if not name.strip():
        raise ValueError("give the alert a name")
    if kind not in TYPES:
        raise ValueError(f"type must be one of: {', '.join(TYPES)}")
    if method not in METHODS:
        raise ValueError(f"delivery must be one of: {', '.join(METHODS)}")
    required = {"keyword": "keywords", "entity": "entity_name", "topic": "topic", "volume": "threshold",
                "sentiment": "entity_or_topic"}[kind]
    if not conditions.get(required):
        raise ValueError(f"a {kind} alert needs {required.replace('_', ' ')}")
    if kind == "topic" and conditions["topic"] not in TOPICS:
        raise ValueError(f"topic must be one of: {', '.join(TOPICS)}")
    if country and not norm_country(country):
        raise ValueError("country must be a two-letter code")
    alert = Alert(name=name.strip()[:200], alert_type=kind, conditions=json.dumps(conditions),
                  country=norm_country(country), delivery_method=method,
                  delivery_config=json.dumps(config) if config else None, enabled=True)
    session.add(alert)
    session.commit()
    return alert
