"""Result Processing Layer: turn rows into a sentence. No data is sent to the AI."""
from app.schemas import QueryResult


def _fmt(value) -> str:
    if isinstance(value, bool) or value is None:
        return str(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _label(column: str) -> str:
    return column.replace("_", " ")


def summarise(result: QueryResult, template: str = "") -> str:
    if result.row_count == 0 or all(v is None for v in result.rows[0]) and result.row_count == 1:
        return "No matching records were found. Try a wider time range or a different filter."
    if result.row_count == 1 and len(result.columns) == 1:
        value = _fmt(result.rows[0][0])
        if "{value}" in template:
            return template.replace("{value}", value)  # replace(), not format(): template is AI text
        return f"{_label(result.columns[0]).capitalize()}: {value}."
    pairs = list(zip(result.columns, result.rows[0]))
    readable = [(c, v) for c, v in pairs if not c.endswith("_id")] or pairs  # ids mean little to people
    first = ", ".join(f"{_label(c)}: {_fmt(v)}" for c, v in readable)
    shown = f"{result.row_count:,} row{'s' if result.row_count != 1 else ''} returned"
    if result.truncated:
        shown = f"Showing the first {result.row_count:,} rows (more exist)"
    return f"{shown}. First row - {first}."
