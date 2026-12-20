"""Statistical anomaly detection. The LLM never decides; it only explains flagged items."""
from __future__ import annotations

import pandas as pd

from ..llm.client import LLMClient, LLMError
from ..llm.prompts import EXPLAIN_SYSTEM, explain_anomaly_prompt

MAD_THRESHOLD = 3.5      # robust z-score cut-off (Iglewicz & Hoaglin)
MIN_HISTORY = 5          # need this many expenses in a category to judge
NEW_MERCHANT_FACTOR = 2  # new merchant is suspicious if > 2x the category median
NEW_MERCHANT_HISTORY_DAYS = 30
DUPLICATE_DAYS = 1
MAX_SAME_AMOUNT = 3   # more repeats of the exact amount = fixed price, not a duplicate
MIN_RATIO = 3         # and the spend must be at least 3x the usual one
SKIP_CATEGORIES = {"Income", "Rent", "Transfers"}


def robust_z(values: pd.Series) -> pd.Series:
    """Modified z-score 0.6745*(x - median)/MAD.

    When MAD is 0 (a fixed price such as a 200 KZT bus fare), fall back to the mean absolute
    deviation, scaled by 1.2533 as IBM SPSS does, so one 1 500 KZT charge still stands out.
    """
    med = values.median()
    dev = values - med
    mad = dev.abs().median()
    if mad and not pd.isna(mad):
        return 0.6745 * dev / mad
    meanad = dev.abs().mean()
    if meanad and not pd.isna(meanad):
        return dev / (1.253314 * meanad)
    return pd.Series(0.0, index=values.index)


def detect_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    """Return one row per flagged transaction: index, date, merchant, category, amount, reason, details.

    Rules:
      * amount: robust z-score > 3.5 and > 3x the median, vs. the same merchant (or category if few data);
      * new_merchant: merchant never seen in earlier months and spend > 2x category median;
      * duplicate: same merchant and same amount within 1 day (not for fixed-price merchants).
    """
    exp = df[(df["amount"] < 0) & (~df["category"].isin(SKIP_CATEGORIES))].copy()
    exp["spend"] = -exp["amount"]
    flags: list[dict] = []

    # Compare a spend with the same merchant when it has enough history, otherwise with its category.
    # (A category mixes cheap and expensive shops, e.g. SMALL vs MAGNUM, which inflates false alarms.)
    counts = exp["merchant"].map(exp["merchant"].value_counts())
    exp["group"] = exp["merchant"].where(counts >= MIN_HISTORY, "cat:" + exp["category"])
    for key, grp in exp.groupby("group"):
        if len(grp) < MIN_HISTORY:
            continue
        z = robust_z(grp["spend"])
        med = grp["spend"].median()
        what = key[4:] if key.startswith("cat:") else key
        hit = grp.index[(z > MAD_THRESHOLD) & (grp["spend"] > MIN_RATIO * med)]
        for idx in hit:
            flags.append(_flag(exp, idx, "amount", f"{exp.at[idx, 'spend'] / med:.1f}x the usual spend at {what}",
                               usual_median=round(med), robust_z=round(float(z[idx]), 1)))

    # a merchant is only "new" once we have at least NEW_MERCHANT_HISTORY_DAYS of history;
    # in a one-month statement almost every shop would otherwise look new
    history_start = exp["date"].min() + pd.Timedelta(days=NEW_MERCHANT_HISTORY_DAYS)
    seen: set[str] = set()
    cat_median = exp.groupby("category")["spend"].median()
    for idx, row in exp.sort_values("date").iterrows():
        m = row["merchant"]
        if m not in seen and row["date"] >= history_start:
            med = cat_median.get(row["category"], 0)
            if med and row["spend"] > NEW_MERCHANT_FACTOR * med:
                flags.append(_flag(exp, idx, "new_merchant", "first purchase at this merchant, unusually large",
                                   category_median=round(med)))
        seen.add(m)

    # Duplicates: same merchant and amount within a day. Fixed-price merchants (a bus fare of 200 KZT)
    # repeat that amount all the time, so pairs seen more than MAX_SAME_AMOUNT times are ignored.
    s = exp.sort_values("date")
    for (_, _), grp in s.groupby(["merchant", "spend"]):
        if len(grp) < 2 or len(grp) > MAX_SAME_AMOUNT:
            continue
        dates = grp["date"].tolist()
        idxs = grp.index.tolist()
        for k in range(1, len(grp)):
            if (dates[k] - dates[k - 1]).days <= DUPLICATE_DAYS:
                flags.append(_flag(exp, idxs[k], "duplicate", "same merchant and amount charged twice",
                                   previous_date=dates[k - 1].date().isoformat()))

    cols = ["index", "date", "merchant", "category", "amount", "reason", "details", "facts"]
    if not flags:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(flags)
    # one transaction can trigger several rules: keep all reasons in one row
    out = (out.groupby("index", as_index=False)
              .agg({"date": "first", "merchant": "first", "category": "first", "amount": "first",
                    "reason": lambda r: ", ".join(sorted(set(r))), "details": "; ".join, "facts": "first"}))
    return out[cols].sort_values("date").reset_index(drop=True)


def _flag(exp: pd.DataFrame, idx, reason: str, details: str, **facts) -> dict:
    row = exp.loc[idx]
    base = {"date": row["date"].date().isoformat(), "merchant": row["merchant"], "category": row["category"],
            "amount_kzt": round(row["spend"]), "reason": reason, **facts}
    return {"index": idx, "date": row["date"], "merchant": row["merchant"], "category": row["category"],
            "amount": row["amount"], "reason": reason, "details": details, "facts": base}


def explain(flag_facts: dict, client: LLMClient | None, lang: str = "Russian") -> str:
    """Short explanation of a flag. Uses the LLM when available, otherwise a template."""
    if client is not None and client.available:
        try:
            return client.complete(explain_anomaly_prompt(flag_facts), EXPLAIN_SYSTEM.format(lang=lang)).strip()
        except LLMError:
            pass
    reason = flag_facts.get("reason")
    amt = f"{flag_facts.get('amount_kzt', 0):,}".replace(",", " ")
    if reason == "duplicate":
        return f"Платёж {amt} ₸ в {flag_facts['merchant']} повторился в течение суток — проверьте, не двойное ли это списание."
    if reason == "new_merchant":
        return f"Первая покупка в {flag_facts['merchant']} на {amt} ₸ — больше обычного для категории {flag_facts['category']}."
    med = f"{flag_facts.get('usual_median', 0):,}".replace(",", " ")
    return f"{amt} ₸ в {flag_facts['merchant']} — намного больше обычной траты (медиана {med} ₸)."
