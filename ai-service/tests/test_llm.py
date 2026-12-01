"""LLM 层单测：抽取、翻译式话术、护栏与回退（不联网）。"""
import pytest

from app.llm.client import parse_json_block
from app.llm.extract import llm_extract_complaint
from app.llm.reply import build_fact_sentence, compose_reply_llm, template_reply


class FakeClient:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append(messages)
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


class Ticket:
    buyer_lang = "pt"
    buyer_message = "Recebi o produto quebrado, quero reembolso total!"
    ticket_no = "OL-TEST-1"


class Verdict:
    status = "eligible"
    liability = "seller"
    citations = [{"rule_id": "SHOPEE-BR-RF-5a"}, {"rule_id": "SHOPEE-BR-RF-1.2a"}]


GOOD_JSON = """```json
{"type": "damaged", "demand": "refund_full", "evidence": ["photo"],
 "seller_fault": true, "confidence": 0.92}
```"""

REFUND = {"amount": "18.12", "currency": "BRL"}
def test_parse_json_block_handles_fences():
    assert parse_json_block(GOOD_JSON)["type"] == "damaged"
    assert parse_json_block("no json here") is None


def test_extract_success():
    out = llm_extract_complaint({"buyer_message": "quebrado"}, FakeClient(GOOD_JSON))
    assert out["type"] == "damaged"
    assert out["seller_fault"] is True
    assert out["method"] == "llm"


def test_extract_invalid_type_returns_none():
    bad = '{"type": "exploded", "demand": "refund_full", "confidence": 0.9}'
    assert llm_extract_complaint({"buyer_message": "x"}, FakeClient(bad)) is None


def test_extract_non_json_returns_none():
    assert llm_extract_complaint({"buyer_message": "x"}, FakeClient("抱歉我不能判断")) is None


def test_extract_without_client_returns_none():
    assert llm_extract_complaint({"buyer_message": "x"}, None) is None


def test_extract_llm_failure_returns_none():
    from app.llm.client import LLMError

    assert llm_extract_complaint({"buyer_message": "x"}, FakeClient(LLMError("boom"))) is None
def test_fact_sentence_contains_amount_and_rules():
    s = build_fact_sentence(Verdict(), REFUND, "OL-1", ["RF-5a"])
    assert "18.12" in s and "BRL" in s and "RF-5a" in s
    assert "保证" not in s
def test_reply_success():
    text = "Olá! Reembolso de 18.12 BRL aprovado. (SHOPEE-BR-RF-5a)"
    assert compose_reply_llm(Ticket(), Verdict(), REFUND, FakeClient(text)) == text


def test_reply_missing_citation_is_appended():
    out = compose_reply_llm(Ticket(), Verdict(), REFUND, FakeClient("Reembolso de 18.12 BRL aprovado."))
    assert "SHOPEE-BR-RF-5a" in out


def test_reply_missing_amount_returns_none():
    out = compose_reply_llm(Ticket(), Verdict(), REFUND, FakeClient("Seu reembolso foi aprovado."))
    assert out is None


def test_reply_banned_phrase_returns_none():
    out = compose_reply_llm(
        Ticket(), Verdict(), REFUND, FakeClient("Com certeza, 18.12 BRL, RF-5a.")
    )
    assert out is None


def test_reply_too_long_returns_none():
    out = compose_reply_llm(Ticket(), Verdict(), REFUND, FakeClient("18.12 " + "好的" * 300))
    assert out is None


def test_reply_without_client_returns_none():
    assert compose_reply_llm(Ticket(), Verdict(), REFUND, None) is None
def test_template_reply_portuguese():
    text = template_reply(Ticket(), Verdict(), REFUND, ["SHOPEE-BR-RF-5a"])
    assert "18.12" in text and "SHOPEE-BR-RF-5a" in text
    assert text.startswith("Olá")


def test_template_reply_chinese_default():
    class ZhTicket(Ticket):
        buyer_lang = "zh"

    text = template_reply(ZhTicket(), Verdict(), REFUND, [])
    assert "18.12" in text
