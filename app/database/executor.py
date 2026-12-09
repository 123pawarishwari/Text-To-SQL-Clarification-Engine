"""Query Execution Layer. Only validated SQL should reach this module."""
import time
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import exc, text
from sqlalchemy.engine import Engine

from app.database.connection import DatabaseError
from app.schemas import QueryResult


def _json_safe(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value if isinstance(value, (int, float, str, bool, type(None))) else str(value)


def execute_query(engine: Engine, sql: str, max_rows: int) -> QueryResult:
    started = time.perf_counter()
    try:
        with engine.connect() as conn:
            # Refuse to run AI-written SQL with an all-powerful account.
            if conn.execute(text("SELECT current_setting('is_superuser')")).scalar() == "on":
                raise DatabaseError("DATABASE_URL uses a superuser. Use the read-only user.")
            # no_parameters: '%' and ':' in the SQL (e.g. LIKE 'A%') stay literal.
            cursor = conn.execution_options(no_parameters=True).exec_driver_sql(sql)
            columns = list(cursor.keys())
            rows = cursor.fetchmany(max_rows + 1)
            conn.rollback()  # nothing is ever committed
    except exc.OperationalError as e:
        if getattr(e.orig, "sqlstate", None) == "57014":
            raise DatabaseError("The query took too long and was cancelled.") from e
        raise DatabaseError("Could not connect to PostgreSQL. Is the server running?") from e
    except exc.SQLAlchemyError as e:
        reason = str(getattr(e, "orig", e)).splitlines()[0]
        raise DatabaseError(f"PostgreSQL rejected the query: {reason}") from e

    return QueryResult(
        columns=columns,
        rows=[[_json_safe(v) for v in row] for row in rows[:max_rows]],
        row_count=min(len(rows), max_rows),
        truncated=len(rows) > max_rows,
        elapsed_ms=round((time.perf_counter() - started) * 1000, 1),
    )
