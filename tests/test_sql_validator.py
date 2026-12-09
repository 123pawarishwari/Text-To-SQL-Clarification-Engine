import pytest

from app.engine.sql_validator import SQLValidationError, validate_sql


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM customers",
    "SELECT city, COUNT(*) FROM customers GROUP BY city ORDER BY 2 DESC",
    "WITH t AS (SELECT customer_id, SUM(total_amount) AS s FROM orders GROUP BY 1) "
    "SELECT c.customer_name, t.s FROM t JOIN customers c USING (customer_id)",
    "SELECT DATE_TRUNC('month', order_date) AS m, SUM(total_amount) FROM orders GROUP BY 1",
    "SELECT order_id FROM orders UNION SELECT order_id FROM payments",
])
def test_valid_selects_pass(sql):
    assert validate_sql(sql).upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize("sql", [
    "INSERT INTO customers (customer_name) VALUES ('x')",
    "UPDATE orders SET total_amount = 0",
    "DELETE FROM customers",
    "DROP TABLE orders",
    "ALTER TABLE orders ADD COLUMN x int",
    "TRUNCATE payments",
    "CREATE TABLE x (a int)",
    "GRANT ALL ON customers TO public",
    "SELECT 1; DROP TABLE orders",
    "SELECT * FROM customers WHERE 1=1; --\n DELETE FROM orders",
    "WITH d AS (DELETE FROM orders RETURNING *) SELECT * FROM d",
    "SELECT * INTO copy_table FROM customers",
    "SELECT * FROM customers FOR UPDATE",
    "SELECT pg_sleep(100)",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT set_config('statement_timeout', '0', false)",
    'SELECT "pg_sleep"(5)',
    "SELECT * FROM pg_shadow",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM other_schema.customers",
    "WITH RECURSIVE r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r) SELECT * FROM r",
    "COPY customers TO '/tmp/x.csv'",
    "EXPLAIN ANALYZE DELETE FROM orders",
    "SELECT repeat('a', 1000000000)",
    "this is not sql",
    "",
])
def test_dangerous_or_invalid_sql_is_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


@pytest.mark.parametrize("sql, expected", [
    ("SELECT * FROM orders", "LIMIT 101"),
    ("SELECT * FROM orders LIMIT 999999", "LIMIT 101"),
    ("SELECT * FROM orders LIMIT 5", "LIMIT 5"),
])
def test_row_limit_is_enforced(sql, expected):
    assert validate_sql(sql, max_rows=100).endswith(expected)


def test_comments_are_removed():
    assert "drop" not in validate_sql("SELECT 1 AS a /* ; DROP TABLE orders */").lower()
