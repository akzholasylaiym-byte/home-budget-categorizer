import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion import normalize  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402


class FakeLLM(LLMClient):
    """Offline stand-in for the LLM: answers from a dict and records every prompt."""

    def __init__(self, answers: dict[str, str] | None = None, raw: str | None = None):
        super().__init__(provider="fake")
        self.answers = answers or {}
        self.raw = raw
        self.prompts: list[str] = []

    @property
    def available(self) -> bool:
        return True

    def complete(self, prompt: str, system: str = "") -> str:
        self.calls += 1
        self.prompts.append(prompt)
        if self.raw is not None:
            return self.raw
        if "Merchants:" in prompt:
            merchants = json.loads(prompt.split("Merchants:", 1)[1])
            return "```json\n" + json.dumps({m: self.answers.get(m, "Other") for m in merchants}) + "\n```"
        return "Пояснение."


@pytest.fixture
def fake_llm():
    return FakeLLM


def make_df(rows):
    """rows: list of (date, amount, description)."""
    return normalize(pd.DataFrame(rows, columns=["date", "amount", "description"]))


@pytest.fixture
def mk():
    return make_df
