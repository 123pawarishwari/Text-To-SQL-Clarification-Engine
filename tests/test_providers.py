"""Run the REAL Gemini and OpenAI SDKs against a local fake server.

This checks our request/response/error handling without keys or cost.
It does not test the quality of any model's answers.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.ai.gemini_provider import GeminiProvider
from app.ai.openai_provider import OpenAIProvider
from app.ai.provider import ProviderError, get_provider
from app.config import Settings
from tests.conftest import make_draft

DRAFT = make_draft("SELECT 1").model_dump_json()


class FakeAPI:
    def __init__(self):
        self.status, self.text, self.requests = 200, DRAFT, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append((self.path, body))
                if fake.status != 200:
                    reply = {"error": {"code": fake.status, "message": "nope", "status": "X"}}
                elif "generateContent" in self.path:
                    reply = {"candidates": [{"content": {"role": "model",
                             "parts": [{"text": fake.text}]}, "finishReason": "STOP"}]}
                else:
                    reply = {"id": "resp_1", "object": "response", "created_at": 0,
                             "model": "m", "status": "completed", "parallel_tool_calls": True,
                             "tool_choice": "auto", "tools": [], "output": [{
                                 "id": "msg_1", "type": "message", "role": "assistant",
                                 "status": "completed", "content": [{
                                     "type": "output_text", "text": fake.text, "annotations": []}]}]}
                data = json.dumps(reply).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def api(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    fake = FakeAPI()
    yield fake
    fake.server.shutdown()


def build(name, url):
    if name == "gemini":
        return GeminiProvider("test-key", "gemini-test", 5, base_url=url)
    return OpenAIProvider("test-key", "openai-test", 5, base_url=url + "/v1", max_retries=0)


@pytest.mark.parametrize("name", ["gemini", "openai"])
def test_structured_output_round_trip(api, name):
    draft = build(name, api.url).generate_sql("How many?", [], "TABLE customers")
    assert draft.sql == "SELECT 1"
    path, body = api.requests[0]
    sent = json.dumps(body)
    assert "How many?" in sent and "summary_template" in sent  # question and schema were sent


@pytest.mark.parametrize("name", ["gemini", "openai"])
@pytest.mark.parametrize("status", [401, 429, 500])
def test_api_errors_become_provider_errors(api, name, status):
    api.status = status
    with pytest.raises(ProviderError, match=str(status)):
        build(name, api.url).generate_sql("q", [], "s")


@pytest.mark.parametrize("name", ["gemini", "openai"])
def test_malformed_answer_is_rejected(api, name):
    api.text = '{"sql": '
    with pytest.raises(ProviderError):
        build(name, api.url).generate_sql("q", [], "s")


@pytest.mark.parametrize("name", ["gemini", "openai"])
def test_missing_key(name):
    settings = Settings(_env_file=None, gemini_api_key="", openai_api_key="")
    with pytest.raises(ProviderError, match="API_KEY"):
        get_provider(name, settings)


def test_unknown_provider():
    with pytest.raises(ProviderError, match="Unknown"):
        get_provider("other", Settings(_env_file=None))
