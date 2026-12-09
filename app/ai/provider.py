"""The AI interface. The rest of the app only knows these two methods."""
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.ai import prompts
from app.config import Settings
from app.schemas import AIAmbiguityCheck, ClarificationAnswer, SQLDraft

T = TypeVar("T", bound=BaseModel)

PROVIDERS = ("demo", "gemini", "openai")


class ProviderError(Exception):
    """Any AI failure, with a message that is safe to show to users."""


class AIProvider(ABC):
    name: str

    @abstractmethod
    def structured(self, system: str, user: str, output: type[T]) -> T:
        """Call the model and return a validated Pydantic object."""

    def check_ambiguity(self, question: str, answers: list[ClarificationAnswer],
                        schema_text: str) -> AIAmbiguityCheck | None:
        return self.structured(prompts.AMBIGUITY_SYSTEM,
                               prompts.user_message(question, answers, schema_text),
                               AIAmbiguityCheck)

    def generate_sql(self, question: str, answers: list[ClarificationAnswer],
                     schema_text: str) -> SQLDraft:
        return self.structured(prompts.SQL_SYSTEM,
                               prompts.user_message(question, answers, schema_text), SQLDraft)


def parse_output(text: str | None, output: type[T]) -> T:
    try:
        return output.model_validate_json(text or "")
    except ValidationError as e:
        raise ProviderError("The AI returned an incomplete or malformed answer. Try again.") from e


def get_provider(name: str, settings: Settings) -> AIProvider:
    # Imports are inside the branches so only the chosen SDK is loaded.
    if name == "demo":
        from app.ai.demo_provider import DemoProvider
        return DemoProvider()
    if name == "gemini":
        from app.ai.gemini_provider import GeminiProvider
        return GeminiProvider(settings.gemini_api_key.get_secret_value(),
                              settings.gemini_model, settings.ai_timeout_seconds)
    if name == "openai":
        from app.ai.openai_provider import OpenAIProvider
        return OpenAIProvider(settings.openai_api_key.get_secret_value(),
                              settings.openai_model, settings.ai_timeout_seconds)
    raise ProviderError(f"Unknown AI provider '{name}'. Use one of: {', '.join(PROVIDERS)}.")
