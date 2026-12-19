"""Prompt templates. The LLM classifies and explains; it never computes numbers."""
from __future__ import annotations

import json

CATEGORY_SYSTEM = (
    "You categorize bank transactions from Kazakhstan. Answer with JSON only, no prose. "
    "Use exactly one category from the allowed list for each merchant."
)


def categorize_prompt(merchants: list[str], categories: list[str]) -> str:
    return (
        f"Allowed categories: {json.dumps(categories, ensure_ascii=False)}\n"
        "For each merchant string below return its category.\n"
        'Answer format: {"<merchant>": "<category>", ...}\n'
        f"Merchants: {json.dumps(merchants, ensure_ascii=False)}"
    )


EXPLAIN_SYSTEM = (
    "You are a friendly personal finance assistant. You receive facts that were already computed. "
    "Do not change or recompute any number. Answer in 1-2 short sentences in {lang}."
)


def explain_anomaly_prompt(facts: dict) -> str:
    return "Explain to the user why this transaction was flagged:\n" + json.dumps(facts, ensure_ascii=False, default=str)


def budget_prompt(rows: list[dict]) -> str:
    return (
        "Here is next month's budget, already computed (KZT). Write a short justification (max 4 sentences) "
        "mentioning the biggest categories and one saving tip:\n" + json.dumps(rows, ensure_ascii=False)
    )
