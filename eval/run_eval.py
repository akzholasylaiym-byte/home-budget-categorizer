"""Evaluation of the AI feature and the statistical parts.

    python -m eval.run_eval                 # rules-only, anomaly and budget (no API key needed)
    python -m eval.run_eval --llm           # also LLM-only and hybrid (needs LLM_PROVIDER/LLM_API_KEY in .env)

Writes eval/results.json and prints Markdown tables to paste into EVALUATION.md.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from src.anomaly import detect_anomalies
from src.budget import backtest
from src.categorizer import CATEGORIES, categorize
from src.ingestion import normalize
from src.llm import LLMClient, MerchantCache
from src.synthetic import generate_transactions, inject_anomalies, to_generic

ROOT = Path(__file__).resolve().parents[1]
LABELED = ROOT / "data" / "eval" / "labeled_transactions.csv"


def accuracy_f1(y_true: list[str], y_pred: list[str]) -> tuple[float, float]:
    """Accuracy and macro-F1 over the classes present in y_true."""
    acc = sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true)
    f1s = []
    for c in sorted(set(y_true)):
        tp = sum(t == c and p == c for t, p in zip(y_true, y_pred))
        fp = sum(t != c and p == c for t, p in zip(y_true, y_pred))
        fn = sum(t == c and p != c for t, p in zip(y_true, y_pred))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return acc, sum(f1s) / len(f1s)


def eval_categorization(use_llm: bool) -> list[dict]:
    lab = pd.read_csv(LABELED)
    df = normalize(lab[["date", "amount", "description", "balance"]])
    truth = lab["true_category"].tolist()
    modes = ["rules"] + (["llm", "hybrid", "hybrid_cached"] if use_llm else [])
    rows = []
    client = LLMClient.from_env() if use_llm else None
    if use_llm and not client.available:
        raise SystemExit("--llm needs LLM_PROVIDER and LLM_API_KEY (or a running Ollama). See .env.example")
    cache = MerchantCache(":memory:")
    for mode in modes:
        t0 = time.time()
        run_mode = "hybrid" if mode == "hybrid_cached" else mode
        out, st = categorize(df, client=client, cache=cache if run_mode == "hybrid" else None, mode=run_mode)
        acc, f1 = accuracy_f1(truth, out["category"].tolist())
        rows.append({"method": mode, "accuracy": round(acc, 3), "macro_f1": round(f1, 3),
                     "llm_calls": st.llm_calls, "by_rules": st.by_rules, "by_cache": st.by_cache,
                     "by_llm": st.by_llm, "fallback": st.fallback, "seconds": round(time.time() - t0, 1),
                     "errors": len(st.errors), "first_error": st.errors[0] if st.errors else ""})
        if mode == "llm":
            # error analysis: which true categories the LLM confuses, written for EVALUATION.md
            errs = out.assign(truth=truth)
            errs = errs[errs["category"] != errs["truth"]]
            table = (errs.groupby(["truth", "category"]).agg(n=("merchant", "size"),
                     examples=("merchant", lambda m: ", ".join(sorted(set(m))[:4])))
                     .reset_index().sort_values("n", ascending=False))
            table.to_csv(ROOT / "eval" / "llm_errors.csv", index=False)
            rows[-1]["error_table"] = table.head(8).to_dict("records")
        if mode == "rules":
            wrong = out.assign(truth=truth)
            wrong = wrong[wrong["category"] != wrong["truth"]]
            rows[-1]["top_errors"] = wrong.groupby(["merchant", "truth"]).size().nlargest(5).to_dict().__repr__()
    return rows


def eval_anomalies(seeds: int = 10) -> dict:
    tp = fp = fn = 0
    per_type = {"spike": [0, 0], "duplicate": [0, 0], "new_merchant": [0, 0]}
    for seed in range(seeds):
        base = generate_transactions(months=6, seed=100 + seed)
        df = inject_anomalies(base, seed=seed, n_each=5)
        n = len(base)
        gen = normalize(to_generic(df)).assign(is_anomaly=df.sort_values("date", kind="stable")["is_anomaly"].values)
        cat, _ = categorize(gen, mode="rules")
        # ground truth category for injected rows (rules may leave strangers as Other; that is fine)
        flags = detect_anomalies(cat)
        flagged = set(flags["index"])
        truth = set(gen.index[gen["is_anomaly"]])
        tp += len(flagged & truth)
        fp += len(flagged - truth)
        fn += len(truth - flagged)
        _ = n
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"seeds": seeds, "injected": tp + fn, "flagged": tp + fp, "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 3), "recall": round(rec, 3)}


def eval_budget(seeds: int = 10) -> dict:
    agg: dict[str, list[float]] = {}
    for seed in range(seeds):
        df = normalize(to_generic(generate_transactions(months=8, seed=500 + seed)))
        cat, _ = categorize(df, mode="rules")
        for k, v in backtest(cat).items():
            agg.setdefault(k, []).append(float(v))
    return {k: round(sum(v) / len(v), 1) for k, v in agg.items()} | {"seeds": seeds}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="also evaluate LLM-only and hybrid")
    args = ap.parse_args()

    res = {"categorization": eval_categorization(args.llm), "anomaly": eval_anomalies(), "budget": eval_budget()}
    out_path = ROOT / "eval" / "results.json"
    if not args.llm and out_path.exists():
        # keep the LLM rows of an earlier `--llm` run instead of silently dropping them
        old = json.loads(out_path.read_text(encoding="utf-8"))
        done = {r["method"] for r in res["categorization"]}
        res["categorization"] += [r for r in old.get("categorization", []) if r["method"] not in done]
    out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n## Categorization ({len(pd.read_csv(LABELED))} labelled transactions, {len(CATEGORIES)} categories)")
    print("| Method | Accuracy | Macro-F1 | LLM calls | rules / cache / LLM / fallback |\n|---|---|---|---|---|")
    for r in res["categorization"]:
        print(f"| {r['method']} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} | {r['llm_calls']} | "
              f"{r['by_rules']} / {r['by_cache']} / {r['by_llm']} / {r['fallback']} |")
    for r in res["categorization"]:
        if r["first_error"]:
            print(f"\n[!] {r['method']}: {r['errors']} LLM error(s), first: {r['first_error']}")
    llm_rows = [r for r in res["categorization"] if r.get("error_table")]
    if llm_rows:
        print("\n## LLM-only errors (true → predicted), also in eval/llm_errors.csv")
        print("| True | Predicted | n | Example merchants |\n|---|---|---|---|")
        for e in llm_rows[0]["error_table"]:
            print(f"| {e['truth']} | {e['category']} | {e['n']} | {e['examples']} |")
    a = res["anomaly"]
    print(f"\n## Anomaly detection ({a['seeds']} synthetic statements, {a['injected']} injected anomalies)")
    print(f"| Method | Precision | Recall | TP | FP | FN |\n|---|---|---|---|---|---|\n"
          f"| Median/MAD + new merchant + duplicate | {a['precision']:.3f} | {a['recall']:.3f} | "
          f"{a['tp']} | {a['fp']} | {a['fn']} |")
    b = res["budget"]
    print(f"\n## Budget backtest ({b['seeds']} statements x {b['months_tested']:.0f} months)")
    print(f"| Method | MAPE % | WAPE % |\n|---|---|---|\n| Naive (last month) | {b['naive_mape']} | {b['naive_wape']} |\n"
          f"| 3-month median | {b['median_mape']} | {b['median_wape']} |")


if __name__ == "__main__":
    main()
