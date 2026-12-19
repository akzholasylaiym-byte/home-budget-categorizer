"""Streamlit UI: upload -> parse -> categorize -> anomalies -> budget.

Run from the repository root:  streamlit run app/main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.anomaly import detect_anomalies, explain  # noqa: E402
from src.budget import justify, monthly_by_category, recommend_budget  # noqa: E402
from src.categorizer import CATEGORIES, categorize  # noqa: E402
from src.ingestion import parse_statement  # noqa: E402
from src.llm import LLMClient, MerchantCache  # noqa: E402

st.set_page_config(page_title="Home Budget Categorizer", page_icon="💰", layout="wide")

ICONS = {
    "Groceries": "🛒", "Cafes & Restaurants": "☕", "Food Delivery": "🛵", "Transport": "🚕",
    "Utilities": "💡", "Mobile & Internet": "📱", "Health": "💊", "Shopping": "🛍️",
    "Entertainment": "🎬", "Subscriptions": "🔁", "Education": "🎓", "Rent": "🏠",
    "Transfers": "↔️", "Cash": "💵", "Income": "💰", "Other": "❔",
}
PALETTE = ["#0F9D8A", "#3B82F6", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899", "#14B8A6", "#F97316",
           "#6366F1", "#84CC16", "#06B6D4", "#A855F7", "#64748B", "#22C55E", "#EAB308", "#94A3B8"]
REASON_BADGE = {"amount": ("Unusual amount", "#EF4444"), "duplicate": ("Possible duplicate", "#F59E0B"),
                "new_merchant": ("New merchant", "#8B5CF6")}

st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
.hero {background: linear-gradient(120deg, #0F9D8A 0%, #2563EB 100%); color: white; border-radius: 18px;
       padding: 26px 32px; margin-bottom: 18px; box-shadow: 0 8px 24px rgba(15,157,138,.25);}
.hero h1 {color: white; margin: 0; font-size: 2.1rem;}
.hero p {margin: 6px 0 0; opacity: .9; font-size: 1.05rem;}
.kpi {background: white; border-radius: 14px; padding: 16px 20px; box-shadow: 0 2px 10px rgba(16,24,40,.06);
      border: 1px solid #EEF1F5; height: 100%;}
.kpi .label {color: #667085; font-size: .85rem; text-transform: uppercase; letter-spacing: .04em;}
.kpi .value {font-size: 1.6rem; font-weight: 700; margin-top: 4px;}
.kpi .sub {color: #667085; font-size: .85rem; margin-top: 2px;}
.badge {display: inline-block; padding: 2px 10px; border-radius: 999px; color: white; font-size: .78rem;
        font-weight: 600; margin-right: 6px;}
.card {background: white; border-radius: 14px; padding: 14px 18px; margin-bottom: 10px;
       border: 1px solid #EEF1F5; box-shadow: 0 2px 8px rgba(16,24,40,.05);}
.card .title {font-weight: 600; font-size: 1.02rem;}
.card .muted {color: #667085; font-size: .9rem;}
.pipe {display: flex; gap: 8px; flex-wrap: wrap; margin: 4px 0 14px;}
.pipe span {background: #E8F6F3; color: #0B7A6B; border-radius: 999px; padding: 3px 12px; font-size: .85rem;}
</style>
""", unsafe_allow_html=True)


def kzt(v: float) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


def kpi(col, label: str, value: str, sub: str = "") -> None:
    col.markdown(f'<div class="kpi"><div class="label">{label}</div><div class="value">{value}</div>'
                 f'<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


st.markdown('<div class="hero"><h1>💰 Smart Home Budget</h1>'
            '<p>Upload a bank statement — get categories, unusual spending and a budget for next month.</p></div>',
            unsafe_allow_html=True)

client = LLMClient.from_env()
with st.sidebar:
    st.header("⚙️ Settings")
    if client.available:
        st.success(f"🤖 LLM: **{client.provider}** · {client.model}")
    else:
        st.warning("No valid LLM key in `.env` (it must start with gsk_ for Groq) — rules-only mode.")
    mode = st.radio("Categorization", ["hybrid", "rules"], index=0 if client.available else 1,
                    disabled=not client.available, horizontal=True)
    st.caption("🔒 Names, phones, cards and IBANs are masked before any LLM call.")
    st.divider()
    samples = sorted(p.name for p in (ROOT / "data" / "sample").glob("*") if p.suffix in (".csv", ".pdf"))
    default = samples.index("kaspi_statement.csv") + 1 if "kaspi_statement.csv" in samples else 0
    sample = st.selectbox("📄 Synthetic sample", ["—"] + samples, index=default)

uploaded = st.file_uploader("Upload your statement (Kaspi / Halyk / generic CSV, or PDF)", type=["csv", "pdf"])
if uploaded:
    name, source = uploaded.name, uploaded
elif sample != "—":
    path = ROOT / "data" / "sample" / sample
    name, source = sample, (open(path, "rb") if sample.endswith(".pdf") else str(path))
else:
    st.info("Upload a statement or pick a sample in the sidebar.")
    st.stop()

try:
    raw = parse_statement(name, source)
except ValueError as exc:
    st.error(f"Could not read the statement: {exc}")
    st.stop()


@st.cache_data(show_spinner="Categorizing…")
def run_categorize(df: pd.DataFrame, mode: str):
    return categorize(df, client=client, cache=MerchantCache(ROOT / "data" / "cache.sqlite"), mode=mode)


df, stats = run_categorize(raw, mode)
df = df.copy()
months = max(1, df["date"].dt.to_period("M").nunique())
income = df.loc[df["amount"] > 0, "amount"].sum()
spend = -df.loc[(df["amount"] < 0) & (df["category"] != "Transfers"), "amount"].sum()
flags = detect_anomalies(df)

k1, k2, k3, k4 = st.columns(4)
kpi(k1, "Transactions", f"{len(df)}", f"{df['date'].min():%d.%m.%Y} – {df['date'].max():%d.%m.%Y}")
kpi(k2, "Income", kzt(income), f"≈ {kzt(income / months)} / month")
kpi(k3, "Spending", kzt(spend), f"≈ {kzt(spend / months)} / month, without transfers")
kpi(k4, "Unusual", f"{len(flags)}", "transactions to check" if len(flags) else "all looks normal ✅")

total = len(df)
st.markdown(
    '<div class="pipe">'
    f'<span>📏 rules: {stats.by_rules} ({stats.by_rules / total:.0%})</span>'
    f'<span>🗄️ cache: {stats.by_cache}</span>'
    f'<span>🤖 LLM: {stats.by_llm} · {stats.llm_calls} calls</span>'
    f'<span>❔ unresolved: {stats.fallback}</span></div>', unsafe_allow_html=True)

tab_over, tab_tx, tab_anom, tab_budget = st.tabs(["📊 Overview", "🧾 Transactions", "🚨 Anomalies", "🎯 Budget"])

with tab_tx:
    st.caption("Correct a category in the table — charts and the budget update.")
    view = df[["date", "amount", "description", "merchant", "category", "cat_source"]].copy()
    edited = st.data_editor(
        view,
        column_config={
            "date": st.column_config.DateColumn("Date", format="DD.MM.YYYY"),
            "amount": st.column_config.NumberColumn("Amount, ₸", format="%.0f"),
            "description": "Description", "merchant": "Merchant",
            "category": st.column_config.SelectboxColumn("Category", options=CATEGORIES),
            "cat_source": st.column_config.TextColumn("Source", help="rule / cache / llm / fallback"),
        },
        disabled=["date", "amount", "description", "merchant", "cat_source"],
        hide_index=True, width="stretch", height=460,
    )
    df["category"] = edited["category"].values
    st.download_button("⬇️ Download categorized CSV", df.to_csv(index=False).encode("utf-8"), "categorized.csv")

monthly = monthly_by_category(df)

with tab_over:
    if monthly.empty:
        st.info("No spending found.")
    else:
        totals = monthly.sum().sort_values(ascending=False).rename("spend").reset_index()
        totals["label"] = totals["category"].map(lambda c: f"{ICONS.get(c, '')} {c}")
        totals["share"] = totals["spend"] / totals["spend"].sum()
        color = alt.Color("category:N", scale=alt.Scale(domain=list(totals["category"]),
                                                        range=PALETTE[: len(totals)]), legend=None)
        left, right = st.columns([1, 1.4])
        with left:
            st.subheader("Where the money goes")
            donut = alt.Chart(totals).mark_arc(innerRadius=70, cornerRadius=4, padAngle=0.01).encode(
                theta="spend:Q", color=color,
                tooltip=[alt.Tooltip("label:N", title="Category"), alt.Tooltip("spend:Q", title="₸", format=",.0f"),
                         alt.Tooltip("share:Q", title="Share", format=".0%")])
            st.altair_chart(donut.properties(height=300), width="stretch")
        with right:
            st.subheader("Top categories")
            for _, r in totals.head(6).iterrows():
                c1, c2 = st.columns([3, 1])
                c1.markdown(f"**{r['label']}**")
                c2.markdown(f"<div style='text-align:right'>{kzt(r['spend'])}</div>", unsafe_allow_html=True)
                st.progress(float(r["share"] / totals["share"].max()))

        st.subheader("Spending by month")
        long = monthly.copy()
        long.index = long.index.to_timestamp()
        long = long.reset_index().melt(id_vars="month", var_name="category", value_name="spend")
        bars = alt.Chart(long).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X("yearmonth(month):O", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("sum(spend):Q", title="₸", axis=alt.Axis(format="~s")),
            color=alt.Color("category:N", scale=alt.Scale(domain=list(totals["category"]),
                                                          range=PALETTE[: len(totals)]),
                            legend=alt.Legend(orient="bottom", columns=4, title=None)),
            tooltip=["category:N", alt.Tooltip("sum(spend):Q", title="₸", format=",.0f")])
        st.altair_chart(bars.properties(height=340), width="stretch")

with tab_anom:
    flags = detect_anomalies(df)
    if flags.empty:
        st.success("✅ No unusual transactions found.")
    else:
        st.caption("Found by statistics (median/MAD, new merchant, duplicate). The text only explains the result.")
        for _, f in flags.iterrows():
            badges = "".join(
                f'<span class="badge" style="background:{REASON_BADGE[r][1]}">{REASON_BADGE[r][0]}</span>'
                for r in f["reason"].split(", ") if r in REASON_BADGE)
            st.markdown(
                f'<div class="card">{badges}<div class="title">{ICONS.get(f["category"], "")} {f["merchant"]} · '
                f'{kzt(-f["amount"])}</div><div class="muted">{f["date"]:%d.%m.%Y} · {f["category"]}</div>'
                f'<div style="margin-top:6px">{explain(f["facts"], client)}</div></div>', unsafe_allow_html=True)

with tab_budget:
    budget = recommend_budget(df)
    if budget.empty:
        st.info("Not enough data for a budget.")
    else:
        b_total, last_total = budget["budget"].sum(), budget["last_month"].sum()
        c1, c2, c3 = st.columns(3)
        kpi(c1, "Recommended budget", kzt(b_total), "for next month")
        kpi(c2, "Last month", kzt(last_total), "actual spending")
        diff = last_total - b_total
        kpi(c3, "Possible saving" if diff > 0 else "Extra room", kzt(abs(diff)),
            "if you keep to the budget" if diff > 0 else "budget is above last month")
        st.write("")
        st.info("💬 " + justify(budget, client))
        for _, r in budget.iterrows():
            c1, c2, c3 = st.columns([2.2, 3, 1.3])
            c1.markdown(f"**{ICONS.get(r['category'], '')} {r['category']}**  \n"
                        f"<span style='color:#667085;font-size:.85rem'>fixed {kzt(r['recurring'])} · "
                        f"variable {kzt(r['variable'])}</span>", unsafe_allow_html=True)
            ratio = r["last_month"] / r["budget"] if r["budget"] else 0
            c2.progress(min(ratio, 1.0), text=("⚠️ " if ratio > 1 else "") + f"last month {kzt(r['last_month'])} ({ratio:.0%} of budget)")
            c3.markdown(f"<div style='text-align:right;font-weight:700;font-size:1.1rem'>{kzt(r['budget'])}</div>",
                        unsafe_allow_html=True)
