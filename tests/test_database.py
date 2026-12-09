import pytest
from sqlalchemy import create_engine, text

from app.database.connection import DatabaseError
from app.database.executor import execute_query
from app.database.schema import describe_schema, load_schema, relevant_tables
from app.engine.result_processor import summarise


def run(engine, sql, max_rows=100):
    return execute_query(engine, sql, max_rows)


def test_execution_returns_rows(db_engine):
    assert run(db_engine, "SELECT COUNT(*) AS n FROM customers").rows == [[2000]]


def test_empty_result_is_explained(db_engine):
    result = run(db_engine, "SELECT * FROM customers WHERE city = 'Atlantis'")
    assert result.row_count == 0 and "No matching records" in summarise(result)


def test_row_limit_marks_truncation(db_engine):
    result = run(db_engine, "SELECT order_id FROM orders", max_rows=10)
    assert result.row_count == 10 and result.truncated


def test_percent_and_colon_are_literal(db_engine):
    assert run(db_engine, "SELECT 'a:b %s' AS t").rows == [["a:b %s"]]
    assert run(db_engine, "SELECT COUNT(*) FROM customers WHERE email LIKE '%@example.com'").rows == [[2000]]


@pytest.mark.parametrize("table_check", [
    "SELECT COUNT(*) FROM orders o LEFT JOIN customers c USING (customer_id) WHERE c.customer_id IS NULL",
    "SELECT COUNT(*) FROM orders o JOIN customers c USING (customer_id) WHERE o.order_date < c.signup_date",
    "SELECT COUNT(*) FROM orders o JOIN (SELECT order_id, SUM(quantity * unit_price) AS s "
    "FROM order_items GROUP BY order_id) i USING (order_id) WHERE o.total_amount <> i.s",
])
def test_seed_data_is_consistent(db_engine, table_check):
    assert run(db_engine, table_check).rows == [[0]]


def test_database_itself_blocks_writes(db_engine):
    """Even if the validator were bypassed, PostgreSQL refuses."""
    with pytest.raises(DatabaseError):
        run(db_engine, "DELETE FROM payments")
    with db_engine.connect() as conn:  # also with the read-only session setting turned off
        conn.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ WRITE"))
        conn.commit()
        with pytest.raises(Exception, match="permission denied"):
            conn.execute(text("DELETE FROM payments"))
        conn.rollback()
        conn.invalidate()


def test_slow_query_times_out(db_engine):
    with pytest.raises(DatabaseError, match="too long"):
        run(db_engine, "SELECT pg_sleep(5)")


def test_superuser_connection_is_refused(db_engine, test_db_urls):
    from sqlalchemy.engine import make_url
    admin_engine = create_engine(make_url(test_db_urls[0]).set(database="text2sql_test"))
    with admin_engine.connect() as conn:
        is_super = conn.execute(text("SELECT current_setting('is_superuser')")).scalar() == "on"
    if not is_super:
        pytest.skip("admin user is not a superuser")
    with pytest.raises(DatabaseError, match="superuser"):
        run(admin_engine, "SELECT 1")


def test_connection_failure_has_safe_message():
    engine = create_engine("postgresql+psycopg://u:secretpw@127.0.0.1:1/none",
                           connect_args={"connect_timeout": 2})
    for call in (lambda: run(engine, "SELECT 1"), lambda: load_schema(engine)):
        with pytest.raises(DatabaseError) as error:
            call()
        assert "Could not connect" in str(error.value) and "secretpw" not in str(error.value)


def test_schema_description_includes_relationships(db_engine):
    schema = load_schema(db_engine)
    text_ = describe_schema(schema, relevant_tables("successful payments"))
    assert "TABLE payments" in text_ and "order_id -> orders.order_id" in text_
    assert "partially_refunded" in text_ and "TABLE products" not in text_
