"""Connects the layers in order. This file is the application workflow."""
import logging

from sqlalchemy.engine import Engine

from app.ai.provider import AIProvider, ProviderError
from app.database.connection import DatabaseError
from app.database.executor import execute_query
from app.database.schema import describe_schema, load_schema
from app.engine.clarification_engine import MAX_ROUNDS, ClarificationEngine
from app.engine.intent_detector import detect_intent
from app.engine.result_processor import summarise
from app.engine.sql_generator import generate_sql
from app.engine.sql_validator import SQLValidationError, validate_sql
from app.schemas import QueryRequest, QueryResponse

log = logging.getLogger(__name__)


def run(request: QueryRequest, provider: AIProvider, engine: Engine, max_rows: int = 500,
        clarifier: ClarificationEngine | None = None) -> QueryResponse:
    clarifier = clarifier or ClarificationEngine()
    question = request.question.strip()
    response = QueryResponse(status="error", question=question, provider=provider.name)

    def fail(kind: str, message: str, status: str = "error") -> QueryResponse:
        response.status, response.error_type, response.error = status, kind, message
        log.warning("%s failure: %s", kind, message)
        return response

    def ask(clarification) -> QueryResponse:
        response.status = "needs_clarification"
        response.clarification_required = True
        response.clarification = clarification
        return response

    intent = detect_intent(question)
    if intent.is_write_request:
        return fail("input", "This application is read-only. It cannot change data.", "rejected")

    may_ask = request.use_clarification and len(request.answers) < MAX_ROUNDS
    try:
        if may_ask and (found := clarifier.check_rules(question, request.answers)):
            return ask(found)

        schema = load_schema(engine)
        # Clarification answers can change which tables matter, so include them.
        context = " ".join([question] + [a.label for a in request.answers])
        response.tables_used = detect_intent(context).entities
        schema_text = describe_schema(schema, response.tables_used)

        if may_ask and (found := clarifier.check_ai(question, request.answers, provider, schema_text)):
            return ask(found)

        # The AI gets the full schema for SQL, so a keyword miss cannot hide a table.
        draft = generate_sql(provider, question, request.answers, describe_schema(schema, list(schema)))
        response.interpreted_intent = draft.interpreted_intent
        response.explanation = draft.explanation
        response.assumptions = draft.assumptions
        response.sql = draft.sql

        response.sql = validate_sql(draft.sql, max_rows)
        response.result = execute_query(engine, response.sql, max_rows)
    except ProviderError as e:
        return fail("ai", str(e))
    except SQLValidationError as e:
        return fail("validation", str(e), "rejected")
    except DatabaseError as e:
        return fail("database", str(e))

    response.summary = summarise(response.result, draft.summary_template)
    response.status = "success"
    return response
