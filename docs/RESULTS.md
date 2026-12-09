# Results

Measured on 2026-12-08, Linux, PostgreSQL 16. Reproduce with `python -m pytest -v` and `python -m scripts.evaluate`.

**Not measured:** no live Gemini or OpenAI call was made (no API keys were available). Nothing below describes model quality.

## 1. Automated tests: 99 passed, 0 failed, 0 skipped
| File | Tests | Covers |
|---|---|---|
| test_clarification.py | 20 | clear and ambiguous questions, follow-ups, AI clarification handling |
| test_sql_validator.py | 35 | valid SQL, rejected SQL, row limit |
| test_database.py | 12 | execution, empty result, permissions, timeout, connection errors, data integrity |
| test_pipeline.py | 19 | end to end, AI failure, database down, time ranges |
| test_providers.py | 13 | real Gemini/OpenAI SDKs against a **local fake server**: parsing, 401/429/500, bad output |

Full output: [test_output.txt](test_output.txt).

## 2. Clarification detection (rules only)
Question: should the system ask or not?

| Dataset | n | Accuracy | Precision | Recall | Missed | False alarms |
|---|---|---|---|---|---|---|
| Development (`data/eval_dev.json`) | 30 | 96.7% | 100% | 93.3% | 1 | 0 |
| Independent (`data/eval_independent.json`) | 40 | **72.5%** | 100% | **45.0%** | 11 | 0 |

- The development set was written by the same author as the rules, so it is optimistic.
- The independent set was written by a separate AI agent that was told not to read the project. Rules were not changed after seeing the results. Its labels are one analyst-style judgement, not user research, and it is not a human-written benchmark.
- Examples missed: "Show me sales by city.", "What's our revenue growth?", "List the customers we've lost."
- Reading: when the rules ask, it was justified in these sets; they often stay silent when they should ask.

If you tune the rules using the independent set, it stops being independent. Write a new one.

## 3. SQL execution success
Demo provider (scripted templates), clear questions only:

| Dataset | Clear questions | Executed | No template |
|---|---|---|---|
| Development | 15 | 10 | 5 |
| Independent | 20 | 2 | 18 |

All 12 generated queries passed validation and executed. This measures **template coverage and pipeline wiring**, not Text-to-SQL ability. Execution success also does not mean the answer is correct.

## 4. Without vs With clarification
How many of the 10 rows from the fixed guess also appear in the top 10 for what the user meant:

| Question | Guess | User meant | Shared |
|---|---|---|---|
| Last month's best customers | most orders | revenue | 2/10 |
| | | total spending | 2/10 |
| | | recency | 1/10 |
| | | order count | 10/10 |
| High-value customers | most orders | total spending | 8/10 |
| | | average order value | 0/10 |
| | | order frequency | 10/10 |
| Top-selling products | units | revenue | 4/10 |
| | | units | 10/10 |

This shows how much the **meaning** changes the answer on this synthetic data. The guesses and SQL are scripted, so it is not evidence about how often a real model guesses wrong. Ties (many customers with 3 orders last month) are broken by customer id and affect the counts.

## 5. To measure the AI
```powershell
python -m scripts.evaluate --provider gemini
```
This writes `data/eval_results_gemini.json` with rules + AI detection and real SQL execution success. It makes roughly 80 API calls, so check your quota. Increase `--delay` if you see error 429. Questions with AI errors are excluded from detection totals and counted in `ai_errors`; report that number too.

Then check each generated query by hand and record how many answers are **correct**. That is the number interviewers care about.

## 6. Limitations
- Small datasets: one question moves accuracy by 2.5 to 3.3 points.
- No gold-standard result sets, so SQL correctness is unmeasured.
- English only. No user study. Windows setup steps have not been run on a Windows machine.
