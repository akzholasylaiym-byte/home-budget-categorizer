"""Unified transaction schema shared by every module."""
from __future__ import annotations

import pandas as pd

COLUMNS = ["date", "amount", "description", "balance"]
EXTRA_COLUMNS = ["merchant", "category"]


def empty_frame() -> pd.DataFrame:
    """Return an empty DataFrame with the unified schema."""
    return pd.DataFrame(columns=COLUMNS + EXTRA_COLUMNS)


DATE_FORMATS = ["%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"]


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse dates with explicit formats.

    `dayfirst=True` alone turns ISO '2026-06-01' into 6 January, so each known format is tried
    in turn and the one that parses the most values wins.
    """
    if pd.api.types.is_datetime64_any_dtype(values):
        return values
    s = values.astype(str).str.strip()
    best = pd.Series(pd.NaT, index=s.index)
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(s, format=fmt, errors="coerce")
        if parsed.notna().sum() > best.notna().sum():
            best = parsed
    return best


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce types and column order to the unified schema.

    amount: negative = expense, positive = income (KZT, float).
    """
    out = df.copy()
    for col in COLUMNS:
        if col not in out.columns:
            out[col] = None
    out["date"] = parse_dates(out["date"])
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    out["balance"] = pd.to_numeric(out["balance"], errors="coerce")
    out["description"] = out["description"].fillna("").astype(str).str.strip()
    out = out.dropna(subset=["date", "amount"])
    for col in EXTRA_COLUMNS:
        if col not in out.columns:
            out[col] = None
    return out[COLUMNS + EXTRA_COLUMNS].sort_values("date", kind="stable").reset_index(drop=True)
