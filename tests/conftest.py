"""Shared fixtures. Database tests build their own database (text2sql_test), never yours."""
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.ai.provider import AIProvider
from app.config import get_settings
from app.schemas import AIAmbiguityCheck, SQLDraft


@pytest.fixture(scope="session")
def test_db_urls():
    admin = get_settings().database_admin_url.get_secret_value()
    if not admin:
        pytest.skip("DATABASE_ADMIN_URL not set")
    app_url = make_url(admin).set(username="t2sql_test_reader", password="test_only_password",
                                  database="text2sql_test")
    return admin, app_url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def db_engine(test_db_urls):
    import psycopg
    from sqlalchemy import exc

    from scripts.setup_database import setup
    admin, app_url = test_db_urls
    try:
        setup(admin, app_url, reset=True, end=date.today())
    except (psycopg.OperationalError, exc.OperationalError):
        pytest.skip("PostgreSQL is not reachable")
    engine = create_engine(app_url, connect_args={
        "options": "-c statement_timeout=2000 -c default_transaction_read_only=on"})
    yield engine
    engine.dispose()


def make_draft(sql: str, **changes) -> SQLDraft:
    values = dict(can_answer=True, interpreted_intent="test", sql=sql, explanation="test",
                  assumptions=[], summary_template="")
    return SQLDraft(**{**values, **changes})


class FakeProvider(AIProvider):
    """Stands in for Gemini/OpenAI so tests are fast, free and repeatable."""
    name = "fake"

    def __init__(self, sql="SELECT COUNT(*) AS total FROM customers", ambiguity=None, error=None):
        self.sql, self.ambiguity, self.error = sql, ambiguity, error
        self.calls = []

    def structured(self, system, user, output):
        self.calls.append((output, user))
        if self.error:
            raise self.error
        if output is AIAmbiguityCheck:
            return self.ambiguity or AIAmbiguityCheck(
                needs_clarification=False, term="", ambiguity="", question="", options=[])
        return make_draft(self.sql)
