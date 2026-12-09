"""SQL Generation Layer: ask the selected provider for SQL (still untrusted)."""
from app.ai.provider import AIProvider, ProviderError
from app.schemas import ClarificationAnswer, SQLDraft


def generate_sql(provider: AIProvider, question: str, answers: list[ClarificationAnswer],
                 schema_text: str) -> SQLDraft:
    draft = provider.generate_sql(question, answers, schema_text)
    if not draft.can_answer or not draft.sql.strip():
        raise ProviderError(draft.explanation or "This question cannot be answered from the database.")
    return draft
