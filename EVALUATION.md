# Evaluation

Reproduce: `python -m eval.run_eval` (and `--llm` for the LLM rows). Raw numbers: `eval/results.json`.
All datasets are synthetic, with labels produced by the generator (`src/synthetic.py`), so the ground truth is exact.

## 1. Categorization
Dataset: `data/eval/labeled_transactions.csv`, 235 transactions over 3 months, 16 categories, a different random seed from the demo files. 39 of them (17%) come from merchants that the rule dictionary does not know (e.g. AIRBA FRESH, YANDEX EDA, HELIOS AZS, GOOGLE ONE) — this is the part where the LLM is supposed to help.

Model: `openai/gpt-oss-120b` on Groq (free tier), temperature 0, batches of 25 merchants, JSON only. Run on 20 Dec 2026.

| Method | Accuracy | Macro-F1 | LLM calls | rules / cache / LLM / fallback |
|---|---|---|---|---|
| Rules only | 0.834 | 0.926 | 0 | 196 / 0 / 0 / 39 |
| LLM only | 0.651 / 0.728 (two runs) | 0.847 / 0.861 | 2 | 0 / 0 / 235 / 0 |
| **Hybrid (empty cache)** | **1.000** | **1.000** | **1** | 196 / 0 / 39 / 0 |
| Hybrid (warm cache) | 1.000 | 1.000 | 0 | 196 / 39 / 0 / 0 |

Findings:
- **Hybrid is the best method.** Rules handle 83% of transactions for free and were never wrong on this set (196/196). The LLM only sees the 12 unknown merchants, in one call, and labelled all of them correctly (AIRBA FRESH → Groceries, YANDEX EDA → Food Delivery, HELIOS AZS → Transport, …). Accuracy goes from 0.834 to 1.000.
- **The cache works:** on the second run the same merchants come from SQLite and the LLM is not called at all.
- **LLM alone is worse than rules alone** (0.651 on 19 Dec, 0.728 on 20 Dec: the model's answers vary a little between runs even at temperature 0). We first guessed that masked transfers ("ПЕРЕВОД" without the amount sign) were the problem. The error analysis (`eval/llm_errors.csv`, 20 Dec run) shows the guess was **wrong**:

  | True | Predicted by LLM | Transactions | Merchant |
  |---|---|---|---|
  | Transport | Cafes & Restaurants | 43 | ONAY (Almaty transit card) |
  | Groceries | Shopping | 18 | SMALL (grocery chain) |
  | Income | Transfers | 3 | ПЕРЕВОД ОТ (incoming transfer) |

  Almost all errors (61 of 64) are **local Kazakhstan brands the model does not know**; the transfer problem explains only 3. The rule dictionary contains exactly this local knowledge, which is why hybrid (rules first, LLM only for unknown merchants) beats both.
- Caveats: the set is synthetic and small (12 unknown merchants), so 1.000 is optimistic; on real statements with messier merchant strings we expect lower accuracy. The LLM answer can also vary slightly between runs.

## 2. Anomaly detection
10 synthetic 6-month statements; in each we injected 5 spikes (×6–10 the normal amount at a known merchant), 5 duplicate charges (same or next day) and 5 large purchases at new merchants: 150 anomalies in total.

| Method | Precision | Recall | TP | FP | FN |
|---|---|---|---|---|---|
| Median/MAD + new merchant + duplicate | 0.788 | 0.867 | 130 | 35 | 20 |

Errors:
- Most misses are duplicated 200 ₸ bus fares (ONAY). A fare charged twice in a day is normal, so the detector ignores repeated fixed amounts on purpose; such duplicates cannot be told apart without more information (time of day, terminal ID).
- Most false positives (22 of 35) are first purchases at rare but legitimate merchants (an electronics store, an online course), flagged by the new-merchant rule. This is the price of catching new-merchant fraud; the threshold (2× category median) is a parameter.

## 3. Budget (backtest)
10 synthetic 8-month statements; for each month from the 4th on, we predict every category total from earlier months only (5 test months × 10 statements).

| Method | MAPE % | WAPE % |
|---|---|---|
| Naive (last month) | 42.4 | 29.3 |
| 3-month median | 37.4 | 26.1 |

The 3-month median beats the naive baseline on both metrics. MAPE is high for small categories with rare purchases (Entertainment, Education), which is why we also report WAPE (error weighted by spend).

## 4. Check on a real statement
Besides the synthetic sets, we ran the app on one real Kaspi Gold PDF statement of a team member (one month, 20.11.26–20.12.26). The statement is personal data, so it is **not** in the repository; only the results are reported here.

| Check | Result |
|---|---|
| Transactions parsed | 77 of 77 |
| Totals vs the bank's own summary on page 2 | match to the tiyn: opening 88,00 ₸ + income 316 377,95 ₸ − expenses 315 917,42 ₸ = closing **548,53 ₸**, as printed by the bank |
| Categorized by rules | 70 of 77; the other 7 (charity funds, a small sole trader, a generic "Магазин", the annual card fee, a tax refund pair) are left for the LLM in hybrid mode |
| Personal data | names after «Перевод» and «Пополнение» are masked before any LLM call |
| Anomaly flags | 0 (one month of history; the new-merchant rule needs 30 days) |

How the check was done: the bank prints a summary (opening balance, income, expenses by type, closing balance) above the transaction table. We compared our totals with it. The first run was 11 001,44 ₸ short; that is how we found that a foreign purchase cell (`- 11 001,44 ₸ (- 23,20 USD)`) broke the amount parser (DECISIONS #10–11).

Limits: one statement of one person; no hand labels for categories, so we report coverage by rules, not accuracy. The LLM part on this statement was checked only by looking at the result in the app.

## Discussion / limitations
- Synthetic data: labels are exact but the data is cleaner than real statements (the real-statement check in section 4 found two parser bugs the synthetic tests missed). Real Kaspi/Halyk exports may differ in columns; the parser rejects unknown formats with a clear error.
- The PDF parser handles text PDFs with one table; scanned PDFs would need OCR.
- Masking is regex-based: it removes names after transfer words, phones, cards, IBANs, IINs and e-mails, but not every name (for example a landlord's surname inside a merchant string). In hybrid mode such rows are usually matched by rules and never sent to the LLM.
- The LLM output is validated: anything outside the 16 categories or not valid JSON becomes `Other`, and the error is counted.
