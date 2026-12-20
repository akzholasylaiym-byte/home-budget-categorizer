"""CSV and PDF statement parsers. Three formats: Kaspi, Halyk, generic."""
from __future__ import annotations

import io
import re
from typing import BinaryIO

import pandas as pd

from .schema import normalize

# Column aliases per format (lower-cased header -> unified name)
FORMATS: dict[str, dict[str, str]] = {
    "kaspi": {"дата": "date", "сумма": "amount", "операция": "operation", "детали": "description"},
    "halyk": {
        "дата операции": "date",
        "описание": "description",
        "сумма в валюте счета": "amount",
        "остаток": "balance",
    },
    "generic": {"date": "date", "amount": "amount", "description": "description", "balance": "balance"},
}


_AMOUNT = re.compile(r"([+\-−–]?)\s*(\d[\d\s\u00a0]*(?:[.,]\d+)*)")


def parse_amount(value) -> float | None:
    """Parse '- 12 500,00 ₸', '+3 000', '1,234.50' into a float.

    Only the first number counts: a Kaspi cell for a foreign purchase reads
    '- 11 001,44 ₸ (- 23,20 USD)' and the USD part must be ignored.
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = _AMOUNT.search(str(value).replace("\u00a0", " "))
    if not m:
        return None
    neg = m.group(1) in ("-", "−", "–")
    s = re.sub(r"\s", "", m.group(2))
    if "," in s and "." in s:
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    if s.count(".") > 1:  # thousands separators such as 1.234.567
        s = s.replace(".", "", s.count(".") - 1)
    try:
        num = float(s)
    except ValueError:
        return None
    return -num if neg else num


def detect_format(columns: list[str]) -> str:
    """Pick the format whose aliases match the most headers."""
    cols = {c.strip().lower() for c in columns}
    best, score = "generic", 0
    for name, aliases in FORMATS.items():
        hit = len(cols & set(aliases))
        if hit > score:
            best, score = name, hit
    if score < 2:
        raise ValueError(f"Unknown statement format, columns: {sorted(cols)}")
    return best


def _from_frame(raw: pd.DataFrame) -> pd.DataFrame:
    fmt = detect_format(list(raw.columns))
    aliases = FORMATS[fmt]
    df = raw.rename(columns={c: aliases.get(c.strip().lower(), c) for c in raw.columns})
    df["amount"] = df["amount"].map(parse_amount)
    if fmt == "kaspi":
        # Kaspi puts the operation type in its own column; keep it in the description
        df["description"] = (df["operation"].astype(str) + " " + df["description"].astype(str)).str.strip()
    if "balance" in df.columns:
        df["balance"] = df["balance"].map(parse_amount)
    return normalize(df)


def parse_csv(source: str | BinaryIO) -> pd.DataFrame:
    """Read a CSV statement (any supported format) into the unified schema."""
    if hasattr(source, "read"):
        data = source.read()
        text = data.decode("utf-8-sig") if isinstance(data, bytes) else data
    else:
        with open(source, encoding="utf-8-sig") as fh:
            text = fh.read()
    sep = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    raw = pd.read_csv(io.StringIO(text), sep=sep, dtype=str)
    return _from_frame(raw)


def _cell(value) -> str:
    """Clean a PDF table cell: None -> '', collapse line breaks and spaces."""
    return "" if value is None else " ".join(str(value).split())


def _header_format(row: list[str]) -> str | None:
    """Return the statement format if this row looks like a transaction-table header."""
    try:
        return detect_format([c for c in row if c])
    except ValueError:
        return None


def tables_to_frame(tables: list[list[list]]) -> pd.DataFrame | None:
    """Turn the raw tables of a PDF into one transactions frame.

    Real statements (e.g. Kaspi Gold) contain several tables: a summary (balance, totals) and the
    transaction table, split over pages. We take the first row that looks like a known header,
    keep only rows of the same width after it, ignore other tables, drop empty columns and glue
    wrapped lines (a row with an empty date) to the previous transaction.
    """
    header: list[str] | None = None
    keep: list[int] = []
    date_i = desc_i = None
    rows: list[list[str]] = []
    for table in tables:
        for raw in table:
            row = [_cell(c) for c in raw]
            if not any(row):
                continue
            fmt = _header_format(row)
            if fmt:
                if header is None:
                    header = row
                    keep = [i for i, c in enumerate(row) if c]
                    aliases = FORMATS[fmt]
                    names = {i: aliases.get(c.lower()) for i, c in enumerate(row)}
                    date_i = next((i for i, n in names.items() if n == "date"), None)
                    desc_i = next((i for i, n in names.items() if n == "description"), None)
                continue  # header repeated on a new page
            if header is None or len(row) != len(header):
                continue  # summary tables and other blocks
            if date_i is not None and not row[date_i]:
                if rows and desc_i is not None:  # wrapped text of the previous transaction
                    extra = " ".join(c for c in row if c)
                    rows[-1][desc_i] = (rows[-1][desc_i] + " " + extra).strip()
                continue
            rows.append(row)
    if header is None or not rows:
        return None
    return pd.DataFrame([[r[i] for i in keep] for r in rows], columns=[header[i] for i in keep])


_PDF_LINE = re.compile(
    r"^(?P<date>\d{2}\.\d{2}\.\d{2,4})\s+(?P<amount>[+\-−–]\s?[\d\s\u00a0]+[,.]\d{2})\s*₸?\s+"
    r"(?P<operation>\S+)\s*(?P<details>.*)$"
)


def text_to_frame(text: str) -> pd.DataFrame | None:
    """Fallback for PDFs without detectable tables: one transaction per text line.

    Matches Kaspi-style lines such as '01.12.24  - 2 500,00 ₸  Покупка  MAGNUM'.
    """
    rows = []
    for line in text.splitlines():
        m = _PDF_LINE.match(" ".join(line.split()))
        if m:
            amount = m["amount"].replace("−", "-").replace("–", "-")
            rows.append([m["date"], amount, m["operation"], m["details"]])
    if not rows:
        return None
    return pd.DataFrame(rows, columns=["Дата", "Сумма", "Операция", "Детали"])


def parse_pdf(source: str | BinaryIO) -> pd.DataFrame:
    """Extract transactions from a text PDF statement (tables first, then text lines)."""
    import pdfplumber

    tables, text = [], []
    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            tables.extend(page.extract_tables())
            text.append(page.extract_text() or "")
    raw = tables_to_frame(tables)
    if raw is None:
        raw = text_to_frame("\n".join(text))
    if raw is None:
        raise ValueError(
            "No transaction table found in the PDF. Supported: Kaspi, Halyk and generic statements "
            "with a header row (date, amount, description). Scanned PDFs are not supported; try the CSV export."
        )
    return _from_frame(raw)


def parse_statement(name: str, source) -> pd.DataFrame:
    """Dispatch by file extension."""
    if name.lower().endswith(".pdf"):
        return parse_pdf(source)
    return parse_csv(source)
