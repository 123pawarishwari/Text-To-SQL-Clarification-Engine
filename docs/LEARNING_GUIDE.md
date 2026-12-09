# Learning guide

Read in this order. Run the "try it" step after each phase.

| Phase | Read | Key idea | Try it |
|---|---|---|---|
| 1. Setup | `config.py`, `schemas.py` | Secrets come from `.env`; layers talk through Pydantic models | `SecretStr` keeps keys out of printed logs |
| 2. Database | `database/models.py`, `seed.py`, `scripts/setup_database.py` | Keys and CHECK constraints keep data valid; parents are inserted first | open the tables in pgAdmin |
| 3. Safety | `engine/sql_validator.py`, `database/executor.py` | Allow what is known, reject the rest | `pytest tests/test_sql_validator.py -v` |
| 4. AI | `ai/provider.py`, then Gemini and OpenAI | One interface, so switching provider changes nothing else | `pytest tests/test_providers.py -v` |
| 5. Clarification | `engine/ambiguity_rules.py`, `clarification_engine.py` | Ambiguity knowledge is data; the engine is generic | add the rule below |
| 6. Workflow | `pipeline.py`, `main.py` | Each failure type has a clear status | try `/docs` in the browser |
| 7. UI | `frontend/streamlit_app.py` | Streamlit reruns the script, so state lives in `session_state` | use the History tab |

## Exercise: add your own ambiguity
Add this inside `RULES` in `ambiguity_rules.py`:
```python
    Rule(
        id="cheap_products",
        ambiguity="'Cheap' has no price limit.",
        question="What price counts as cheap?",
        options=(("500", "Under 500"), ("1000", "Under 1,000")),
        trigger=r"\b(cheap|affordable)\b",
        resolved=r"(under|below|less than)\s+\d+",
    ),
```
Restart the API and ask "Show cheap products". The question appears in any provider; answering it needs Gemini or OpenAI, because demo mode has no template for it.

## Interview questions to practise
1. **Why not let the model query the database?** Its output is untrusted. It only returns text; my code validates and executes.
2. **What if the validator has a bug?** The database user still cannot write.
3. **Why rules and AI both?** Rules are consistent and free; they had 45% recall on the independent set, so the AI covers new phrasing.
4. **Does a successful query mean a correct answer?** No. That is why intent and SQL are shown.
5. **What would you improve first?** Measure SQL correctness against expected results.
6. **How do you avoid annoying users?** Skip the question when the metric or window is already stated, never repeat one, stop after three rounds.

Explain only what you have run and understood yourself.
