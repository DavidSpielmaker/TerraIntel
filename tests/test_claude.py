"""What is sent to Claude, and what happens with each kind of answer."""

import json

import httpx2 as httpx
import pytest

from terraintel.ai import AIFailed, AIUnavailable, Claude
from terraintel.analyze import (MAX_ATTEMPTS, ArticleAnalysis, analyze_basic, analyze_with_claude, guess_topics, match_key, pending)
from terraintel.database import Article, Entity
from terraintel.stories import group_articles, write_stories
from terraintel.brief import make_brief

ANALYSIS = {
    "is_news": True, "language": "de", "headline": "Berlin raises defense budget", "summary": "Germany will spend more.",
    "topic": "defense", "other_topics": ["politics", "defense"], "country": "DE", "region": "", "city": "Berlin",
    "entities": [{"name": "Olaf Müller", "kind": "PERSON", "central": True}, {"name": "The Bundestag", "kind": "ORG", "central": False},
                 {"name": "Bundestag", "kind": "ORG", "central": False}],
    "tone": "negative", "tone_strength": 4, "significance": 6}


def message(data, stop="end_turn", status=200):
    body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "stop_reason": stop,
            "stop_sequence": None, "content": [{"type": "text", "text": data if isinstance(data, str) else json.dumps(data)}],
            "usage": {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 0}}
    return httpx.Response(status, json=body)


def failure(status, text="nope"):
    return httpx.Response(status, json={"type": "error", "error": {"type": "x", "message": text}})


def claude(answer):
    """A real SDK client whose requests end at `answer(request_body)`."""
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        return answer(seen[-1]) if callable(answer) else answer

    client = Claude("test-key", "claude-haiku-5-5", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    client.seen = seen
    return client


def test_request_uses_only_options_haiku_accepts():
    c = claude(message(ANALYSIS))
    result = c.ask(ArticleAnalysis, "system text", "prompt")
    sent = c.seen[0]
    assert result.topic.value == "defense"
    assert sent["model"] == "claude-haiku-5-5" and sent["output_config"]["effort"] == "low"
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(sent)
    schema = sent["output_config"]["format"]["schema"]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert schema["additionalProperties"] is False and set(schema["required"]) == set(ANALYSIS)
    assert sent["messages"][-1]["role"] == "user"
    # 1000 input at $0.10, 200 output at $0.50, 2000 cached at $0.01, per million
    assert c.cost == pytest.approx((1000 * 0.10 + 200 * 0.50 + 2000 * 0.01) / 1e6)


@pytest.mark.parametrize("answer,error", [
    (failure(401), AIUnavailable), (failure(403), AIUnavailable), (failure(404), AIUnavailable),
    (failure(400, "Your credit balance is too low"), AIUnavailable), (failure(400, "bad schema"), AIFailed),
    (failure(429), AIFailed), (failure(529), AIFailed), (message(ANALYSIS, stop="refusal"), AIFailed),
    (message('{"is_news": tr', stop="max_tokens"), AIFailed)])
def test_each_failure_is_recognized(answer, error):
    with pytest.raises(error):
        claude(answer).ask(ArticleAnalysis, "s", "p")


def test_analysis_is_saved(session, add):
    article = add("Berlin erhöht Verteidigungsetat", content="Olaf Müller sprach. Müller sagte im Bundestag viel.")
    analyze_basic(article)
    session.commit()
    outcome = analyze_with_claude(session, claude(message(ANALYSIS)), [article])
    session.expire_all()
    assert outcome == {"analyzed": 1, "failed": 0, "problems": []}
    assert article.headline == "Berlin raises defense budget" and article.title.startswith("Berlin erhöht")
    assert (article.category, article.topic_list) == ("defense", ["defense", "politics"])
    assert (article.event_country, article.city) == ("de", "Berlin")
    assert [s.summary_text for s in article.summaries] == ["Germany will spend more."]
    assert article.sentiment.sentiment_score == pytest.approx(-0.4)
    counts = {m.entity.name: m.mention_count for m in article.entity_mentions}
    assert counts == {"Olaf Müller": 2, "The Bundestag": 1}  # the repeated Bundestag is folded in
    assert pending(session, None, 10) == []


def test_a_lone_caption_does_not_hide_the_description(session, add):
    caption = add("Japan to pay more", description="Tokyo will pay 50 percent more.", content="Troops at a base in Okinawa.")
    full = add("Long read", description="A teaser.", content="Body. " * 200)
    c = claude(message(ANALYSIS))
    analyze_with_claude(session, c, [caption, full])
    prompts = sorted((r["messages"][0]["content"] for r in c.seen), key=len)
    assert "50 percent more" in prompts[0] and "Okinawa" in prompts[0]
    assert "A teaser." not in prompts[1]


def test_reanalysis_does_not_double_count(session, add):
    article = add("Title", content="Text")
    for _ in range(2):
        analyze_with_claude(session, claude(message(ANALYSIS)), [article])
    entity = session.query(Entity).filter_by(match_key="PERSON:olaf muller").one()
    assert entity.article_count == 1


def test_no_credit_stops_at_once_and_keeps_articles_for_later(session, add):
    articles = [add(f"Title {i}") for i in range(60)]
    c = claude(failure(400, "Your credit balance is too low"))
    outcome = analyze_with_claude(session, c, articles)
    assert outcome["problems"] == ["Claude analysis stopped: the Anthropic account is out of credits"]
    assert len(c.seen) < 60
    assert len(pending(session, None, 100)) == 60


def test_declined_article_is_not_sent_again_but_others_continue(session, add):
    bad, good = add("Refuse me"), add("Fine")

    def answer(body):
        return message(ANALYSIS, stop="refusal" if "Refuse me" in body["messages"][0]["content"] else "end_turn")

    outcome = analyze_with_claude(session, claude(answer), [bad, good])
    assert (outcome["analyzed"], outcome["failed"]) == (1, 1)
    assert bad.analysis_attempts == MAX_ATTEMPTS and pending(session, None, 10) == []


def test_temporary_failure_is_retried_next_run(session, add):
    article = add("Title")
    analyze_with_claude(session, claude(failure(529)), [article])
    assert article.analysis_attempts == 1 and pending(session, None, 10) == [article]


def test_similar_names_stay_separate():
    assert match_key("The European Union", "ORG") == match_key("European Union", "ORG")
    assert match_key("Apple Inc.", "ORG") == match_key("Apple", "ORG")
    assert match_key("São Paulo", "GPE") == match_key("Sao Paulo", "GPE")
    assert match_key("China", "GPE") != match_key("China Eastern", "ORG")
    assert match_key("Donald Trump", "PERSON") != match_key("Donald Trump Jr", "PERSON")


def test_topics_without_claude():
    assert guess_topics("Ransomware attack hits hospital", "Hackers used malware")[0] == "security"
    assert guess_topics("He said it again", "Nothing particular here") == []
    article = Article(title="A quiet headline", description="",
                      content="A quiet headline\nThe body starts here and says something useful to know.")
    analyze_basic(article, "energy")
    assert article.category == "energy" and article.summaries[0].summary_text.startswith("The body starts")


def _difference(kind, a, claim_a, b, claim_b):
    return {"fact": "Death toll", "outlet_a": a, "claim_a": claim_a, "outlet_b": b, "claim_b": claim_b, "kind": kind}


DIFFERENCES = [_difference("rounding", "A", "nearly 14,000", "B", "13,946"), _difference("contradiction", "A", "26", "Elsewhere", "9"),
               _difference("contradiction", "A", "at least 26", "B", "nine"), _difference("update", "A", "3", "B", "5")]


def test_stories_and_brief_are_written(session, add, settings):
    # Unrelated articles, so that the words of the event stand out.
    for i, title in enumerate(["Museum in Oslo reopens", "Lisbon tram drivers strike", "Chess prodigy wins in Chennai"]):
        add(title, f"Outlet {i}")
    for source in ("A", "B"):
        add("Volcano erupts near Naples, thousands flee", source, content="A volcano erupted near Naples and thousands fled.")
    changed = group_articles(session)

    def answer(body):
        if "overview" in body["output_config"]["format"]["schema"]["properties"]:
            return message({"overview": "A volcano dominates the day."})
        if "groups" in body["output_config"]["format"]["schema"]["properties"]:
            listed = body["messages"][0]["content"]
            numbers = [int(part.split(".")[0]) for part in listed.split("\n\n") if "Oslo" in part or "Lisbon" in part]
            return message({"groups": [{"situation": "x", "stories": numbers}]})
        if "one entry in a personal daily" in str(body["system"]):
            return message({"headline": "Two cities", "summary": "Both.", "why_it_matters": ""})
        assert "Naples" in body["messages"][0]["content"]
        return message({"headline": "Volcano near Naples", "summary": "It erupted.", "why_it_matters": "Homes at risk.",
                        "differences": DIFFERENCES})

    c = claude(answer)
    assert write_stories(session, c, changed) == {"written": 1, "problems": []}
    result = make_brief(session, settings, c)
    text = open(result["path"], encoding="utf-8").read()
    assert "A volcano dominates the day." in text and "## 1. Volcano near Naples" in text and "Homes at risk." in text
    assert "**How coverage differs:** Death toll: at least 26 (A) or nine (B).\n" in text  # and none of the others
    assert result["problems"] == [] and result["stories"] == 3
    assert "Two cities" in text and "- Museum in Oslo reopens (" in text and "- Lisbon tram drivers strike (" in text
    assert write_stories(session, c, changed)["written"] == 0  # nothing new, so nothing to pay for
