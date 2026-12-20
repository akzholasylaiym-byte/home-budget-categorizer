"""Mask personal data in transaction descriptions before any LLM call."""
from __future__ import annotations

import re

_PHONE = re.compile(r"(\+?7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
_CARD = re.compile(r"\b(?:\d[ \-]?){12,19}\b")
_MASKED_CARD = re.compile(r"\b\d{4}\*{2,}\d{2,4}\b|\*{2,}\d{4}")
_IBAN = re.compile(r"\bKZ\d{2}[A-Z0-9]{13,16}\b", re.IGNORECASE)
_IIN = re.compile(r"\b\d{12}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
# "Перевод Айгерим К." / "Transfer to Aigerim K." -> person name after a transfer keyword
_PERSON = re.compile(
    r"(?P<kw>(?i:перевод от|перевод для|перевод|пополнение от|пополнение|аударым|transfer to|transfer from|от|для)\s+)"
    r"(?P<name>[A-ZА-ЯЁӘƏҒҚҢӨҰҮҺІ][a-zа-яёәəғқңөұүһі]+(\s+[A-ZА-ЯЁӘƏҒҚҢӨҰҮҺІ][a-zа-яёәəғқңөұүһі]*\.?)?)"
)


def mask_text(text: str) -> str:
    """Replace phones, cards, IBANs, IINs, emails and person names with tags."""
    if not text:
        return text
    s = _EMAIL.sub("<EMAIL>", text)
    s = _IBAN.sub("<IBAN>", s)
    s = _MASKED_CARD.sub("<CARD>", s)
    s = _CARD.sub("<CARD>", s)
    s = _IIN.sub("<ID>", s)
    s = _PHONE.sub("<PHONE>", s)
    s = _PERSON.sub(lambda m: m.group("kw") + "<PERSON>", s)
    return s


def mask_series(values):
    """Mask an iterable of strings; returns a list."""
    return [mask_text(str(v)) for v in values]
