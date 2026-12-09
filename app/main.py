"""FastAPI backend. Run:  uvicorn app.main:app --reload"""
from fastapi import FastAPI, HTTPException

from app import pipeline
from app.ai.demo_provider import DemoProvider
from app.ai.provider import PROVIDERS, ProviderError, get_provider
from app.config import get_settings
from app.database.connection import DatabaseError, get_engine
from app.database.schema import load_schema
from app.schemas import QueryRequest, QueryResponse

app = FastAPI(title="Text-to-SQL with Intelligent Clarification Engine")


@app.get("/health")
def health():
    try:
        load_schema(get_engine())
    except DatabaseError as e:
        raise HTTPException(503, str(e))
    return {"status": "ok"}


@app.get("/providers")
def providers():
    s = get_settings()
    ready = ["demo"]
    if s.gemini_api_key.get_secret_value():
        ready.append("gemini")
    if s.openai_api_key.get_secret_value():
        ready.append("openai")
    return {"default": s.ai_provider, "available": ready, "supported": list(PROVIDERS)}


@app.post("/query", response_model=QueryResponse)
def query(request: QueryRequest):
    """Stateless: the client sends the question plus any clarification answers so far."""
    s = get_settings()
    name = request.provider or s.ai_provider
    try:
        provider = get_provider(name, s)
        # Demo mode only: "without clarification" must guess, as a naive system would.
        if isinstance(provider, DemoProvider):
            provider.assume = not request.use_clarification
        engine = get_engine()
    except (ProviderError, DatabaseError) as e:
        kind = "ai" if isinstance(e, ProviderError) else "database"
        return QueryResponse(status="error", question=request.question, provider=name,
                             error_type=kind, error=str(e))
    return pipeline.run(request, provider, engine, s.max_rows)
