# Reflection

## 1. What we delegated to the agent
We wrote the proposal (EN and KK) and the rules in `CLAUDE.md` ourselves: the stack, the unified schema, "mask before any LLM call", "statistics decide, the LLM only explains", "a test for every function". The first commit had only this scaffold; all modules were empty.

The main build was delegated to Claude (Anthropic) in one long agent session on 17 December. We gave it the repository, the course requirements and our proposal and asked for a working product. The agent planned the modules, wrote the code (parsers, masking, hybrid categorizer, anomaly detector, budget, Streamlit UI), wrote a synthetic data generator, 45 pytest tests (43 in the first session, 2 added with the LLM fixes) and the evaluation script, and ran all of them in its own workspace before handing the code over. It also drafted README, EVALUATION.md, PLAN.md and DECISIONS.md.

What we did ourselves: ran the project on our own Windows laptop in VS Code, set up the Python environment, got a Groq API key, ran the LLM evaluation, asked for UI changes when the first interface looked boring, checked the results in the browser, and reviewed the code and committed it.

The LLM part was finished in a second, shorter session on 19–20 December. Asel's first `eval --llm` run gave LLM-only accuracy 0.026, which was obviously wrong. We brought the error back to the agent; together we found that the requests were failing on our laptop (see section 2) and the evaluation had silently fallen back to rules. After the fix Asel re-ran the evaluation with `openai/gpt-oss-120b` on Groq: rules only 0.834, LLM only 0.651 (0.728 in a second run), hybrid 1.000 with one LLM call, and 0 calls with a warm cache. These are the numbers in `EVALUATION.md`.

Honest note on the tool: the agent worked in a cloud workspace connected to our GitHub repository (read access). It ran and tested the code there, but it could not push, so we moved its output into our repository as a ZIP and committed it ourselves. This is weaker than an agent working directly in our repo, and it is one reason the git history does not show the agent's step-by-step changes; the session transcript in `agent-logs/` does.

## 2. Where the agent failed
The agent made real mistakes, all listed in `DECISIONS.md`. The most instructive ones:
- **Dates.** It parsed dates with `dayfirst=True`, which turned ISO dates `2026-06-01` into 6 January. It looked correct until the parsed table was printed.
- **The evaluation itself was wrong at first.** An unstable sort shuffled rows with the same date, so labels no longer matched transactions, and rules-only accuracy came out 0.60 instead of 0.83. Without reading the error list ("COFFEEDAY → Transport") the wrong number would have gone into the report.
- **False alarms.** The first anomaly detector flagged every second 200 ₸ bus fare as a "duplicate" (36 alarms on a normal statement) and treated normal MAGNUM purchases as outliers because the category also contained cheap shops.
- **It did not think about how we would run it.** Instructions assumed things that broke on our machine: PowerShell blocked the venv activation script, we ran commands in the wrong folder, and the placeholder text from its own `.env` instructions (in Russian) was sent as the API key and crashed the app with `UnicodeEncodeError`. The agent then fixed the code so a bad key falls back to rules-only instead of crashing.
- **Silent fallback hid a real failure.** On our laptop only the first LLM request worked; the next ones failed with `SSLError: self-signed certificate in certificate chain` (our antivirus inspects HTTPS and adds its own root certificate, which Windows trusts but Python does not). Because the code was designed to fall back to rules on any LLM error, nothing crashed — the evaluation just reported nonsense (LLM accuracy 0.026). The fallback that we wanted for the user turned out to be dangerous for the evaluation. The fix was `truststore` (Python uses the Windows certificate store, verification stays on — we deliberately did not turn SSL checks off, which is the "quick fix" many answers online suggest), two retries for network errors and HTTP 429, and printing errors in the evaluation output. `scripts/check_llm.py` now shows the real error in one command.

Lesson: the agent is fast and its code looks clean, but "it runs" is not "it is right". The bugs were found by printing intermediate results, by tests, and by running on a real machine — not by reading the code. A second lesson: a number that is "too good" or "too bad" (0.60, 0.026, 36 alarms on a normal statement) was always a bug, not a finding. We now look at the list of errors before we look at the metric.

## 3. What we would do differently
- **Start on time.** We started the real build far too late, after the code freeze date. Most of our problems (no logs from earlier weeks, one big session instead of several small ones, no time to label real data) come from this.
- Write `PLAN.md` before coding and run one agent session per module, with each member driving the session for her own module. That would also give natural commits from every member.
- Let the agent work directly in the repository (Claude Code in the terminal) so its changes are commits we can review one by one.
- Hand-label a sample of our own (anonymized) transactions, because synthetic data is cleaner than real statements. Our hybrid accuracy of 1.000 rests on only 12 unknown merchants; we do not expect it on real data.
- Make every fallback visible: the app may quietly switch to rules-only, but the evaluation must fail loudly (or at least count and print errors) when the LLM is not actually answering.
- Run on the target machine from day one. Every Windows problem (PowerShell policy, `.env`, certificates) appeared only on our laptop, never in the agent's cloud workspace.
- Check explanations with data earlier. We guessed that LLM-only errors came from masked transfers losing their direction. When we finally saved every LLM error to `eval/llm_errors.csv`, the guess turned out wrong: 61 of 64 errors were local brands the model does not know (ONAY as a café, SMALL as shopping), only 3 were transfers. The real reason is the one that justifies our design: the rules hold local knowledge the model lacks.

## 4. What we think of the tools
- **Good:** in one session the agent produced a complete, tested pipeline and an honest evaluation with numbers, and it explained its decisions (why median/MAD, why a cache, why the LLM must not do arithmetic). It also caught and documented its own bugs when we asked it to check results.
- **Bad:** it is easy to accept code you do not understand. We had to go through every module afterwards to be able to explain it. Setup on Windows needed many back-and-forth questions.
- **Paid vs free:** we used a paid Claude plan. Free options (OpenRouter free models: 50 requests/day) would not have been enough for a session of this size. For the product's own LLM we chose Groq's free tier, which was enough for our evaluation.
- **Debugging help was the most useful part.** For the SSL error the agent explained the cause (HTTPS inspection, `certifi` vs the Windows store) and proposed a fix that keeps verification on. The common quick fix for this error is `verify=False`, which would have made the product less safe.
- **The free LLM was good enough for the product.** Groq's free tier handled the full evaluation (3 calls in total, 3.6 seconds of LLM time according to `eval/results.json`); with batching and the cache we never got close to the limits.
- We would use an agent again for boilerplate, tests and evaluation scripts, but with a plan first and review after every step.

## Personal notes
### Asylaiym
My part was ingestion, masking and the database (the SQLite cache of merchant categories in `src/llm/cache.py`). The cache is what makes the second run free: in the evaluation with a warm cache all 39 unknown-merchant transactions came from SQLite and the LLM was not called at all. The agent found the date bug itself by printing the parsed table: ISO dates in June had turned into January, although the code looked correct. I then checked the four formats myself (Kaspi, Halyk, generic CSV and the PDF) and made sure they all parse into the same schema with the right dates, and I read the masking tests to see that names, phones, cards, IBANs and IINs are removed before anything reaches the LLM. The date bug taught me that a parser has to be checked by looking at its output on every format, not by reading its code.

### Asel
My part was categorization and the LLM. I set up the Groq key and ran the LLM evaluation on our laptop. The first run gave 0.026 accuracy, and together with the agent I found out that the requests were failing because of a certificate error and the code was silently falling back to rules. After the fix, the hybrid approach reached 1.000 with a single LLM call, while the LLM alone (0.651) was worse than the rules alone (0.834). That convinced me that "rules first, LLM only for the unknown" is the right design, not just a way to save requests.
