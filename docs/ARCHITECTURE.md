# Architecture

```mermaid
flowchart TB
  subgraph UI[Frontend]
    I[streamlit_app.py]
  end
  subgraph API[Backend]
    M[main.py] --> P[pipeline.py]
  end
  subgraph Engine
    ID[intent_detector] 
    CE[clarification_engine<br/>+ ambiguity_rules]
    SG[sql_generator]
    SV[sql_validator]
    RP[result_processor]
  end
  subgraph AI
    PR[provider] --> GE[Gemini]
    PR --> OA[OpenAI]
    PR --> DE[Demo templates]
  end
  subgraph DB[Database]
    SC[schema.py] --> PG[(PostgreSQL)]
    EX[executor.py] --> PG
  end
  I -- HTTP JSON --> M
  P --> ID & CE & SG & SV & RP
  P --> SC & EX
  CE --> PR
  SG --> PR
```

## Layers
| Layer | File | Job |
|---|---|---|
| A. Input | `frontend/streamlit_app.py`, `main.py` | Receive the question; Pydantic limits its length |
| B. Schema understanding | `database/schema.py` | Read tables, types, foreign keys; pick relevant tables |
| C. Intent detection | `engine/intent_detector.py` | Action, tables, time range, write requests |
| D. Clarification | `engine/clarification_engine.py`, `ambiguity_rules.py` | Decide whether to ask, and what |
| E. SQL generation | `engine/sql_generator.py`, `ai/` | Get structured SQL from a provider |
| F. Validation | `engine/sql_validator.py` | Allow only safe SELECT statements |
| G. Execution | `database/executor.py` | Run read-only with timeout and row cap |
| H. Result processing | `engine/result_processor.py` | Rows to a sentence |
| I. Frontend | `frontend/streamlit_app.py` | Clarification, SQL, table, chart, history |

Two files go beyond the requested layout: `schemas.py` (shared data contracts) and `pipeline.py` (the workflow, testable without a web server).

**Schema selection:** the narrowed table list is used for the ambiguity check and shown in the UI. SQL generation gets all five tables, because the schema is small and a keyword miss would cause wrong SQL.

**Intent detection** is deliberately simple keyword logic. The final interpreted intent shown to the user comes from the SQL provider.

## Data flow
The API is stateless. The client sends `question` + `answers`. A reply is one of `needs_clarification`, `success`, `rejected`, `error`.

```mermaid
sequenceDiagram
  actor U as User
  participant S as Streamlit
  participant P as FastAPI pipeline
  participant M as AI model
  participant V as Validator
  participant D as PostgreSQL
  U->>S: Show me last month's best customers
  S->>P: POST /query
  P->>P: Glossary rule matches "best customers"
  P-->>S: needs_clarification + options
  U->>S: Highest revenue
  S->>P: POST /query with the answer
  P->>D: Read schema
  P->>M: Question + schema + answer (ambiguity check)
  M-->>P: No further ambiguity
  P->>M: Question + schema + answer (SQL)
  M-->>P: SQLDraft (structured)
  P->>V: Untrusted SQL
  V-->>P: Safe SQL with LIMIT
  P->>D: Execute as read-only user
  D-->>P: Rows
  P-->>S: Summary, rows, SQL
```

## How the AI interacts with the database
**It does not.** The model has no connection, credentials or tools. It receives the question, today's date, table structure, allowed status values and clarification answers. It returns text. It never receives result rows.

## Safety layers
1. **Validator:** one statement; SELECT only; no write nodes, `SELECT INTO`, row locks or recursive CTEs; table and function allow-lists; maximum length. The SQL that runs is regenerated from the checked syntax tree.
2. **PostgreSQL permissions:** the app user has `SELECT` on five tables and no write grants. This is the real boundary.
3. **Session settings:** read-only transactions, statement timeout, rollback after every query, superuser refused.
4. **Row cap:** enforced in the SQL and again when fetching.
5. **Injection:** user text is never concatenated into SQL by the application; seed and lookup values are bound parameters. Prompt injection can influence what the model writes, which is why layers 1 to 4 do not depend on the model.

The timeout limits one query, not how many are sent. There is no rate limit.
