import pandas as pd

from src.anomaly import detect_anomalies, explain, robust_z
from src.budget import backtest, find_recurring, justify, recommend_budget
from src.categorizer import categorize
from src.ingestion import normalize
from src.llm.client import extract_json
from src.synthetic import generate_transactions, inject_anomalies, to_generic


def _cat(df):
    return categorize(normalize(to_generic(df)), mode="rules")[0]


def test_robust_z_flags_outlier():
    z = robust_z(pd.Series([100, 110, 90, 105, 95, 1000.0]))
    assert z.iloc[-1] > 3.5 and abs(z.iloc[0]) < 1


def test_robust_z_constant_values():
    z = robust_z(pd.Series([200.0] * 10 + [1500.0]))
    assert z.iloc[-1] > 3.5 and z.iloc[0] == 0


def test_no_false_alarm_on_fixed_fares(mk):
    rows = [(f"2026-06-{d:02d}", -200, "ONAY ALMATY") for d in range(1, 21)]
    rows += [(f"2026-06-{d:02d}", -200, "ONAY ALMATY") for d in range(1, 21)]  # two rides a day
    assert detect_anomalies(categorize(mk(rows), mode="rules")[0]).empty


def test_detects_spike_and_duplicate(mk):
    rows = [(f"2026-06-{d:02d}", -5000 - d * 10, "MAGNUM") for d in range(1, 15)]
    rows += [("2026-07-02", -60000, "MAGNUM"), ("2026-07-03", -4321, "KFC"), ("2026-07-03", -4321, "KFC")]
    flags = detect_anomalies(categorize(mk(rows), mode="rules")[0])
    assert {"amount", "duplicate"} <= set(", ".join(flags["reason"]).split(", "))


def test_injected_anomalies_mostly_found():
    df = inject_anomalies(generate_transactions(6, seed=1), seed=1)
    cat = _cat(df)
    cat["is_anomaly"] = df["is_anomaly"].values
    flagged = set(detect_anomalies(cat)["index"])
    truth = set(cat.index[cat["is_anomaly"]])
    assert len(flagged & truth) / len(truth) >= 0.6


def test_explain_template_without_llm():
    text = explain({"reason": "duplicate", "merchant": "KFC", "amount_kzt": 4321}, None)
    assert "KFC" in text and "4 321" in text


def test_recurring_found():
    rec = find_recurring(_cat(generate_transactions(6, seed=3)))
    assert {"NETFLIX.COM", "SPOTIFY P2B5"} <= set(rec["merchant"])


def test_budget_is_sum_of_parts():
    b = recommend_budget(_cat(generate_transactions(6, seed=3)))
    assert (b["budget"] == b["recurring"] + b["variable"]).all()
    assert b.loc[b["category"] == "Rent", "budget"].iloc[0] == 180000
    assert "Income" not in set(b["category"])


def test_backtest_keys():
    res = backtest(_cat(generate_transactions(6, seed=3)))
    assert res["months_tested"] == 3 and res["median_mape"] >= 0


def test_justify_without_llm():
    b = recommend_budget(_cat(generate_transactions(4, seed=3)))
    assert "₸" in justify(b, None)


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": "b"} hope it helps') == {"a": "b"}


def test_no_new_merchant_alarms_in_first_30_days(mk):
    rows = [(f"2026-11-{d:02d}", -1000, "SMALL") for d in range(1, 21)]
    rows += [("2026-11-25", -30000, "ZARA")]  # first purchase, but only 24 days of history
    flags = detect_anomalies(categorize(mk(rows), mode="rules")[0])
    assert "new_merchant" not in ", ".join(flags["reason"])
