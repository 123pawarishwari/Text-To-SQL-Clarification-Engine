import openai
from pydantic import ValidationError

from app.ai.provider import AIProvider, ProviderError, T


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str, timeout_seconds: int = 30,
                 base_url: str | None = None, max_retries: int = 1):
        if not api_key:
            raise ProviderError("OPENAI_API_KEY is not set in .env.")
        self.model = model
        self.client = openai.OpenAI(api_key=api_key, timeout=timeout_seconds,
                                    base_url=base_url, max_retries=max_retries)

    def structured(self, system: str, user: str, output: type[T]) -> T:
        try:
            response = self.client.responses.parse(
                model=self.model, instructions=system, input=user, text_format=output)
        except openai.APIStatusError as e:
            raise ProviderError(f"OpenAI API error {e.status_code}. Check the key, model name and credit.") from e
        except openai.OpenAIError as e:
            raise ProviderError(f"Could not reach OpenAI ({type(e).__name__}).") from e
        except ValidationError as e:
            raise ProviderError("The AI returned an incomplete or malformed answer. Try again.") from e
        if response.output_parsed is None:  # refusal or truncated output
            raise ProviderError("OpenAI did not return a usable answer.")
        return response.output_parsed
