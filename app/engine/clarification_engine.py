"""Clarification Engine (the main feature).

Two detectors, in order:
  1. Rules  - the business glossary. Instant, free, same answer every time.
  2. AI     - for ambiguities the glossary does not know (skipped in demo mode).
The engine asks one question at a time and never repeats an answered one.
"""
import re

from app.ai.provider import AIProvider
from app.engine.ambiguity_rules import RULES, Rule
from app.schemas import Clarification, ClarificationAnswer, Option

MAX_ROUNDS = 3  # never keep a user stuck in follow-up questions


class ClarificationEngine:
    def __init__(self, rules: tuple[Rule, ...] = RULES):
        self.rules = rules

    def check_rules(self, question: str, answers: list[ClarificationAnswer]) -> Clarification | None:
        answered = {a.ambiguity_id for a in answers}
        covered: list[tuple[int, int]] = []  # text already claimed by an earlier, more specific rule
        for rule in self.rules:
            match = re.search(rule.trigger, question, re.I)
            if not match:
                continue
            start, end = match.span()
            if any(start < e and s < end for s, e in covered):
                continue
            covered.append((start, end))
            if rule.id in answered:
                continue
            if rule.resolved and re.search(rule.resolved, question, re.I):
                continue
            return Clarification(
                ambiguity_id=rule.id, term=match.group(0), ambiguity=rule.ambiguity,
                question=rule.question,
                options=[Option(value=v, label=l) for v, l in rule.options], source="rules")
        return None

    def check_ai(self, question: str, answers: list[ClarificationAnswer],
                 provider: AIProvider, schema_text: str) -> Clarification | None:
        result = provider.check_ambiguity(question, answers, schema_text)
        if result is None or not result.needs_clarification:
            return None
        options = list(dict.fromkeys(o.strip()[:200] for o in result.options if o.strip()))[:4]
        if len(options) < 2 or not result.question.strip():
            return None  # not a usable question, so do not block the user
        term = result.term.strip()[:80] or "question"
        ambiguity_id = ("ai_" + re.sub(r"\W+", "_", term.lower()))[:60]
        if ambiguity_id in {a.ambiguity_id for a in answers}:
            return None
        return Clarification(
            ambiguity_id=ambiguity_id, term=term, ambiguity=result.ambiguity,
            question=result.question,
            options=[Option(value=f"option_{i}", label=o) for i, o in enumerate(options, 1)],
            source="ai")
