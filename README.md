# Text-to-SQL with Intelligent Clarification Engine

Ask a company database questions in plain English. When a question is ambiguous, the app asks what you mean **before** it writes any SQL.

## 1. Overview and problem
Business users cannot write SQL, and basic Text-to-SQL tools silently guess. "Show me last month's best customers" can mean most revenue, most orders, most money paid or most recent purchase. Each gives a different list, and the guess looks just as confident as a correct answer.

## 2. Why it is useful
- The user, not the model, decides what a business word means.
- The interpretation, assumptions and SQL are visible, so answers can be checked.
- AI-written SQL is treated as untrusted: parsed, allow-listed and run by a read-only user.

## 3. Key features
- Reusable clarification engine: a business glossary (rules) plus an AI check for everything else
- Gemini and OpenAI providers, switchable in `.env` or the sidebar
- Offline **demo** provider (scripted SQL, not AI) to try the app without a key
- Pydantic structured outputs
- SELECT-only validation, function and table allow-lists, row limit, timeout
- Streamlit dashboard: clarification, SQL, table, chart, summary, history, comparison view

## 4. Technology
Python 3.11+, FastAPI, Pydantic, PostgreSQL, SQLAlchemy, Psycopg, sqlglot, google-genai, openai, Streamlit, Pandas, pytest.

## 5. Architecture
```mermaid
flowchart LR
  U[User] --> S[Streamlit] --> A[FastAPI] --> C{Ambiguous?}
  C -- yes --> Q[Ask user] --> S
  C -- no --> G[SQL generation<br/>Gemini / OpenAI / demo]
  G --> V{Validator}
  V -- unsafe --> X[Reject]
  V -- safe --> D[(PostgreSQL<br/>read-only user)]
  D --> R[Summary] --> S
```
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/RESULTS.md](docs/RESULTS.md), [docs/LEARNING_GUIDE.md](docs/LEARNING_GUIDE.md)

## 6. Database schema
```mermaid
erDiagram
  CUSTOMERS ||--o{ ORDERS : places
  ORDERS ||--o{ ORDER_ITEMS : contains
  PRODUCTS ||--o{ ORDER_ITEMS : appears_in
  ORDERS ||--o{ PAYMENTS : paid_by
  CUSTOMERS { int customer_id PK
    string customer_name
    string email UK
    date signup_date
    string city
    string country }
  ORDERS { int order_id PK
    int customer_id FK
    date order_date
    string order_status
    decimal total_amount }
  PAYMENTS { int payment_id PK
    int order_id FK
    date payment_date
    string payment_status
    string payment_method
    decimal amount }
  PRODUCTS { int product_id PK
    string product_name
    string category
    decimal price }
  ORDER_ITEMS { int order_item_id PK
    int order_id FK
    int product_id FK
    int quantity
    decimal unit_price }
```
Synthetic data: 3 years ending on the day you seed; 2,000 customers, 60 products, 12,000 orders.

## 7. Workflow
1. User asks a question.
2. Write requests ("delete ...") are refused.
3. Glossary rules look for ambiguity.
4. Relevant schema is read; with Gemini/OpenAI, the model also checks for ambiguity.
5. If ambiguous, the user picks an option (at most 3 rounds).
6. The model returns intent, SQL and explanation as a Pydantic object.
7. The validator checks the SQL and adds a row limit.
8. PostgreSQL runs it as a read-only user.
9. The app shows a summary, table and chart. Result rows are never sent to the AI.

## 8. Example
**Input:** How many new customers signed up last month?
**Output:** "62 new customers signed up last month." (sample data seeded on 2026-12-08, demo provider; your number depends on your seed date)

## 9. Without vs With clarification
| | Without | With |
|---|---|---|
| "best" | guessed (demo: most orders) | user is asked |
| If the user meant revenue | wrong ranking, no warning | ranked by revenue |
| Cost | one step | one extra click |

Measured on the sample data: the guessed top 10 shared only **2 of 10** customers with the revenue top 10. Clarification reduces ambiguity; it does not guarantee correct SQL.

## 10. Installation (Windows, PowerShell)
**Step 1. Install** [Python 3.11 or newer](https://www.python.org/downloads/windows/) (tick "Add to PATH"), [PostgreSQL 16 or newer](https://www.postgresql.org/download/windows/) and [Git](https://git-scm.com/download/win).

**Step 2. Configure PostgreSQL.** During the installer, set a password for the `postgres` user and keep port `5432`. Remember the password. You do not need to create tables by hand.

**Step 3. Create the environment** (in the project folder):
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
# If activation is blocked, run this once, then activate again:
# Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

## 11. Environment configuration
In `.env`:

| Variable | What to put |
|---|---|
| `DATABASE_ADMIN_URL` | replace `YOUR_POSTGRES_PASSWORD` with your installer password |
| `DATABASE_URL` | replace `choose_a_password`; the setup script creates this read-only user |
| `AI_PROVIDER` | `demo`, `gemini` or `openai` |
| `GEMINI_API_KEY` | your Gemini key |
| `OPENAI_API_KEY` | your OpenAI key |

Use only letters and digits in passwords. Characters such as `@ : / #` break the URL unless encoded.

**Gemini key:** open [Google AI Studio](https://aistudio.google.com/apikey), sign in, choose *Create API key*. A free tier is listed on the [pricing page](https://ai.google.dev/gemini-api/docs/pricing); free-tier data may be used to improve Google's products, so use only the synthetic data.

**OpenAI key:** open [platform.openai.com/api-keys](https://platform.openai.com/api-keys), choose *Create new secret key*. API use is billed separately from ChatGPT and needs credit.

Model names change often. If you get an error 404, set `GEMINI_MODEL` or `OPENAI_MODEL` to a current model from the provider's list.

## 12. Run
```powershell
python -m scripts.setup_database
uvicorn app.main:app --reload
```
Open a **second** terminal:
```powershell
.\venv\Scripts\Activate.ps1
streamlit run app/frontend/streamlit_app.py
```
App: http://localhost:8501 · API docs: http://127.0.0.1:8000/docs

Restart both after editing `.env`. To rebuild the sample data: `python -m scripts.setup_database --reset`.

## 13. Screenshots
Captured from the demo provider.

![Home and clarification](docs/screenshots/02-clarification.png)
![Result](docs/screenshots/03-result.png)
![Comparison](docs/screenshots/04-comparison.png)

To retake: run the app, press `Win + Shift + S`, and save into `docs/screenshots/`.

## 14. Testing
```powershell
python -m pytest -v
python -m scripts.evaluate
python -m scripts.evaluate --provider gemini
```
Database tests create their own `text2sql_test` database and a `t2sql_test_reader` user. They are **skipped** if PostgreSQL is unreachable, so check the summary says no skips. Actual output: [docs/test_output.txt](docs/test_output.txt).

## 15. Limitations and future work
- Live Gemini and OpenAI calls have **not** been run or measured yet.
- Rules alone caught 9 of 20 ambiguous questions in an independent test set.
- Valid SQL can still answer the wrong question. Read the interpretation and SQL.
- No login, rate limiting or per-user permissions. Run locally only. The model-written SQL can read any column of the five tables, including email.
- Partial refund amounts are not stored.
- History is lost when the browser session ends.
- Future: retry SQL once using the database error, a larger evaluation with expected result sets, saved business definitions per user, authentication, Docker.

## Publish to GitHub
Create an empty repository on GitHub, then:
```powershell
git init
git add .
git status          # confirm .env is NOT listed
git commit -m "Text-to-SQL with clarification engine"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/text-to-sql-clarification-engine.git
git push -u origin main
```
