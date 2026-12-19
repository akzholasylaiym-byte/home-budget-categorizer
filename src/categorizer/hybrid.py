"""Hybrid categorizer: rules first, then batched + cached LLM calls for unknown merchants."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..ingestion.masking import mask_text
from ..llm.cache import MerchantCache
from ..llm.client import LLMClient, LLMError
from ..llm.prompts import CATEGORY_SYSTEM, categorize_prompt
from .rules import CATEGORIES, normalize_merchant, rule_category

BATCH_SIZE = 25


@dataclass
class CategorizeStats:
    by_rules: int = 0
    by_cache: int = 0
    by_llm: int = 0
    fallback: int = 0
    llm_calls: int = 0
    errors: list[str] = field(default_factory=list)


def llm_categorize(merchants: list[str], client: LLMClient, stats: CategorizeStats) -> dict[str, str]:
    """Send unique merchants to the LLM in batches; invalid answers become 'Other'."""
    result: dict[str, str] = {}
    for i in range(0, len(merchants), BATCH_SIZE):
        batch = merchants[i : i + BATCH_SIZE]
        try:
            stats.llm_calls += 1
            answer = client.complete_json(categorize_prompt(batch, CATEGORIES), CATEGORY_SYSTEM)
        except LLMError as exc:
            stats.errors.append(str(exc))
            continue
        if isinstance(answer, list):  # some models answer [{"merchant": ..., "category": ...}, ...]
            answer = {str(x.get("merchant", "")): x.get("category") for x in answer if isinstance(x, dict)}
        if not isinstance(answer, dict):
            stats.errors.append(f"LLM answer is not a JSON object: {str(answer)[:120]}")
            continue
        # match keys and category names case-insensitively; models sometimes change case or spaces
        by_key = {str(k).strip().upper(): v for k, v in answer.items()}
        for m in batch:
            cat = _canonical(by_key.get(m.strip().upper()))
            if cat:
                result[m] = cat
        if not any(m in result for m in batch):
            stats.errors.append(f"No valid categories in LLM answer: {str(answer)[:200]}")
    return result


_CANON = {c.lower(): c for c in CATEGORIES}


def _canonical(cat) -> str | None:
    """'groceries' / ' Groceries ' -> 'Groceries'; anything outside the list -> None."""
    if not isinstance(cat, str):
        return None
    return _CANON.get(cat.strip().lower())


def categorize(
    df: pd.DataFrame,
    client: LLMClient | None = None,
    cache: MerchantCache | None = None,
    mode: str = "hybrid",
) -> tuple[pd.DataFrame, CategorizeStats]:
    """Add 'merchant', 'category' and 'cat_source' columns.

    mode: 'rules' (no LLM), 'llm' (LLM for everything, no cache), 'hybrid' (rules -> cache -> LLM).
    Descriptions are masked before the merchant string is built, so no personal data reaches the LLM.
    """
    out = df.copy()
    stats = CategorizeStats()
    out["merchant"] = [normalize_merchant(mask_text(d)) for d in out["description"]]
    cats: list[str | None] = [None] * len(out)
    sources: list[str] = [""] * len(out)

    if mode in ("rules", "hybrid"):
        for i, (m, a) in enumerate(zip(out["merchant"], out["amount"])):
            c = rule_category(m, a)
            if c:
                cats[i], sources[i] = c, "rule"
                stats.by_rules += 1

    if mode == "hybrid" and cache is not None:
        for i, m in enumerate(out["merchant"]):
            if cats[i] is None:
                c = cache.get(m)
                if c:
                    cats[i], sources[i] = c, "cache"
                    stats.by_cache += 1

    if mode in ("llm", "hybrid") and client is not None and client.available:
        unknown = sorted({m for i, m in enumerate(out["merchant"]) if cats[i] is None and m})
        found = llm_categorize(unknown, client, stats)
        if cache is not None and mode == "hybrid" and found:
            cache.set_many(found)
        for i, m in enumerate(out["merchant"]):
            if cats[i] is None and m in found:
                cats[i], sources[i] = found[m], "llm"
                stats.by_llm += 1

    for i, (c, a) in enumerate(zip(cats, out["amount"])):
        if c is None:
            cats[i] = "Income" if a > 0 else "Other"
            sources[i] = "fallback"
            stats.fallback += 1

    out["category"] = cats
    out["cat_source"] = sources
    return out, stats
