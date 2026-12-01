"""检索层单测：切块、过滤表达式、假向量后端（不依赖 Milvus / 网络）。"""
from datetime import date

import pytest

from app.retrieval.chunker import build_chunks, split_text
from app.retrieval.embedder import HashEmbedder, l2_normalize
from app.retrieval.retriever import build_filter


def test_short_text_keeps_single_chunk():
    assert split_text("48 小时内发货。") == ["48 小时内发货。"]


def test_long_text_splits_by_sentence():
    text = "规则一。" * 80  # 每条 4 字，共 320 字
    chunks = split_text(text, max_len=40)
    assert len(chunks) > 1
    assert all(len(c) <= 40 for c in chunks)


def test_overlong_single_sentence_is_hard_split():
    chunks = split_text("啊" * 100, max_len=30)
    assert all(len(c) <= 30 for c in chunks)
    assert sum(len(c) for c in chunks) == 100


def test_build_chunks_carries_traceable_fields():
    rule = {
        "rule_id": "R-质量-02",
        "version": "v1",
        "title": "商品破损责任",
        "text": "卖家承担退款及来回运费。",
        "platform": "shopee",
        "country": "BR",
        "category": "",
        "status": "active",
        "effect": "seller_liable",
        "effective_from": 20240101,
        "effective_to": 0,
        "is_placeholder": True,
    }
    chunks = build_chunks(rule)
    assert len(chunks) == 1
    c = chunks[0]
    assert c["pk"] == "R-质量-02#v1#0"
    assert c["rule_id"] == "R-质量-02"
    assert c["is_placeholder"] is True
    assert "商品破损责任" in c["text"]


def test_filter_excludes_placeholder_by_default():
    expr = build_filter(platform="shopee", country="BR")
    assert 'platform == "shopee"' in expr
    assert 'country == "BR"' in expr
    assert "is_placeholder == false" in expr


def test_filter_with_date_uses_effective_window():
    expr = build_filter(on_date=date(2025, 3, 21))
    assert "effective_from <= 20250321" in expr
    assert "effective_to == 0 or effective_to >= 20250321" in expr


def test_filter_include_placeholder_switch():
    assert "is_placeholder" not in build_filter(include_placeholder=True)


def test_filter_escapes_quotes():
    expr = build_filter(platform='shop"ee')
    assert 'shop"ee' not in expr


def test_hash_embedder_is_deterministic_and_normalized():
    emb = HashEmbedder(dim=32)
    a = emb.embed(["同一句话"])[0]
    b = emb.embed(["同一句话"])[0]
    assert a == b
    assert len(a) == 32
    assert pytest.approx(sum(x * x for x in a), rel=1e-6) == 1.0
    assert a != emb.embed(["另一句话"])[0]


def test_l2_normalize_zero_vector():
    assert l2_normalize([0.0, 0.0]) == [0.0, 0.0]
