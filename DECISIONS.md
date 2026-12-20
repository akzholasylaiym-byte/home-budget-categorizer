# Decisions

Important decisions, and the places where the agent was wrong and how it was noticed.
<!-- Add your own entries: what YOU decided or rejected while reviewing the code. -->

## Design decisions
| Decision | Why | Alternative rejected |
|---|---|---|
| Hybrid categorization: rules → cache → LLM | Rules are free and on our set never wrong (196/196 correct); the LLM is needed only for the 17% unknown merchants | LLM for everything: more calls, slower, hits free limits |
| Batches of 25 merchants, JSON only, validated against the 16 categories | One call per batch; an invalid answer cannot break the pipeline | Free-text answers parsed with regex |
| Cache by normalized merchant (SQLite) | The same shop appears every month; second run needs 0 calls | No cache |
| Mask before building the merchant string | Guarantees that the LLM prompt never sees names/phones/cards | Mask only in the prompt function (easy to forget) |
| Anomalies decided by statistics, LLM only explains | Explainable, reproducible, no hallucinated "fraud" | Ask the LLM "is this suspicious?" |
| Robust z-score (median/MAD), not mean/std | One huge purchase does not hide itself by inflating the std | Mean ± 3σ, IQR |
| Budget = recurring + 3-month median of variable spending | Rent/subscriptions are known exactly; median ignores one-off months | Mean of all months; naive last month (worse in backtest) |
| Synthetic data with generated labels | No real personal data in the repo (course rule); exact ground truth | Our own statements (privacy) |
| Default provider Groq/Gemini free tier, Ollama possible | Free; configurable through `.env` | Paid OpenAI API |

## Where the agent was wrong
| # | What the agent did | How it was noticed | Fix |
|---|---|---|---|
| 1 | Parsed dates with `pd.to_datetime(dayfirst=True)`: ISO dates `2026-06-01` became **6 January** | Printing the parsed generic CSV: dates started in January although the data starts in June | `parse_dates` tries explicit formats; test `test_parse_dates_iso_is_not_dayfirst` |
| 2 | Sorted with the default (unstable) sort in `normalize`, so rows with the same date were shuffled and no longer matched their labels | Rules-only accuracy came out 0.60 and the error list showed nonsense pairs like "COFFEEDAY → Transport" | `kind="stable"`; accuracy became 0.834 |
| 3 | Duplicate rule flagged every second 200 ₸ ONAY bus fare: 36 "anomalies" on a normal statement | Ran the pipeline on the Kaspi sample and read the flags | Ignore merchant+amount pairs repeated more than 3 times (fixed prices) |
| 4 | Amount rule compared a purchase with the whole category, so normal MAGNUM purchases looked huge next to cheap SMALL ones | Same run: 9 MAGNUM/GALMART flags at ~4× | Compare with the same merchant when it has ≥5 purchases, require > 3× median |
| 5 | `robust_z` returned 0 when MAD = 0, so a 1 500 ₸ charge among 200 ₸ fares was never flagged | Breakdown of missed injected anomalies: 15 misses at ONAY | Fall back to mean absolute deviation; recall 0.82 → 0.87 |
| 6 | Rule keywords "ALMATY SU" and "ERC" | Review: merchant normalization removes "ALMATY", and "ERC" is a substring of "COMMERCE" | Removed |
| 7 | Person-name regex with a global IGNORECASE also matched ordinary lower-case words after "от" | Review of the regex; test `test_masking_keeps_merchants` | Case-insensitive only for the keyword part |

## Repository clean-up
- Removed `lab05_harness.ipynb` (a notebook from another course's lab, committed by mistake from Colab).

## Found while running on Windows
| # | What happened | How it was noticed | Fix |
|---|---|---|---|
| 8 | The placeholder text from `.env` instructions (Cyrillic) was sent as the API key; `requests` crashed with `UnicodeEncodeError: 'latin-1'` and the whole UI showed a traceback | First run with a Groq key on our laptop | `valid_key()` rejects non-ASCII/placeholder keys (rules-only mode instead), and every provider error becomes `LLMError`, so the app falls back instead of crashing; test `test_placeholder_key_disables_llm` |
| 9 | First LLM request worked, the next ones failed with `SSLError: self-signed certificate in certificate chain`, so the LLM evaluation silently fell back to rules (LLM accuracy 0.026) | `eval --llm` showed LLM calls but 0 LLM categories; `scripts/check_llm.py` printed the real error. Cause: HTTPS inspection on our laptop (antivirus) adds its own root certificate, which Windows trusts but Python's `certifi` does not | `truststore` makes Python use the Windows certificate store (verification stays on; we did not disable SSL checks); network errors and 429 are retried twice; errors are now printed by the evaluation |
| 10 | The PDF parser took the header of the **first** table on the page and applied it to every table. A real Kaspi Gold PDF starts with a summary table (3 columns) before the transactions, so uploading our own statement failed with `3 columns passed, passed data had 5 columns` | First test with a real statement in the app; our synthetic PDF had only one table, so the tests never saw this | The parser now looks for a row that matches a known header in any table, ignores summary tables, drops empty columns, glues wrapped lines to the previous transaction, and falls back to line-by-line text parsing when the PDF has no detectable tables; tests with a summary table, wrapped rows, a repeated header and the text fallback |
| 11 | On our own Kaspi Gold statement one purchase was silently dropped: the amount cell of a foreign purchase reads `- 11 001,44 ₸ (- 23,20 USD)`, and `parse_amount` glued both numbers into an invalid one. Names after «Пополнение» were not masked, the letter Ə was not recognised, Avtobys/Zara/Kaspi shop/Claude subscription were unknown, and almost every shop was flagged as "new" because the statement covers one month | We compared our totals with the bank's own summary on page 2 of the statement: income matched, expenses were 11 001,44 ₸ short | `parse_amount` takes the first number only; masking covers «Пополнение» and Ə; rules for common Kazakhstan merchants; the new-merchant rule needs 30 days of history. Now 77/77 transactions, totals match the bank summary to the tiyn (closing balance 548,53 ₸). The statement itself is not in the repository (personal data) |
