"""SQL Validation Layer. The AI's SQL is untrusted text until it passes here.

We parse it into a syntax tree and ALLOW only what we recognise. Then we run the SQL
re-generated from that tree, so what was checked is what executes.
"""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.database.models import ALLOWED_TABLES

MAX_SQL_LENGTH = 5000

# Functions that analytics queries need. Anything else (pg_sleep, pg_read_file,
# set_config, dblink, ...) is rejected because it is not on the list.
ALLOWED_FUNCTIONS = {
    "ABS", "AGE", "AND", "ARRAY_AGG", "AVG", "CASE", "CAST", "CEIL", "COALESCE", "CONCAT",
    "COUNT", "CUME_DIST", "CURRENT_DATE", "CURRENT_TIMESTAMP", "DATE", "DATE_PART",
    "DATE_TRUNC", "DENSE_RANK", "EXISTS", "EXTRACT", "FIRST_VALUE", "FLOOR", "GREATEST",
    "IF", "LAG", "LAST_VALUE", "LEAD", "LEAST", "LENGTH", "LOWER", "MAKE_DATE", "MAX", "MIN",
    "NOW", "NTILE", "NULLIF", "OR", "PERCENTILE_CONT", "PERCENT_RANK", "RANK", "ROUND",
    "ROW_NUMBER", "STRING_AGG", "SUBSTRING", "SUM", "TIMESTAMP_TRUNC", "TIME_TO_STR",
    "TO_CHAR", "TRIM", "UPPER",
}

FORBIDDEN_NODES = tuple(
    getattr(exp, name) for name in (
        "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable",
        "Grant", "Revoke", "Command", "Into", "Lock", "Set", "Copy", "Transaction", "Commit",
        "Rollback", "Pragma", "Use",
    ) if hasattr(exp, name)
)


class SQLValidationError(Exception):
    pass


def _function_name(node: exp.Func) -> str:
    name = node.name if isinstance(node, exp.Anonymous) else node.sql_name()
    return name.upper()


def validate_sql(sql: str, max_rows: int = 500) -> str:
    """Return safe SQL (with a row limit) or raise SQLValidationError."""
    if not sql or not sql.strip():
        raise SQLValidationError("The SQL is empty.")
    if len(sql) > MAX_SQL_LENGTH:
        raise SQLValidationError("The SQL is too long.")
    if "\x00" in sql:
        raise SQLValidationError("The SQL contains an illegal character.")
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except (SqlglotError, RecursionError) as e:
        raise SQLValidationError("The SQL could not be parsed.") from e

    if len(statements) != 1:
        raise SQLValidationError("Exactly one SQL statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        raise SQLValidationError("Only SELECT queries are allowed.")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise SQLValidationError(f"Forbidden operation: {type(node).__name__.upper()}.")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise SQLValidationError("Recursive queries are not allowed.")
        if isinstance(node, exp.Func) and _function_name(node) not in ALLOWED_FUNCTIONS:
            raise SQLValidationError(f"Function not allowed: {_function_name(node)}.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise SQLValidationError("Table functions are not allowed.")
        if table.db.lower() not in ("", "public") or table.catalog:
            raise SQLValidationError("Only the company tables may be queried.")
        name = table.name.lower()
        if name not in ALLOWED_TABLES and not (name in cte_names and not table.db):
            raise SQLValidationError(f"Unknown or restricted table: {name}.")

    # Enforce the row limit. +1 lets the executor tell the user the result was cut off.
    limit = tree.args.get("limit")
    value = limit.args.get("expression") if isinstance(limit, exp.Limit) else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= max_rows):
        tree = tree.limit(max_rows + 1)

    return tree.sql(dialect="postgres", comments=False)
