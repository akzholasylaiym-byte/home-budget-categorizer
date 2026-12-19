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


def parse_amount(value) -> float | None:
    """Parse '- 12 500,00 ₸', '+3 000', '1,234.50' into a float."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace("\u00a0", " ").replace("₸", "").replace("KZT", "").strip()
    neg = s.startswith("-") or s.startswith("−")
    s = re.sub(r"[^\d,.\-]", "", s).lstrip("-")
    if "," in s and "." in s:
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    if not s:
        return None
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


def parse_pdf(source: str | BinaryIO) -> pd.DataFrame:
    """Extract the transaction table from a text PDF statement."""
    import pdfplumber

    frames = []
    header = None
    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                rows = [r for r in table if r and any(cell for cell in r)]
                if not rows:
                    continue
                if header is None:
                    header, rows = rows[0], rows[1:]
                elif rows[0] == header:
                    rows = rows[1:]
                frames.append(pd.DataFrame(rows, columns=header))
    if not frames:
        raise ValueError("No tables found in PDF")
    return _from_frame(pd.concat(frames, ignore_index=True))


def parse_statement(name: str, source) -> pd.DataFrame:
    """Dispatch by file extension."""
    if name.lower().endswith(".pdf"):
        return parse_pdf(source)
    return parse_csv(source)
