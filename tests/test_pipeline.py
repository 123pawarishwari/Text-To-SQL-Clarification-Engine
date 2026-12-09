"""End to end: question -> clarification -> SQL -> validation -> PostgreSQL -> summary."""
from datetime import date

import pytest
from sqlalchemy import create_engine

from app import pipeline
from app.ai.demo_provider import DemoProvider
from app.ai.provider import ProviderError
from app.engine.intent_detector import detect_intent, parse_time_range
from app.engine.result_processor import summarise
from app.schemas import ClarificationAnswer, QueryRequest, QueryResult
from tests.conftest import FakeProvider


def ask(engine, question, provider=None, **kwargs):
    return pipeline.run(QueryRequest(question=question, **kwargs), provider or DemoProvider(), engine)


def test_clear_question_goes_straight_to_a_result(db_engine):
    r = ask(db_engine, "How many new customers signed up last month?")
    assert r.status == "success" and not r.clarification_required
    assert r.summary.endswith("new customers signed up last month.")


def test_follow_up_answer_changes_the_sql(db_engine):
    question = "Show me last month's best customers."
    first = ask(db_engine, question)
    assert first.status == "needs_clarification" and first.sql is None
    columns = {}
    for option in first.clarification.options:
        done = ask(db_engine, question, answers=[ClarificationAnswer(
            ambiguity_id=first.clarification.ambiguity_id, term=first.clarification.term,
            value=option.value, label=option.label)])
        assert done.status == "success", done.error
        columns[option.value] = done.result.columns[-1]
    assert columns == {"revenue": "revenue", "order_count": "order_count",
                       "spending": "total_paid", "recency": "last_purchase"}


def test_without_clarification_the_system_guesses(db_engine):
    r = ask(db_engine, "Show me last month's best customers.", DemoProvider(assume=True),
            use_clarification=False)
    assert r.status == "success" and r.result.columns[-1] == "order_count"
    assert "Assumed" in r.assumptions[0]


def test_generated_sql_is_validated_before_execution(db_engine):
    r = ask(db_engine, "How many customers?", FakeProvider(sql="DROP TABLE customers"))
    assert (r.status, r.error_type, r.result) == ("rejected", "validation", None)
    assert ask(db_engine, "How many customers do we have?").status == "success"


def test_bad_column_is_a_database_error(db_engine):
    r = ask(db_engine, "How many customers?", FakeProvider(sql="SELECT nope FROM customers"))
    assert (r.status, r.error_type) == ("error", "database") and "nope" in r.error


def test_ai_failure_is_reported(db_engine):
    r = ask(db_engine, "How many customers?", FakeProvider(error=ProviderError("quota exceeded")))
    assert (r.status, r.error_type, r.error) == ("error", "ai", "quota exceeded")


def test_demo_mode_says_when_it_cannot_answer(db_engine):
    r = ask(db_engine, "Which weekday has the lowest refunds?")
    assert r.error_type == "ai" and "Demo mode" in r.error


def test_database_down_is_reported():
    engine = create_engine("postgresql+psycopg://u:p@127.0.0.1:1/none",
                           connect_args={"connect_timeout": 2})
    r = ask(engine, "How many customers do we have?")
    assert (r.status, r.error_type) == ("error", "database")


def test_write_requests_are_refused_without_calling_the_ai():
    provider = FakeProvider()
    r = pipeline.run(QueryRequest(question="Delete all customers"), provider, engine=None)
    assert r.status == "rejected" and provider.calls == []


@pytest.mark.parametrize("phrase, start, end", [
    ("last month", date(2025, 12, 1), date(2026, 1, 1)),
    ("this year", date(2026, 1, 1), date(2026, 1, 16)),
    ("last 7 days", date(2026, 1, 9), date(2026, 1, 16)),
    ("last year", date(2025, 1, 1), date(2026, 1, 1)),
])
def test_time_ranges(phrase, start, end):
    found = parse_time_range(phrase, today=date(2026, 1, 15))
    assert (found.start, found.end) == (start, end)


@pytest.mark.parametrize("question, is_write", [
    ("Add a new customer called Asha", True),
    ("Please remove all orders", True),
    ("Add up total revenue this year", False),
    ("Create a list of customers in Pune", False),
])
def test_only_real_write_requests_are_refused(question, is_write):
    assert detect_intent(question).is_write_request is is_write


def test_intent():
    intent = detect_intent("How many orders were paid by UPI?")
    assert intent.action == "count" and {"orders", "payments"} <= set(intent.entities)


def test_summary_template_cannot_run_format_tricks():
    result = QueryResult(columns=["n"], rows=[[1248]], row_count=1, truncated=False, elapsed_ms=1)
    assert summarise(result, "{value} new customers {x.__class__}") == "1,248 new customers {x.__class__}"
