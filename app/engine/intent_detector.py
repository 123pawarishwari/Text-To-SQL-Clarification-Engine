"""Intent Detection Layer: a small, predictable reading of what the question asks for."""
import re
from datetime import date, timedelta

from app.database.schema import relevant_tables
from app.schemas import Intent, TimeRange

# Only clear commands to change data. "Add up revenue" or "Create a list" must still work.
# This is a friendly early message, not the security control (the validator and DB are).
WRITE_REQUEST = re.compile(
    r"^\s*(please\s+|can you\s+|could you\s+)?"
    r"((delete|drop|truncate|alter|insert|update|grant)\b"
    r"|(remove|add|create|change)\s+(a\s+|an\s+|the\s+|all\s+)?(new\s+)?"
    r"(table|column|record|row|customer|order|payment|product)s?\b)", re.I)


def parse_time_range(text: str, today: date | None = None) -> TimeRange | None:
    """Turn phrases like 'last month' or 'last 30 days' into [start, end) dates."""
    today = today or date.today()
    tomorrow = today + timedelta(days=1)
    month_start = today.replace(day=1)
    q = text.lower()

    if m := re.search(r"(?:last|past|previous) (\d{1,4}) days?", q):
        n = int(m.group(1))
        return TimeRange(label=f"last {n} days", start=today - timedelta(days=n - 1), end=tomorrow)
    if re.search(r"(last|previous) month", q):
        previous_end = month_start - timedelta(days=1)
        return TimeRange(label="last month", start=previous_end.replace(day=1), end=month_start)
    if "this month" in q:
        return TimeRange(label="this month", start=month_start, end=tomorrow)
    if re.search(r"(last|previous) year", q):
        return TimeRange(label="last year", start=date(today.year - 1, 1, 1), end=date(today.year, 1, 1))
    if "this year" in q:
        return TimeRange(label="this year", start=date(today.year, 1, 1), end=tomorrow)
    return None


def detect_intent(question: str, today: date | None = None) -> Intent:
    q = question.lower()
    if re.search(r"how many|number of|count", q):
        action = "count"
    elif re.search(r"average|avg|mean", q):
        action = "average"
    elif re.search(r"\b(top|best|highest|most|lowest|worst|least)\b", q):
        action = "rank"
    elif re.search(r"total|sum|how much|revenue", q):
        action = "sum"
    else:
        action = "list"
    return Intent(action=action, entities=relevant_tables(question),
                  time_range=parse_time_range(question, today),
                  is_write_request=bool(WRITE_REQUEST.search(question)))
