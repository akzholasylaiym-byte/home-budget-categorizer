"""Synthetic bank statements with ground-truth labels. No real people or real data.

Used for the demo files in data/sample and for every evaluation in eval/.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd


@dataclass(frozen=True)
class Merchant:
    text: str          # what the bank prints
    category: str      # ground truth
    low: int           # amount range, KZT
    high: int
    per_month: float   # expected number of purchases per month
    in_rules: bool     # covered by the rule dictionary? (documented for the evaluation)


CATALOG: list[Merchant] = [
    # groceries
    Merchant("MAGNUM CASH&CARRY ALMATY", "Groceries", 3000, 25000, 5, True),
    Merchant("SMALL #{n} ALMATY", "Groceries", 800, 6000, 6, True),
    Merchant("GALMART ESENTAI", "Groceries", 5000, 30000, 1, True),
    Merchant("AIRBA FRESH #{n}", "Groceries", 1500, 9000, 2, False),
    Merchant("TOIMART ALMATY", "Groceries", 2000, 12000, 1, False),
    # cafes
    Merchant("STARBUCKS DOSTYK PLAZA", "Cafes & Restaurants", 1800, 4500, 3, True),
    Merchant("COFFEEDAY #{n}", "Cafes & Restaurants", 900, 2500, 4, True),
    Merchant("KFC MEGA ALMATY", "Cafes & Restaurants", 2500, 6000, 1, True),
    Merchant("DODO PIZZA ALMATY", "Cafes & Restaurants", 4000, 11000, 1, False),
    Merchant("SUSHI MASTER #{n}", "Cafes & Restaurants", 5000, 14000, 0.7, False),
    Merchant("NAVAT CAFE", "Cafes & Restaurants", 6000, 18000, 0.6, False),
    # delivery
    Merchant("WOLT KAZAKHSTAN", "Food Delivery", 3500, 9000, 2, True),
    Merchant("GLOVO*ORDER", "Food Delivery", 3000, 8000, 1.5, True),
    Merchant("YANDEX EDA", "Food Delivery", 3000, 9000, 1, False),
    # transport
    Merchant("YANDEX GO TAXI", "Transport", 900, 3500, 7, True),
    Merchant("ONAY ALMATY", "Transport", 200, 200, 10, True),
    Merchant("HELIOS AZS #{n}", "Transport", 8000, 20000, 1.5, False),
    Merchant("SINOOIL AZS", "Transport", 8000, 18000, 1, False),
    # health
    Merchant("EUROPHARMA #{n}", "Health", 1500, 12000, 1.5, True),
    Merchant("INVIVO LAB", "Health", 6000, 25000, 0.3, False),
    Merchant("DOCTOR ZHUMAN CLINIC", "Health", 8000, 20000, 0.2, False),
    # shopping
    Merchant("TECHNODOM ONLINE", "Shopping", 10000, 80000, 0.3, True),
    Merchant("WILDBERRIES KZ", "Shopping", 3000, 25000, 1.5, True),
    Merchant("MARWIN BOOKS", "Shopping", 3000, 12000, 0.4, False),
    Merchant("LC WAIKIKI MEGA", "Shopping", 8000, 30000, 0.4, False),
    Merchant("FLIP.KZ", "Shopping", 4000, 20000, 0.5, False),
    # entertainment
    Merchant("KINOPARK 11 ESENTAI", "Entertainment", 2500, 6000, 0.8, True),
    Merchant("CHAPLIN CINEMAS MEGA", "Entertainment", 2500, 6000, 0.5, True),
    Merchant("TICKETON.KZ", "Entertainment", 5000, 20000, 0.3, False),
    Merchant("BOWLING CITY", "Entertainment", 6000, 15000, 0.2, False),
    # education
    Merchant("COURSERA.ORG", "Education", 20000, 25000, 0.2, True),
    Merchant("SKILLBOX ONLINE", "Education", 15000, 30000, 0.2, False),
    Merchant("MESKEN BOOKSHOP", "Education", 2000, 8000, 0.2, False),
]

# fixed monthly payments: text, category, amount, day of month, in_rules
RECURRING = [
    ("АРЕНДА КВАРТИРЫ ИП НУРЛАНОВ", "Rent", 180000, 3, True),
    ("SPOTIFY P2B5", "Subscriptions", 1990, 12, True),
    ("NETFLIX.COM", "Subscriptions", 3990, 15, True),
    ("GOOGLE ONE STORAGE", "Subscriptions", 990, 20, False),
    ("KCELL MOBILE", "Mobile & Internet", 4500, 5, True),
    ("KAZAKHTELECOM INTERNET", "Mobile & Internet", 7990, 7, True),
]
UTILITIES = [("ALSECO KOMMUNALNYE", 14000, 26000, True), ("ALMATYENERGOSBYT", 5000, 9000, True)]
FIRST_NAMES = ["Айгерим", "Данияр", "Асель", "Ерлан", "Мадина", "Тимур"]


def _phone(rng: random.Random) -> str:
    return f"+7 70{rng.randint(0, 9)} {rng.randint(100, 999)} {rng.randint(10, 99)} {rng.randint(10, 99)}"


def generate_transactions(months: int = 6, start: date = date(2026, 6, 1), seed: int = 42) -> pd.DataFrame:
    """Generate `months` of transactions with true labels.

    Columns: date, amount, operation, details, true_category, in_rules.
    """
    rng = random.Random(seed)
    rows = []
    for m in range(months):
        y, mo = start.year + (start.month - 1 + m) // 12, (start.month - 1 + m) % 12 + 1
        first = date(y, mo, 1)
        days = ((date(y + (mo == 12), mo % 12 + 1, 1)) - first).days

        def day(d: int | None = None) -> date:
            return first + timedelta(days=(d - 1) if d else rng.randrange(days))

        rows.append((day(1), 520000, "Пополнение", "ЗАРПЛАТА ТОО DALA ANALYTICS", "Income", True))
        for text, cat, amt, d, inr in RECURRING:
            rows.append((day(d), -amt, "Покупка", text, cat, inr))
        for text, lo, hi, inr in UTILITIES:
            rows.append((day(10), -rng.randint(lo, hi), "Покупка", text, "Utilities", inr))
        for mer in CATALOG:
            n = _poisson(rng, mer.per_month)
            for _ in range(n):
                amt = mer.low if mer.low == mer.high else rng.randint(mer.low, mer.high) // 10 * 10
                text = mer.text.format(n=rng.randint(10, 99))
                rows.append((day(), -amt, "Покупка", text, mer.category, mer.in_rules))
        for _ in range(rng.randint(2, 4)):
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice('АБДЕКМНСТ')}."
            rows.append((day(), -rng.randint(3, 30) * 1000, "Перевод", f"{name} {_phone(rng)}", "Transfers", True))
        if rng.random() < 0.6:
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice('АБДЕКМНСТ')}."
            rows.append((day(), rng.randint(5, 40) * 1000, "Перевод", f"от {name}", "Income", True))
        if rng.random() < 0.7:
            rows.append((day(), -rng.choice([10000, 20000, 30000]), "Снятие", "Снятие наличных ATM HALYK BANK",
                         "Cash", True))

    df = pd.DataFrame(rows, columns=["date", "amount", "operation", "details", "true_category", "in_rules"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date", kind="stable").reset_index(drop=True)
    df["balance"] = 300000 + df["amount"].cumsum()
    return df


def _poisson(rng: random.Random, lam: float) -> int:
    """Small Poisson sampler (Knuth), enough for lam < 15."""
    import math

    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _kzt(v: float) -> str:
    sign = "-" if v < 0 else "+"
    return f"{sign} {abs(v):,.2f} ₸".replace(",", " ").replace(".", ",")


def to_kaspi(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"Дата": df["date"].dt.strftime("%d.%m.%y"), "Сумма": df["amount"].map(_kzt),
                         "Операция": df["operation"], "Детали": df["details"]})


def to_halyk(df: pd.DataFrame) -> pd.DataFrame:
    desc = df["operation"].where(df["operation"] != "Покупка", "Оплата") + " " + df["details"]
    return pd.DataFrame({"Дата операции": df["date"].dt.strftime("%d.%m.%Y"), "Описание": desc,
                         "Сумма в валюте счета": df["amount"].map(lambda v: f"{v:.2f}"),
                         "Остаток": df["balance"].map(lambda v: f"{v:.2f}")})


def to_generic(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"date": df["date"].dt.strftime("%Y-%m-%d"), "amount": df["amount"],
                         "description": df["operation"] + " " + df["details"], "balance": df["balance"]})


def inject_anomalies(df: pd.DataFrame, seed: int = 0, n_each: int = 5) -> pd.DataFrame:
    """Add labelled anomalies (spike, duplicate, new merchant) to a generated statement.

    Anomalies are placed after the first month so the detector has history. Adds column is_anomaly.
    """
    rng = random.Random(seed)
    base = df.copy()
    base["is_anomaly"] = False
    later = base[(base["date"] >= base["date"].min() + pd.Timedelta(days=35)) & (base["operation"] == "Покупка")]
    cand = later[later["true_category"].isin(["Groceries", "Cafes & Restaurants", "Transport", "Shopping",
                                              "Food Delivery", "Health", "Entertainment"])]
    new_rows = []
    for idx in rng.sample(list(cand.index), n_each):  # spikes: x6-x10 the normal amount at a known merchant
        r = base.loc[idx].copy()
        r["amount"] = r["amount"] * rng.uniform(6, 10)
        r["is_anomaly"] = True
        new_rows.append(r)
    for idx in rng.sample(list(cand.index), n_each):  # duplicates: same charge the same or next day
        r = base.loc[idx].copy()
        r["date"] = r["date"] + pd.Timedelta(days=rng.choice([0, 1]))
        r["is_anomaly"] = True
        new_rows.append(r)
    strangers = ["LUXURY WATCH BOUTIQUE", "ELECTRO MARKET PRO", "GOLDEN JEWELRY KZ", "TRAVEL AGENCY ASIA",
                 "PREMIUM SPA CENTER", "AUTO PARTS 24", "GADGET STORE ONLINE"]
    for name in rng.sample(strangers, n_each):  # new merchant, large amount
        r = base.loc[rng.choice(list(cand.index))].copy()
        r["details"] = name
        r["amount"] = -rng.randint(60, 200) * 1000
        r["true_category"] = "Shopping"
        r["is_anomaly"] = True
        new_rows.append(r)
    out = pd.concat([base, pd.DataFrame(new_rows)], ignore_index=True)
    return out.sort_values("date", kind="stable").reset_index(drop=True)
