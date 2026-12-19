"""Quick check of the LLM settings in .env:  python -m scripts.check_llm"""
from src.categorizer import categorize
from src.ingestion import normalize
from src.llm import LLMClient, LLMError

import pandas as pd

client = LLMClient.from_env()
print("provider:", client.provider, "| model:", client.model, "| key starts with:", client.api_key[:4])
if not client.available:
    raise SystemExit("No valid LLM settings in .env")
try:
    print("raw answer:", client.complete('Reply with this JSON only: {"ok": true}')[:200])
except LLMError as exc:
    raise SystemExit(f"LLM call failed: {exc}")
df = normalize(pd.DataFrame({"date": ["2026-06-01"] * 3, "amount": [-1000, -2000, -9000],
                             "description": ["AIRBA FRESH #12", "YANDEX EDA", "HELIOS AZS #3"]}))
out, st = categorize(df, client=client, mode="llm")
print(out[["merchant", "category"]].to_string(index=False))
print("errors:", st.errors or "none")
