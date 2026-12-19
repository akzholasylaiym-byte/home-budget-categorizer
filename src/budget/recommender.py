"""Next-month budget: recurring vs variable spending, 3-month median, backtest. All arithmetic in code."""
from __future__ import annotations

import pandas as pd

from ..llm.client import LLMClient, LLMError
from ..llm.prompts import EXPLAIN_SYSTEM, budget_prompt

EXCLUDE = {"Income", "Transfers"}
RECURRING_MIN_MONTHS = 3
RECURRING_MAX_CV = 0.15  # amount varies less than 15% month to month


def monthly_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot: rows = month (Period), columns = category, values = spend (positive KZT)."""
    exp = df[(df["amount"] < 0) & (~df["category"].isin(EXCLUDE))].copy()
    exp["month"] = exp["date"].dt.to_period("M")
    exp["spend"] = -exp["amount"].astype(float)
    return exp.pivot_table(index="month", columns="category", values="spend", aggfunc="sum", fill_value=0.0)


def find_recurring(df: pd.DataFrame) -> pd.DataFrame:
    """Merchants charged in >= 3 months with a stable monthly amount (rent, subscriptions, mobile)."""
    exp = df[(df["amount"] < 0) & (~df["category"].isin(EXCLUDE))].copy()
    exp["month"] = exp["date"].dt.to_period("M")
    exp["spend"] = -exp["amount"].astype(float)
    per = exp.groupby(["merchant", "category", "month"])["spend"].sum().reset_index()
    rows = []
    for (merchant, cat), g in per.groupby(["merchant", "category"]):
        if g["month"].nunique() < RECURRING_MIN_MONTHS:
            continue
        mean = g["spend"].mean()
        cv = g["spend"].std(ddof=0) / mean if mean else 1
        if cv <= RECURRING_MAX_CV:
            rows.append({"merchant": merchant, "category": cat, "monthly": round(g["spend"].median()),
                         "months": g["month"].nunique()})
    return pd.DataFrame(rows, columns=["merchant", "category", "monthly", "months"])


def recommend_budget(df: pd.DataFrame, window: int = 3) -> pd.DataFrame:
    """Budget per category = recurring amount + median of the last `window` months of variable spend."""
    monthly = monthly_by_category(df)
    if monthly.empty:
        return pd.DataFrame(columns=["category", "recurring", "variable", "budget", "last_month"])
    recurring = find_recurring(df)
    rec_by_cat = recurring.groupby("category")["monthly"].sum() if not recurring.empty else pd.Series(dtype=float)

    exp = df[(df["amount"] < 0) & (~df["category"].isin(EXCLUDE))].copy()
    exp["month"] = exp["date"].dt.to_period("M")
    exp["spend"] = -exp["amount"].astype(float)
    if not recurring.empty:
        exp = exp[~exp["merchant"].isin(set(recurring["merchant"]))]
    variable = exp.pivot_table(index="month", columns="category", values="spend", aggfunc="sum", fill_value=0.0)
    variable = variable.reindex(index=monthly.index, columns=monthly.columns, fill_value=0.0)

    tail = variable.tail(window)
    rows = []
    for cat in monthly.columns:
        rec = float(rec_by_cat.get(cat, 0.0))
        var = float(tail[cat].median())
        rows.append({"category": cat, "recurring": round(rec), "variable": round(var),
                     "budget": round(rec + var), "last_month": round(float(monthly[cat].iloc[-1]))})
    out = pd.DataFrame(rows).sort_values("budget", ascending=False).reset_index(drop=True)
    return out[out["budget"] > 0].reset_index(drop=True)


def backtest(df: pd.DataFrame, window: int = 3) -> dict[str, float]:
    """Predict each month's category totals from earlier months.

    Returns MAPE (%) and WAPE (%) for the naive baseline (last month) and the 3-month median.
    """
    monthly = monthly_by_category(df)
    errs = {"naive": [], "median": []}
    abs_err = {"naive": 0.0, "median": 0.0}
    total_actual = 0.0
    for i in range(window, len(monthly)):
        actual = monthly.iloc[i]
        preds = {"naive": monthly.iloc[i - 1], "median": monthly.iloc[i - window : i].median()}
        for cat, a in actual.items():
            if a <= 0:
                continue
            total_actual += a
            for name, p in preds.items():
                errs[name].append(abs(a - p[cat]) / a)
                abs_err[name] += abs(a - p[cat])
    res = {}
    for name in errs:
        n = len(errs[name])
        res[f"{name}_mape"] = round(100 * sum(errs[name]) / n, 1) if n else float("nan")
        res[f"{name}_wape"] = round(100 * abs_err[name] / total_actual, 1) if total_actual else float("nan")
    res["months_tested"] = max(0, len(monthly) - window)
    return res


def justify(budget: pd.DataFrame, client: LLMClient | None, lang: str = "Russian") -> str:
    """Short text justification. LLM writes words only; numbers come from `budget`."""
    rows = budget.head(8).to_dict("records")
    if client is not None and client.available:
        try:
            return client.complete(budget_prompt(rows), EXPLAIN_SYSTEM.format(lang=lang)).strip()
        except LLMError:
            pass
    if not rows:
        return "Недостаточно данных для бюджета."
    total = sum(r["budget"] for r in budget.to_dict("records"))
    top = ", ".join(f"{r['category']} ({r['budget']:,} ₸)".replace(",", " ") for r in rows[:3])
    return (f"Рекомендуемый бюджет на следующий месяц: {total:,} ₸.".replace(",", " ")
            + f" Крупнейшие статьи: {top}. Лимиты основаны на медиане трёх последних месяцев "
            "плюс регулярные платежи (подписки, связь, аренда).")
