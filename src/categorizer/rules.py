"""Merchant normalization and the rule dictionary (keyword -> category)."""
from __future__ import annotations

import re

CATEGORIES = [
    "Groceries",
    "Cafes & Restaurants",
    "Food Delivery",
    "Transport",
    "Utilities",
    "Mobile & Internet",
    "Health",
    "Shopping",
    "Entertainment",
    "Subscriptions",
    "Education",
    "Rent",
    "Transfers",
    "Cash",
    "Income",
    "Other",
]

# Keyword (upper case, matched as a substring of the normalized merchant) -> category.
RULES: dict[str, str] = {
    # groceries
    "MAGNUM": "Groceries", "SMALL": "Groceries", "GALMART": "Groceries", "ANVAR": "Groceries",
    "ARBUZ": "Groceries", "SKIF": "Groceries",
    # cafes
    "STARBUCKS": "Cafes & Restaurants", "COFFEEDAY": "Cafes & Restaurants", "KFC": "Cafes & Restaurants",
    "BURGER KING": "Cafes & Restaurants", "SALAM BRO": "Cafes & Restaurants", "LANZHOU": "Cafes & Restaurants",
    # delivery
    "WOLT": "Food Delivery", "GLOVO": "Food Delivery", "CHOCOFOOD": "Food Delivery",
    # transport
    "YANDEX GO": "Transport", "YANDEX.GO": "Transport", "ONAY": "Transport", "INDRIVE": "Transport",
    "AVTOBYS": "Transport",
    # utilities
    "ALSECO": "Utilities", "ENERGO": "Utilities",
    # mobile
    "KCELL": "Mobile & Internet", "BEELINE": "Mobile & Internet", "TELE2": "Mobile & Internet",
    "KAZAKHTELECOM": "Mobile & Internet",
    # health
    "EUROPHARMA": "Health", "SADYKHAN": "Health", "APTEKA": "Health",
    # shopping
    "TECHNODOM": "Shopping", "SULPAK": "Shopping", "WILDBERRIES": "Shopping", "KASPI MAGAZIN": "Shopping",
    "МАГАЗИНЕ НА KASPI": "Shopping", "ZARA": "Shopping", "NEW YORKER": "Shopping", "ЗОЛОТОЕ ЯБЛОКО": "Shopping",
    # entertainment
    "KINOPARK": "Entertainment", "CHAPLIN": "Entertainment",
    # subscriptions
    "SPOTIFY": "Subscriptions", "NETFLIX": "Subscriptions", "YANDEX PLUS": "Subscriptions",
    "ICLOUD": "Subscriptions", "APPLE.COM": "Subscriptions", "CLAUDE": "Subscriptions", "OPENAI": "Subscriptions",
    # education
    "COURSERA": "Education", "UDEMY": "Education",
    # rent / transfers / cash / income
    "АРЕНДА": "Rent", "RENT": "Rent",
    "ПЕРЕВОД": "Transfers", "TRANSFER": "Transfers",
    "СНЯТИЕ": "Cash", "ATM": "Cash", "БАНКОМАТ": "Cash",
    "ЗАРПЛАТА": "Income", "SALARY": "Income", "ПОПОЛНЕНИЕ": "Income",
}

_NOISE = re.compile(
    r"\b(ПОКУПКА|ОПЛАТА|PURCHASE|PAYMENT|POS|ALMATY|АЛМАТЫ|ASTANA|АСТАНА|KZ|KAZ|ТОО|LLP|ИП)\b",
    re.IGNORECASE,
)


def normalize_merchant(description: str) -> str:
    """'Покупка MAGNUM CASH&CARRY ALMATY #123' -> 'MAGNUM CASH&CARRY'."""
    s = str(description).upper()
    s = re.sub(r"<[A-Z]+>", " ", s)          # masked tokens
    s = re.sub(r"[#№]\s*\d+", " ", s)       # store numbers
    s = _NOISE.sub(" ", s)
    s = re.sub(r"\b\d+\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -*,.")
    return s


def rule_category(merchant: str, amount: float | None = None) -> str | None:
    """Return a category if a rule matches, else None. Positive amounts are income unless a transfer."""
    m = merchant.upper()
    for kw in sorted(RULES, key=len, reverse=True):  # longest keyword wins
        if kw in m:
            cat = RULES[kw]
            if cat == "Transfers" and amount is not None and amount > 0:
                return "Income"
            return cat
    return None
