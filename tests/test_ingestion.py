import io
from pathlib import Path

import pandas as pd
import pytest

from src.ingestion import mask_text, parse_csv, parse_pdf
from src.ingestion.parsers import detect_format, parse_amount
from src.ingestion.schema import parse_dates

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.mark.parametrize("raw,expected", [
    ("- 12 500,00 ₸", -12500.0), ("+ 3 000,00 ₸", 3000.0), ("1,234.50", 1234.5), ("-200.00", -200.0),
    ("", None), (None, None), (42, 42.0),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_parse_dates_iso_is_not_dayfirst():
    s = parse_dates(pd.Series(["2026-06-01", "2026-06-02"]))
    assert s.iloc[0].month == 6 and s.iloc[0].day == 1


def test_parse_dates_dotted():
    assert parse_dates(pd.Series(["03.07.26"])).iloc[0] == pd.Timestamp("2026-07-03")
    assert parse_dates(pd.Series(["03.07.2026"])).iloc[0] == pd.Timestamp("2026-07-03")


def test_detect_format():
    assert detect_format(["Дата", "Сумма", "Операция", "Детали"]) == "kaspi"
    assert detect_format(["Дата операции", "Описание", "Сумма в валюте счета", "Остаток"]) == "halyk"
    assert detect_format(["date", "amount", "description", "balance"]) == "generic"
    with pytest.raises(ValueError):
        detect_format(["foo", "bar"])


@pytest.mark.parametrize("name", ["kaspi_statement.csv", "halyk_statement.csv", "generic_statement.csv"])
def test_parse_sample_csv(name):
    df = parse_csv(str(SAMPLE / name))
    assert len(df) > 50
    assert list(df.columns[:4]) == ["date", "amount", "description", "balance"]
    assert df["date"].min() >= pd.Timestamp("2026-06-01")
    assert (df["amount"] < 0).any() and (df["amount"] > 0).any()


def test_parse_csv_from_bytes():
    data = "date,amount,description,balance\n2026-06-01,-500,Покупка ONAY,1000\n".encode()
    df = parse_csv(io.BytesIO(data))
    assert df.iloc[0]["amount"] == -500


def test_parse_pdf():
    df = parse_pdf(str(SAMPLE / "statement.pdf"))
    assert len(df) > 20
    assert df["amount"].notna().all()


@pytest.mark.parametrize("text,leak", [
    ("Перевод Айгерим К. +7 701 123 45 67", "Айгерим"),
    ("Перевод Айгерим К. +7 701 123 45 67", "701"),
    ("Оплата картой 4400 4301 2345 6789", "6789"),
    ("Card 4400****6789 MAGNUM", "6789"),
    ("IBAN KZ86125KZT5004100100", "KZ86"),
    ("ИИН 990101300123", "990101300123"),
    ("mail aigerim@example.com", "aigerim"),
])
def test_masking_removes_personal_data(text, leak):
    assert leak not in mask_text(text)


def test_masking_keeps_merchants():
    assert mask_text("Покупка MAGNUM CASH&CARRY ALMATY") == "Покупка MAGNUM CASH&CARRY ALMATY"
    assert "магазина" in mask_text("возврат от магазина")
