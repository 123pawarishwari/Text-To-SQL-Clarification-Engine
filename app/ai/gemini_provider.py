from google import genai
from google.genai import errors, types

from app.ai.provider import AIProvider, ProviderError, T, parse_output


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_seconds: int = 30,
                 base_url: str | None = None):
        if not api_key:
            raise ProviderError("GEMINI_API_KEY is not set in .env.")
        self.model = model
        # google-genai expects the timeout in milliseconds
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_seconds * 1000, base_url=base_url))

    def structured(self, system: str, user: str, output: type[T]) -> T:
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_json_schema=output.model_json_schema()),
            )
            text = response.text
        except errors.APIError as e:
            raise ProviderError(f"Gemini API error {e.code}. Check the key, model name and quota.") from e
        except Exception as e:  # network errors, timeouts
            raise ProviderError(f"Could not reach Gemini ({type(e).__name__}).") from e
        return parse_output(text, output)
