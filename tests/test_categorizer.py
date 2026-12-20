from src.categorizer import categorize, normalize_merchant, rule_category
from src.categorizer.hybrid import BATCH_SIZE
from src.llm import MerchantCache


def test_normalize_merchant():
    assert normalize_merchant("Покупка MAGNUM CASH&CARRY ALMATY #123") == "MAGNUM CASH&CARRY"
    assert normalize_merchant("Оплата SMALL 45 ALMATY") == "SMALL"


def test_rule_category():
    assert rule_category("MAGNUM CASH&CARRY") == "Groceries"
    assert rule_category("YANDEX GO TAXI") == "Transport"
    assert rule_category("ПЕРЕВОД", amount=-5000) == "Transfers"
    assert rule_category("ПЕРЕВОД", amount=5000) == "Income"
    assert rule_category("UNKNOWN SHOP") is None


def test_rules_mode_never_calls_llm(mk, fake_llm):
    llm = fake_llm()
    df = mk([("2026-06-01", -1000, "Покупка MAGNUM"), ("2026-06-02", -900, "Покупка AIRBA FRESH")])
    out, st = categorize(df, client=llm, mode="rules")
    assert llm.calls == 0
    assert out["category"].tolist() == ["Groceries", "Other"]
    assert st.fallback == 1


def test_hybrid_sends_only_unknown_and_caches(mk, fake_llm):
    llm = fake_llm({"AIRBA FRESH": "Groceries"})
    cache = MerchantCache(":memory:")
    df = mk([("2026-06-01", -1000, "Покупка MAGNUM"), ("2026-06-02", -900, "Покупка AIRBA FRESH #12"),
             ("2026-06-03", -800, "Покупка AIRBA FRESH #40")])
    out, st = categorize(df, client=llm, cache=cache, mode="hybrid")
    assert out["category"].tolist() == ["Groceries", "Groceries", "Groceries"]
    assert out["cat_source"].tolist() == ["rule", "llm", "llm"]
    assert st.llm_calls == 1 and "MAGNUM" not in llm.prompts[0]
    # second run: served from the cache, no new LLM call
    out2, st2 = categorize(df, client=llm, cache=cache, mode="hybrid")
    assert st2.llm_calls == 0 and st2.by_cache == 2


def test_hybrid_masks_before_llm(mk, fake_llm):
    llm = fake_llm()
    df = mk([("2026-06-01", -5000, "Оплата ЖКХ Данияр С. +7 707 111 22 33")])
    categorize(df, client=llm, mode="llm")
    assert "Данияр" not in llm.prompts[0] and "707" not in llm.prompts[0]


def test_invalid_llm_category_becomes_other(mk, fake_llm):
    llm = fake_llm({"NEW PLACE": "Luxury Stuff"})
    out, _ = categorize(mk([("2026-06-01", -100, "NEW PLACE")]), client=llm, mode="llm")
    assert out["category"].iloc[0] == "Other"


def test_bad_json_is_handled(mk, fake_llm):
    llm = fake_llm(raw="sorry, I cannot")
    out, st = categorize(mk([("2026-06-01", -100, "NEW PLACE")]), client=llm, mode="llm")
    assert out["category"].iloc[0] == "Other" and st.errors


def test_batching(mk, fake_llm):
    llm = fake_llm()
    rows = [("2026-06-01", -100, f"SHOP {chr(65 + i // 26)}{chr(65 + i % 26)}") for i in range(BATCH_SIZE + 5)]
    _, st = categorize(mk(rows), client=llm, mode="llm")
    assert st.llm_calls == 2


def test_placeholder_key_disables_llm(monkeypatch):
    from src.llm.client import LLMClient
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "сюда_вставьте_ключ")
    assert not LLMClient.from_env().available
    monkeypatch.setenv("LLM_API_KEY", "gsk_" + "a" * 40)
    assert LLMClient.from_env().available


def test_llm_answer_case_and_list_format(mk, fake_llm):
    import json
    llm = fake_llm(raw=json.dumps([{"merchant": "airba fresh", "category": "groceries"}]))
    out, st = categorize(mk([("2026-06-01", -100, "AIRBA FRESH")]), client=llm, mode="llm")
    assert out["category"].iloc[0] == "Groceries" and not st.errors


def test_network_error_is_retried(monkeypatch):
    import requests
    from src.llm import client as cl
    monkeypatch.setattr(cl.time, "sleep", lambda s: None)
    c = cl.LLMClient(provider="groq", api_key="gsk_" + "a" * 40, model="m")
    calls = []

    def flaky(prompt, system):
        calls.append(1)
        if len(calls) == 1:
            raise requests.exceptions.SSLError("self-signed certificate")
        return "ok"

    monkeypatch.setattr(c, "_groq", flaky)
    assert c.complete("hi") == "ok" and len(calls) == 2


def test_rules_for_common_kaspi_merchants():
    assert rule_category(normalize_merchant("Покупка Билет Avtobys. Оплата проезда")) == "Transport"
    assert rule_category(normalize_merchant("Покупка В Магазине на Kaspi.kz")) == "Shopping"
    assert rule_category(normalize_merchant("Покупка ANTHROPIC* CLAUDE SUB")) == "Subscriptions"
