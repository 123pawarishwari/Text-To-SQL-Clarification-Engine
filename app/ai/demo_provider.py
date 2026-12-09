"""Offline demo provider: SCRIPTED SQL templates, not an AI model.

It lets you run and test the whole pipeline without an API key. It only understands the
example questions. Use Gemini or OpenAI for free-form questions.
"""
import re

from app.ai.provider import AIProvider, ProviderError
from app.engine.intent_detector import parse_time_range
from app.schemas import ClarificationAnswer, SQLDraft, TimeRange


def _between(column: str, period: TimeRange | None) -> str:
    # Dates come from our own date objects, never from raw user text.
    if period is None:
        return "TRUE"
    return f"{column} >= DATE '{period.start}' AND {column} < DATE '{period.end}'"


def _draft(intent: str, sql: str, template: str = "", assumptions: list[str] | None = None) -> SQLDraft:
    return SQLDraft(can_answer=True, interpreted_intent=intent, sql=" ".join(sql.split()),
                    explanation=f"Demo template: {intent}.", assumptions=assumptions or [],
                    summary_template=template)


def _days(n: str) -> TimeRange:
    return parse_time_range(f"last {int(n)} days")


def _best_customers(metric: str, period: TimeRange | None, assumptions: list[str]) -> SQLDraft:
    when = f" for {period.label}" if period else ""
    if metric == "spending":
        return _draft(f"Top 10 customers by money paid{when}", f"""
            SELECT c.customer_id, c.customer_name, SUM(p.amount) AS total_paid
            FROM customers c JOIN orders o ON o.customer_id = c.customer_id
            JOIN payments p ON p.order_id = o.order_id
            WHERE p.payment_status = 'completed' AND {_between('p.payment_date', period)}
            GROUP BY c.customer_id, c.customer_name ORDER BY total_paid DESC, c.customer_id LIMIT 10""",
                      assumptions=assumptions)
    column, expression, title, where = {
        "revenue": ("revenue", "SUM(o.total_amount)", "revenue from completed orders", "o.order_status = 'completed'"),
        "order_count": ("order_count", "COUNT(*)", "number of orders", "o.order_status <> 'cancelled'"),
        "recency": ("last_purchase", "MAX(o.order_date)", "most recent purchase", "o.order_status <> 'cancelled'"),
        "avg_order": ("avg_order_value", "ROUND(AVG(o.total_amount), 2)", "average order value", "o.order_status = 'completed'"),
    }[metric]
    return _draft(f"Top 10 customers by {title}{when}", f"""
        SELECT c.customer_id, c.customer_name, {expression} AS {column}
        FROM customers c JOIN orders o ON o.customer_id = c.customer_id
        WHERE {where} AND {_between('o.order_date', period)}
        GROUP BY c.customer_id, c.customer_name ORDER BY {column} DESC, c.customer_id LIMIT 10""",
                  assumptions=assumptions)


def _top_products(metric: str, period: TimeRange | None, assumptions: list[str]) -> SQLDraft:
    column, expression = (("units_sold", "SUM(i.quantity)") if metric == "units"
                          else ("revenue", "SUM(i.quantity * i.unit_price)"))
    return _draft(f"Top 10 products by {column.replace('_', ' ')}", f"""
        SELECT p.product_name, {expression} AS {column}
        FROM products p JOIN order_items i ON i.product_id = p.product_id
        JOIN orders o ON o.order_id = i.order_id
        WHERE o.order_status = 'completed' AND {_between('o.order_date', period)}
        GROUP BY p.product_id, p.product_name ORDER BY {column} DESC, p.product_id LIMIT 10""",
                  assumptions=assumptions)


def build(question: str, choices: dict[str, str], assume: bool = False) -> SQLDraft | None:
    """choices = {ambiguity_id: option value}. assume=True simulates a system that never asks."""
    q = question.lower()
    period = parse_time_range(q)
    label = f" {period.label}" if period else ""
    assumptions: list[str] = []

    def pick(rule_id: str, default: str, meaning: str) -> str | None:
        if rule_id in choices:
            return choices[rule_id]
        if assume:
            assumptions.append(meaning)
            return default
        return None

    if re.search(r"high[- ]value (customer|client)", q):
        metric = pick("high_value_customers", "order_count", "Assumed 'high-value' means order frequency")
        if re.search(r"by (total )?spend", q):
            metric = "spending"
        return metric and _best_customers(metric, period, assumptions)
    if re.search(r"(best|top)( \d+)? (customer|client)", q):
        if re.search(r"by (total )?revenue", q):
            metric = "revenue"
        elif re.search(r"by (number of )?orders|by order count", q):
            metric = "order_count"
        elif re.search(r"by (total )?spend", q):
            metric = "spending"
        else:
            metric = pick("best_customers", "order_count", "Assumed 'best' means highest number of orders")
        return metric and _best_customers(metric, period, assumptions)
    if re.search(r"(top|best)([- ]selling)? products?", q):
        if re.search(r"by revenue", q):
            metric = "revenue"
        elif re.search(r"by (units|quantity)", q):
            metric = "units"
        else:
            metric = pick("top_products", "units", "Assumed ranking by units sold")
        return metric and _top_products(metric, period, assumptions)
    if "recent orders" in q:
        days = pick("recent", "30", "Assumed 'recent' means the last 30 days")
        if not days:
            return None
        window = _days(days)
        return _draft(f"Orders from the {window.label}", f"""
            SELECT order_id, customer_id, order_date, order_status, total_amount FROM orders
            WHERE {_between('order_date', window)} ORDER BY order_date DESC, order_id DESC""",
                      assumptions=assumptions)
    if "successful payments" in q:
        kind = pick("successful_payments", "completed", "Assumed only completed payments")
        if not kind:
            return None
        statuses = "'completed'" if kind == "completed" else "'completed', 'partially_refunded'"
        return _draft(f"Payments with status {statuses.replace(chr(39), '')}{label}", f"""
            SELECT payment_status, COUNT(*) AS payments, SUM(amount) AS total_amount FROM payments
            WHERE payment_status IN ({statuses}) AND {_between('payment_date', period)}
            GROUP BY payment_status ORDER BY payment_status""", assumptions=assumptions)
    if re.search(r"new customers", q) and re.search(r"how many|number of", q) and period:
        return _draft(f"Count of customers who signed up {period.label}",
                      f"SELECT COUNT(*) AS new_customers FROM customers WHERE {_between('signup_date', period)}",
                      f"{{value}} new customers signed up {period.label}.")
    if re.search(r"how many customers (do we have|are there)|total (number of )?customers", q):
        return _draft("Count of all customers", "SELECT COUNT(*) AS customers FROM customers",
                      "There are {value} customers.")
    if re.search(r"revenue by month|monthly revenue", q):
        return _draft(f"Monthly revenue{label}", f"""
            SELECT TO_CHAR(order_date, 'YYYY-MM') AS month, SUM(total_amount) AS revenue FROM orders
            WHERE order_status = 'completed' AND {_between('order_date', period)}
            GROUP BY 1 ORDER BY 1""")
    if re.search(r"revenue by (product )?category", q):
        return _draft(f"Revenue by product category{label}", f"""
            SELECT p.category, SUM(i.quantity * i.unit_price) AS revenue
            FROM products p JOIN order_items i ON i.product_id = p.product_id
            JOIN orders o ON o.order_id = i.order_id
            WHERE o.order_status = 'completed' AND {_between('o.order_date', period)}
            GROUP BY p.category ORDER BY revenue DESC""")
    if re.search(r"total revenue", q):
        return _draft(f"Total revenue{label}", f"""
            SELECT SUM(total_amount) AS revenue FROM orders
            WHERE order_status = 'completed' AND {_between('order_date', period)}""",
                      f"Total revenue{label} was {{value}}.")
    if re.search(r"how many orders", q):
        return _draft(f"Count of orders{label}",
                      f"SELECT COUNT(*) AS orders FROM orders WHERE {_between('order_date', period)}",
                      f"{{value}} orders were placed{label}.")
    if re.search(r"customers by country", q):
        return _draft("Customers per country", """
            SELECT country, COUNT(*) AS customers FROM customers GROUP BY country ORDER BY customers DESC""")
    if re.search(r"payments by (payment )?method", q):
        return _draft(f"Payments per method{label}", f"""
            SELECT payment_method, COUNT(*) AS payments, SUM(amount) AS total_amount FROM payments
            WHERE {_between('payment_date', period)} GROUP BY payment_method ORDER BY payments DESC""")
    return None


class DemoProvider(AIProvider):
    name = "demo"

    def __init__(self, assume: bool = False):
        self.assume = assume

    def structured(self, system, user, output):
        raise ProviderError("The demo provider does not call a model.")

    def check_ambiguity(self, question, answers, schema_text):
        return None  # demo mode relies on the rule glossary only

    def generate_sql(self, question: str, answers: list[ClarificationAnswer], schema_text: str) -> SQLDraft:
        draft = build(question, {a.ambiguity_id: a.value for a in answers}, self.assume)
        if draft is None:
            raise ProviderError(
                "Demo mode only understands the example questions. "
                "Set AI_PROVIDER to gemini or openai (with an API key) for any question.")
        return draft
