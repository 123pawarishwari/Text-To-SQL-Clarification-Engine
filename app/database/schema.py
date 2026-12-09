"""Schema Understanding Layer: read tables/columns/relationships and pick the relevant ones."""
import re

from sqlalchemy import exc, inspect
from sqlalchemy.engine import Engine

from app.database.connection import DatabaseError
from app.database.models import (ALLOWED_TABLES, ORDER_STATUSES, PAYMENT_METHODS,
                                 PAYMENT_STATUSES)

KEYWORDS = {
    "customers": r"customer|client|buyer|sign(ed)?[ -]?up|city|cities|countr",
    "orders": r"order|revenue|sales|spend|spent|purchase|bought|active|inactive",
    "payments": r"payment|paid|pay\b|upi|card|refund|collect|spend|spending|spent",
    "products": r"product|item|categor|selling|sold|units",
    "order_items": r"product|item|categor|selling|sold|units",
}

VALUE_HINTS = {
    "order_status": ORDER_STATUSES,
    "payment_status": PAYMENT_STATUSES,
    "payment_method": PAYMENT_METHODS,
}


def load_schema(engine: Engine) -> dict:
    """Return {table: {columns: [(name, type)], foreign_keys: [...]}} from the live database."""
    try:
        inspector = inspect(engine)
        existing = set(inspector.get_table_names(schema="public"))
        schema = {}
        for table in ALLOWED_TABLES:
            if table not in existing:
                continue
            schema[table] = {
                "columns": [(c["name"], str(c["type"])) for c in inspector.get_columns(table)],
                "foreign_keys": [
                    (fk["constrained_columns"][0], fk["referred_table"], fk["referred_columns"][0])
                    for fk in inspector.get_foreign_keys(table)
                ],
            }
    except exc.SQLAlchemyError as e:
        raise DatabaseError("Could not connect to PostgreSQL. Is the server running?") from e
    if not schema:
        raise DatabaseError("No tables found. Run: python -m scripts.setup_database")
    return schema


def relevant_tables(question: str) -> list[str]:
    """Keyword match, then add the tables needed to join the matches. Falls back to all."""
    q = question.lower()
    found = {t for t, pattern in KEYWORDS.items() if re.search(pattern, q)}
    if not found:
        return list(ALLOWED_TABLES)
    if "payments" in found:
        found.add("orders")  # payments only reach customers through orders
    if "order_items" in found:
        found.add("orders")
    if "customers" in found and found & {"products", "order_items"}:
        found.update({"orders", "order_items"})
    return sorted(found)


def describe_schema(schema: dict, tables: list[str]) -> str:
    lines = []
    for table in tables:
        if table not in schema:
            continue
        info = schema[table]
        lines.append(f"TABLE {table}")
        for name, col_type in info["columns"]:
            hint = VALUE_HINTS.get(name)
            values = f"  -- one of: {', '.join(hint)}" if hint else ""
            lines.append(f"  {name} {col_type}{values}")
        for column, ref_table, ref_column in info["foreign_keys"]:
            lines.append(f"  FOREIGN KEY {column} -> {ref_table}.{ref_column}")
    return "\n".join(lines)
