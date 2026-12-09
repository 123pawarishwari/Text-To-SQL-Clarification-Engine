"""The business glossary: DATA that describes ambiguous language.

To teach the engine a new ambiguity, add a Rule here. No engine code changes needed.
  trigger  - regex that suggests the ambiguity
  resolved - regex meaning the user already said what they mean (so do not ask)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    ambiguity: str
    question: str
    options: tuple[tuple[str, str], ...]  # (value, label)
    trigger: str
    resolved: str | None = None


_GAP = r"(?:\s+[\w'-]+){0,3}?\s+"  # up to three words in between
_METRIC = (r"\bby\s+(total\s+|number of\s+|order\s+|average\s+)?"
           r"(revenue|spend|spending|amount|orders?|count|frequency|units?|quantity|value|price|recency)"
           r"|based on|in terms of|ranked by|measured by|most (orders|revenue|units)")

RULES: tuple[Rule, ...] = (
    Rule(
        id="best_customers",
        ambiguity="'Best' customers can be measured in several ways.",
        question="How would you like to define the best customers?",
        options=(("revenue", "Highest revenue generated (value of completed orders)"),
                 ("order_count", "Highest number of orders"),
                 ("spending", "Highest total spending (money actually paid)"),
                 ("recency", "Most recent purchases")),
        trigger=rf"\b(best|top|greatest|biggest|loyal|loyalest|most (important|valuable|loyal)){_GAP}(customers?|clients?|buyers?)\b",
        resolved=_METRIC,
    ),
    Rule(
        id="high_value_customers",
        ambiguity="'High-value' does not say which measure of value to use.",
        question="What should make a customer high-value?",
        options=(("spending", "Total spending"), ("order_count", "Order frequency"),
                 ("avg_order", "Average order value")),
        trigger=r"\b(high[- ]value|vip|premium|valuable)\s+(customers?|clients?|buyers?)\b",
        resolved=_METRIC,
    ),
    Rule(
        id="top_products",
        ambiguity="Products can be ranked by quantity or by money.",
        question="How should products be ranked?",
        options=(("units", "Units sold"), ("revenue", "Revenue")),
        trigger=rf"\b(top|best|most popular|popular|leading|hottest)([- ]selling)?{_GAP}(products?|items?)\b|\b(best|top)[- ]?sellers?\b",
        resolved=_METRIC,
    ),
    Rule(
        id="best_group",
        ambiguity="'Best' or 'top' groups need a metric.",
        question="Which measure should the ranking use?",
        options=(("revenue", "Revenue"), ("order_count", "Number of orders"),
                 ("units", "Units sold")),
        trigger=rf"\b(top|best|strongest|worst|weakest){_GAP}(city|cities|countr(y|ies)|categor(y|ies)|months?)\b",
        resolved=_METRIC,
    ),
    Rule(
        id="recent",
        ambiguity="'Recent' does not specify a time window.",
        question="How far back should 'recent' go?",
        options=(("7", "Last 7 days"), ("30", "Last 30 days"), ("90", "Last 90 days")),
        trigger=r"\b(recent|recently|lately|latest|newest)\b",
        resolved=r"\b(recent|latest|newest|last|past)\s+\d+\b|\d+\s+(most\s+)?(recent|latest|newest)"
                 r"|(last|past|this|previous)\s+(week|month|quarter|year)|\bin 20\d\d\b"
                 r"|\b(each|per|every)\b.*\b(latest|recent)\b|most recent (order|purchase|payment)\b",
    ),
    Rule(
        id="vague_period",
        ambiguity="The time range is incomplete.",
        question="Which time period do you mean?",
        options=(("30", "Last 30 days"), ("90", "Last 90 days"), ("365", "Last 365 days")),
        trigger=r"\b(last|past) (few|couple of)\b|\ba while\b|\bsome time\b|\bthese days\b|\bnowadays\b",
    ),
    Rule(
        id="successful_payments",
        ambiguity="Partially refunded payments may or may not count as successful.",
        question="Which payments count as successful?",
        options=(("completed", "Completed payments only"),
                 ("completed_partial", "Completed and partially refunded payments")),
        trigger=r"\b(successful|succeeded|successfully paid)\b",
        resolved=r"\bcompleted\b|partially[ _]refunded",
    ),
    Rule(
        id="active_customers",
        ambiguity="'Active' or 'inactive' depends on a time window.",
        question="Within how many days must a customer have ordered to count as active?",
        options=(("30", "30 days"), ("90", "90 days"), ("180", "180 days")),
        trigger=r"\b(active|inactive|churned|dormant|lapsed)\b",
        resolved=r"\b\d+\s+days\b|(last|this|previous) (week|month|quarter|year)",
    ),
    Rule(
        id="large_orders",
        ambiguity="No amount is given for what counts as a large order.",
        question="What order value counts as large?",
        options=(("5000", "Above 5,000"), ("10000", "Above 10,000"), ("25000", "Above 25,000")),
        trigger=r"\b(large|big|high[- ]value|expensive)\s+orders?\b",
        resolved=r"(above|over|more than|greater than|at least)\s+[\d,]+",
    ),
    Rule(
        id="performance",
        ambiguity="No business metric is named.",
        question="Which metric would you like to see?",
        options=(("revenue", "Revenue"), ("order_count", "Number of orders"),
                 ("new_customers", "New customers")),
        trigger=r"\bperform(ing|ance)?\b|\bhow (are|is|did) (we|the business|business|sales)\b|\bhow('s| is) business\b",
        resolved=_METRIC + r"|revenue|number of orders|new customers",
    ),
)
