# Smart Home Budget & Expense Categorizer

[![tests](https://github.com/akzholasylaiym-byte/home-budget-categorizer/actions/workflows/tests.yml/badge.svg)](https://github.com/akzholasylaiym-byte/home-budget-categorizer/actions/workflows/tests.yml)

A personal finance assistant. Upload a bank statement (Kaspi, Halyk or generic CSV, or a text PDF) and get:

1. every transaction in one schema, with personal data masked;
2. a category for each transaction (rules first, an LLM for unknown merchants, results cached);
3. a list of unusual transactions (statistics decide, the LLM only explains);
4. a next-month budget per category (recurring payments + 3-month median), with a short justification.

> CSS4007 Final Project, Narxoz University. Team: Asylaiym, Asel. Built with **Claude Code**.

| Overview | Unusual transactions | Next-month budget |
|---|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Anomalies](docs/screenshots/anomalies.png) | ![Budget](docs/screenshots/budget.png) |

*Screenshots: synthetic sample, rules-only mode (no API key).*

## Quick start (clean machine)
Requires Python 3.11+.
```bash
git clone https://github.com/akzholasylaiym-byte/home-budget-categorizer.git
cd home-budget-categorizer
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # optional: add an LLM key (Groq/Gemini) or use Ollama
pytest                             # 52 tests, no network needed
streamlit run app/main.py          # open http://localhost:8501, pick a sample in the sidebar
```
Without a key the app runs in **rules-only** mode with template explanations; everything else works.

Other commands:
```bash
python -m scripts.generate_data    # regenerate synthetic statements in data/sample and data/eval
python -m eval.run_eval            # evaluation without LLM (rules, anomalies, budget)
python -m eval.run_eval --llm      # adds LLM-only and hybrid categorization (needs .env), writes eval/llm_errors.csv
python -m scripts.check_llm        # one-command check of the LLM settings in .env
```
Windows: if `.venv\Scripts\activate` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

### Recording the backup demo video
```bash
python -m pip install playwright   # once; uses the Edge/Chrome already on the laptop
python -m scripts.record_demo      # starts the app, uploads a synthetic statement, clicks through all tabs
```
The video is saved to `demo_video/` (git-ignored). With a key in `.env` it shows hybrid mode with live LLM calls.

## How it works
```
statement.csv/pdf ─► ingestion (parse, normalize, mask) ─► categorizer ─► anomaly ─► budget ─► Streamlit
                                                           │  rules
                                                           │  cache (SQLite)
                                                           └► LLM, batches of 25, JSON only
```
| Path | Purpose |
|---|---|
| `src/ingestion` | Kaspi/Halyk/generic CSV and PDF parsers, unified schema, masking of names, phones, cards, IBAN, IIN, e-mails |
| `src/categorizer` | merchant normalization, rule dictionary, hybrid rules → cache → LLM |
| `src/llm` | client for Gemini / Groq / Ollama, prompts, SQLite merchant cache |
| `src/anomaly` | robust z-score (median/MAD), new large merchant, duplicate charge; LLM/template explanation |
| `src/budget` | recurring detection, 3-month median budget, backtest |
| `src/synthetic.py` | synthetic statements with ground truth (no real people or data) |
| `app/main.py` | Streamlit UI: upload, editable categories, charts, anomalies, budget |
| `eval/run_eval.py` | evaluation, writes `eval/results.json` |
| `tests/` | pytest; the LLM is replaced by an offline fake; run on every push by GitHub Actions |
| `scripts/` | data generator, LLM check, demo recorder |

Design rules (see [CLAUDE.md](CLAUDE.md)): the LLM never does arithmetic and never decides what is an anomaly; personal data is masked before any LLM call; each merchant goes to the LLM once (cache).

## Evaluation
Summary (details and discussion in [EVALUATION.md](EVALUATION.md)):

| Part | Result |
|---|---|
| Categorization, 235 labelled tx: rules only | accuracy 0.834, 0 LLM calls |
| Categorization: LLM only (gpt-oss-120b via Groq) | accuracy 0.65–0.73 (two runs), 2 calls; errors are local brands (ONAY, SMALL) |
| **Categorization: hybrid (rules → cache → LLM)** | **accuracy 1.000, 1 call (0 with warm cache)** |
| Anomaly detection (150 injected anomalies) | precision 0.788, recall 0.867 |
| Budget backtest, MAPE | 3-month median 37.4% vs naive 42.4% |
| Real Kaspi Gold statement (not in repo) | 77/77 transactions parsed, totals match the bank summary, 70/77 categorized by rules |

## Data
All data in `data/` is **synthetic**, produced by `src/synthetic.py`. Merchant names are real Almaty shops used only as strings; people, phones and amounts are invented. Never commit real statements (`data/private/` is git-ignored).

## Docs
- [PLAN.md](PLAN.md) · [DECISIONS.md](DECISIONS.md) · [REFLECTION.md](REFLECTION.md) · [agent-logs/](agent-logs/)
- [Proposal (EN)](docs/PROPOSAL.md) / [Proposal (KK)](docs/PROPOSAL.kk.md)

## Team and responsibilities
| Member | Part |
|---|---|
| Asylaiym | Ingestion, parsers, masking |
| Asel | Categorization, LLM integration, its evaluation |
| Asylaiym & Asel | Anomaly, budget, UI, their evaluation |

## Use of the agentic tool
Claude Code wrote most of the code from the rules in `CLAUDE.md`; we reviewed every module, ran the tests and the evaluation, and fixed what was wrong. Mistakes of the agent that we caught are listed in [DECISIONS.md](DECISIONS.md); our own view is in [REFLECTION.md](REFLECTION.md).

## Libraries
pandas, pdfplumber, Streamlit, pytest, requests, python-dotenv, ReportLab (sample PDF only). Robust z-score from Iglewicz & Hoaglin (1993).
