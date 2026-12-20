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


def test_pdf_tables_with_summary_and_wrapped_rows():
    from src.ingestion.parsers import _from_frame, tables_to_frame

    summary = [["Доступно на 20.12.26", "Пополнения", "Покупки"], ["150 000,00 ₸", "+ 520 000,00 ₸", "- 370 000,00 ₸"]]
    page1 = [
        ["Дата", "Сумма", "Операция", None, "Детали"],
        ["01.12.26", "- 2 500,00 ₸", "Покупка", None, "MAGNUM CASH&CARRY"],
        ["", "", "", None, "ALMATY"],  # wrapped line
        ["02.12.26", "+ 10 000,00 ₸", "Перевод", None, "Айгерим К."],
    ]
    page2 = [
        ["Дата", "Сумма", "Операция", None, "Детали"],  # header repeated on the next page
        ["03.12.26", "- 200,00 ₸", "Покупка", None, "ONAY"],
    ]
    raw = tables_to_frame([summary, page1, page2])
    assert list(raw.columns) == ["Дата", "Сумма", "Операция", "Детали"]
    df = _from_frame(raw)
    assert len(df) == 3
    assert df["amount"].tolist() == [-2500.0, 10000.0, -200.0]
    assert "ALMATY" in df["description"].iloc[0]
    assert df["date"].iloc[0] == pd.Timestamp("2026-12-01")


def test_pdf_text_fallback():
    from src.ingestion.parsers import _from_frame, text_to_frame

    text = "Выписка по Kaspi Gold\n01.12.26  - 2 500,00 ₸  Покупка  MAGNUM\n02.12.26 + 10 000,00 ₸ Пополнение С карты\nИтого"
    df = _from_frame(text_to_frame(text))
    assert len(df) == 2 and df["amount"].tolist() == [-2500.0, 10000.0]


def test_pdf_without_transactions_gives_clear_error(tmp_path):
    from reportlab.pdfgen import canvas

    path = tmp_path / "empty.pdf"
    c = canvas.Canvas(str(path))
    c.drawString(100, 750, "Hello, no table here")
    c.save()
    with pytest.raises(ValueError, match="No transaction table"):
        parse_pdf(str(path))


def test_amount_with_foreign_currency_note():
    # Kaspi prints the original currency under the KZT amount for purchases abroad
    assert parse_amount("- 11 001,44 ₸\n(- 23,20 USD)") == -11001.44
    assert parse_amount("- 11 001,44 ₸ (- 23,20 USD)") == -11001.44


def test_masking_incoming_transfers_and_kazakh_letters():
    assert "Əлия" not in mask_text("Пополнение Əлия К.")
    assert "Данияр" not in mask_text("Пополнение Данияр С.")
    assert mask_text("Пополнение С карты другого банка") == "Пополнение С карты другого банка"
