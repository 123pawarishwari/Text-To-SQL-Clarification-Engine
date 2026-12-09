# Technical decisions

## 1. Clarification = glossary rules first, then the AI
- **Decision:** `ambiguity_rules.py` holds business terms as data. If no rule matches, the model is asked.
- **Reason:** common business words get the same options every time, with no API cost. New terms need one entry, not new code.
- **Alternatives:** AI only (flexible, but can vary between runs); rules only (predictable, but misses new phrasing).
- **Trade-offs:** the glossary needs upkeep. Rules alone had 45% recall on the independent set, so the AI layer matters; its accuracy is not yet measured.

## 2. Pydantic structured outputs
- **Decision:** the model must return `AIAmbiguityCheck` or `SQLDraft`.
- **Reason:** code can branch on fields instead of parsing prose; bad answers fail loudly.
- **Alternatives:** free text with regex; LangChain parsers.
- **Trade-offs:** guarantees shape, not truth. A well-formed answer can hold wrong SQL.

## 3. Parse and allow-list SQL, backed by a read-only role
- **Decision:** validate the sqlglot syntax tree; run as a `SELECT`-only user.
- **Reason:** keyword blocking misses things such as a `DELETE` inside a CTE or a dangerous function in a `SELECT`.
- **Alternatives:** keyword blacklist; trusting the prompt; database role only.
- **Trade-offs:** the allow-list may reject a legitimate function (add it after review). sqlglot is not PostgreSQL's own parser, so the database role stays essential.

## Smaller choices
| Choice | Over | Why | Cost |
|---|---|---|---|
| FastAPI | Flask | built-in Pydantic validation and API docs | slightly more to learn |
| PostgreSQL | SQLite | roles, statement timeout, realistic SQL | needs a server |
| Template summaries | AI summaries | data stays private, numbers cannot be invented | plainer wording |
| Demo provider | key required | run and test offline | covers only scripted questions |
