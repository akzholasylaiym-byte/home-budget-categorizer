# Reflection

> Draft written with the agent from what actually happened in our sessions. Read it, change anything that is not how you see it, and fill in the personal notes in your own words — you will be asked about this at the defense.

## 1. What we delegated to the agent
We wrote the proposal (EN and KK) and the rules in `CLAUDE.md` ourselves: the stack, the unified schema, "mask before any LLM call", "statistics decide, the LLM only explains", "a test for every function". The first commit had only this scaffold; all modules were empty.

The main build was delegated to Claude (Anthropic) in one long agent session on 17 December. We gave it the repository, the course requirements and our proposal and asked for a working product. The agent planned the modules, wrote the code (parsers, masking, hybrid categorizer, anomaly detector, budget, Streamlit UI), wrote a synthetic data generator, 43 pytest tests and the evaluation script, and ran all of them in its own workspace before handing the code over. It also drafted README, EVALUATION.md, PLAN.md and DECISIONS.md.

What we did ourselves: ran the project on our own Windows laptop in VS Code, set up the Python environment, got a Groq API key, ran the LLM evaluation, asked for UI changes when the first interface looked boring, checked the results in the browser, and reviewed and committed the code module by module.

Honest note on the tool: the agent worked in a cloud workspace connected to our GitHub repository (read access). It ran and tested the code there, but it could not push, so we moved its output into our repository as a ZIP and committed it ourselves. This is weaker than an agent working directly in our repo, and it is one reason the git history does not show the agent's step-by-step changes; the session transcript in `agent-logs/` does.

## 2. Where the agent failed
The agent made real mistakes, all listed in `DECISIONS.md`. The most instructive ones:
- **Dates.** It parsed dates with `dayfirst=True`, which turned ISO dates `2026-06-01` into 6 January. It looked correct until the parsed table was printed.
- **The evaluation itself was wrong at first.** An unstable sort shuffled rows with the same date, so labels no longer matched transactions, and rules-only accuracy came out 0.60 instead of 0.83. Without reading the error list ("COFFEEDAY → Transport") the wrong number would have gone into the report.
- **False alarms.** The first anomaly detector flagged every second 200 ₸ bus fare as a "duplicate" (36 alarms on a normal statement) and treated normal MAGNUM purchases as outliers because the category also contained cheap shops.
- **It did not think about how we would run it.** Instructions assumed things that broke on our machine: PowerShell blocked the venv activation script, we ran commands in the wrong folder, and the placeholder text from its own `.env` instructions (in Russian) was sent as the API key and crashed the app with `UnicodeEncodeError`. The agent then fixed the code so a bad key falls back to rules-only instead of crashing.

Lesson: the agent is fast and its code looks clean, but "it runs" is not "it is right". The bugs were found by printing intermediate results, by tests, and by running on a real machine — not by reading the code.

## 3. What we would do differently
- **Start on time.** We started the real build far too late, after the code freeze date. Most of our problems (no logs from earlier weeks, one big session instead of several small ones, no time to label real data) come from this.
- Write `PLAN.md` before coding and run one agent session per module, with each member driving the session for her own module. That would also give natural commits from every member.
- Let the agent work directly in the repository (Claude Code in the terminal) so its changes are commits we can review one by one.
- Hand-label a sample of our own (anonymized) transactions, because synthetic data is cleaner than real statements.

## 4. What we think of the tools
- **Good:** in one session the agent produced a complete, tested pipeline and an honest evaluation with numbers, and it explained its decisions (why median/MAD, why a cache, why the LLM must not do arithmetic). It also caught and documented its own bugs when we asked it to check results.
- **Bad:** it is easy to accept code you do not understand. We had to go through every module afterwards to be able to explain it. Setup on Windows needed many back-and-forth questions.
- **Paid vs free:** we used a paid Claude plan. Free options (OpenRouter free models: 50 requests/day) would not have been enough for a session of this size. For the product's own LLM we chose Groq's free tier, which was enough for our evaluation.
- We would use an agent again for boilerplate, tests and evaluation scripts, but with a plan first and review after every step.

## Personal notes
### Asylaiym
_(2–4 sentences: your part — ingestion and masking — what you checked, one thing the agent got wrong or that surprised you.)_

### Asel
_(2–4 sentences: your part — categorization and LLM — what the LLM evaluation showed, your experience with the agent.)_

### [third member]
_(2–4 sentences.)_
