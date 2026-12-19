# Plan

Our plan before coding was the approved proposal (`docs/PROPOSAL.md`, 11 Nov) together with `CLAUDE.md`. This file turns it into a task list; it was added on 17 Dec, after the main build session.

## Goal
A local Streamlit app: upload a bank statement → categories → unusual transactions → next-month budget. The AI feature is LLM categorization of unknown merchants (hybrid with rules) plus LLM explanations; it is measured against a labelled set.

## Architecture
- One schema for all formats: `date, amount, description, balance` (+ `merchant, category`). Amount < 0 = expense.
- Pipeline of independent modules: `ingestion → categorizer → anomaly → budget → app`. Each module is a pure function on a DataFrame, so it can be tested alone.
- LLM behind one small client (`src/llm`) with three providers; tests use a fake client, so `pytest` needs no network or key.
- Arithmetic and decisions in code; the LLM only labels merchants and writes text.

## Tasks (one module per agent session)
| # | Task | Owner | Done when |
|---|---|---|---|
| 1 | Synthetic data generator with ground truth; Kaspi, Halyk, generic CSV and a PDF | Asylaiym | files in `data/sample`, labelled set in `data/eval` |
| 2 | Parsers + format detection + amount/date parsing | Asylaiym | all 4 samples parse, tests pass |
| 3 | Masking of personal data | Asylaiym | tests prove names/phones/cards/IBAN/IIN do not leak |
| 4 | Rules + merchant normalization | Asel | rules-only accuracy measured |
| 5 | LLM client, prompts, JSON parsing, SQLite cache | Asel | fake-LLM tests pass |
| 6 | Hybrid categorizer (rules → cache → batched LLM) | Asel | LLM receives only unknown, masked merchants |
| 7 | Anomaly detection + explanation | together | precision/recall on injected anomalies |
| 8 | Budget + backtest | together | MAPE vs naive baseline |
| 9 | Streamlit UI | together | runs on every sample without errors |
| 10 | Evaluation script, EVALUATION.md, README from a clean clone | together | `pytest` and `eval.run_eval` run from scratch |

## Evaluation plan
- Categorization: accuracy, macro-F1, number of LLM calls; rules vs LLM vs hybrid.
- Anomalies: inject spikes, duplicates, new merchants; precision and recall.
- Budget: backtest each month from earlier months; MAPE and WAPE vs last-month baseline.

## Risks
- Free LLM limits → batch 25 merchants per call, cache by merchant, rules-only fallback.
- Messy PDFs → text PDFs with one table only; CSV first.
- Privacy → mask before any LLM call, synthetic data only in the repo.
