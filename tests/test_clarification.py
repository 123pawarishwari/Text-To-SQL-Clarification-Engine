import pytest

from app.engine.ambiguity_rules import Rule
from app.engine.clarification_engine import ClarificationEngine
from app.schemas import AIAmbiguityCheck, ClarificationAnswer
from tests.conftest import FakeProvider

engine = ClarificationEngine()


def answer(clarification, index=0):
    option = clarification.options[index]
    return ClarificationAnswer(ambiguity_id=clarification.ambiguity_id, term=clarification.term,
                               value=option.value, label=option.label)


@pytest.mark.parametrize("question", [
    "How many new customers signed up last month?",
    "What was total revenue last year?",
    "Show the top 10 customers by revenue this year.",
    "Show top-selling products by units sold.",
    "Show the 20 most recent orders.",
    "Show completed payments last month.",
    "List orders above 10000.",
    "How many customers are in Pune?",
])
def test_clear_questions_are_not_interrupted(question):
    assert engine.check_rules(question, []) is None


@pytest.mark.parametrize("question, ambiguity_id", [
    ("Show me last month's best customers.", "best_customers"),
    ("Show me recent orders.", "recent"),
    ("Find high-value customers.", "high_value_customers"),
    ("Show successful payments.", "successful_payments"),
    ("Show top-selling products.", "top_products"),
    ("Which are our best cities?", "best_group"),
    ("List inactive customers.", "active_customers"),
])
def test_ambiguous_questions_trigger_clarification(question, ambiguity_id):
    found = engine.check_rules(question, [])
    assert found and found.ambiguity_id == ambiguity_id
    assert len(found.options) >= 2


def test_answered_ambiguity_is_not_asked_again():
    first = engine.check_rules("Show top-selling products.", [])
    assert engine.check_rules("Show top-selling products.", [answer(first)]) is None


def test_two_ambiguities_are_asked_one_at_a_time():
    question = "Show the best customers recently."
    first = engine.check_rules(question, [])
    second = engine.check_rules(question, [answer(first)])
    assert (first.ambiguity_id, second.ambiguity_id) == ("best_customers", "recent")
    assert engine.check_rules(question, [answer(first), answer(second)]) is None


def test_engine_accepts_new_rules_without_code_changes():
    rule = Rule(id="cheap", ambiguity="a", question="How cheap?", trigger=r"\bcheap\b",
                options=(("100", "Under 100"), ("500", "Under 500")))
    assert ClarificationEngine((rule,)).check_rules("Show cheap products", []).ambiguity_id == "cheap"


def test_ai_can_detect_ambiguity_the_rules_do_not_know():
    provider = FakeProvider(ambiguity=AIAmbiguityCheck(
        needs_clarification=True, term="big spenders", ambiguity="No threshold",
        question="What counts as big?", options=["Over 50,000", "Top 10%"]))
    found = engine.check_ai("Who are the big spenders?", [], provider, "schema")
    assert found.source == "ai" and [o.label for o in found.options] == ["Over 50,000", "Top 10%"]
    assert engine.check_ai("Who are the big spenders?", [answer(found)], provider, "schema") is None


def test_unusable_ai_clarification_is_ignored():
    provider = FakeProvider(ambiguity=AIAmbiguityCheck(
        needs_clarification=True, term="x", ambiguity="x", question="?", options=["only one"]))
    assert engine.check_ai("question", [], provider, "schema") is None
