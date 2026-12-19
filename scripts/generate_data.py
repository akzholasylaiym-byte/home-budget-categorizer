"""Write the synthetic demo statements and evaluation sets.

Run from the repository root:  python -m scripts.generate_data
"""
from __future__ import annotations

from pathlib import Path

from src.synthetic import generate_transactions, to_generic, to_halyk, to_kaspi

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"
EVAL = ROOT / "data" / "eval"


def write_pdf(df, path: Path) -> None:
    """Simple text PDF with one table (generic columns), to demo the PDF parser."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

    data = [list(df.columns)] + [[str(v) for v in row] for row in df.itertuples(index=False)]
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey)]))
    doc.build([table])


def main() -> None:
    SAMPLE.mkdir(parents=True, exist_ok=True)
    EVAL.mkdir(parents=True, exist_ok=True)

    main_df = generate_transactions(months=6, seed=42)
    to_kaspi(main_df).to_csv(SAMPLE / "kaspi_statement.csv", sep=";", index=False)
    to_halyk(generate_transactions(months=4, seed=7)).to_csv(SAMPLE / "halyk_statement.csv", sep=";", index=False)
    to_generic(generate_transactions(months=3, seed=11)).to_csv(SAMPLE / "generic_statement.csv", index=False)
    pdf_src = to_generic(generate_transactions(months=2, seed=5))
    # ASCII-only PDF (default PDF fonts have no Cyrillic): keep latin merchants only
    pdf_src = pdf_src[pdf_src["description"].str.contains("Покупка")].copy()
    pdf_src["description"] = pdf_src["description"].str.replace("Покупка ", "", regex=False)
    write_pdf(pdf_src, SAMPLE / "statement.pdf")

    # Labelled set for categorization: a different seed from the demo files
    lab = generate_transactions(months=3, seed=2026)
    lab = to_generic(lab).assign(true_category=lab["true_category"], in_rules=lab["in_rules"])
    lab.to_csv(EVAL / "labeled_transactions.csv", index=False)
    print(f"wrote demo files to {SAMPLE} and {len(lab)} labelled rows to {EVAL}")


if __name__ == "__main__":
    main()
