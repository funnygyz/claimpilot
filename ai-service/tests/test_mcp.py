"""MCP 工具测试：注册齐全、规则查询与检索（用假上下文，不依赖 DB/Milvus）。"""
from types import SimpleNamespace

import pytest
from fastmcp import Client

from app.engine.verdict import RuleSpec
from app.mcp_server import mcp
from app import mcp_server


def fake_rule(rule_id="SHOPEE-BR-TEST-1"):
    return RuleSpec(
        rule_id=rule_id,
        version="2024-06-18",
        title="测试规则",
        effect="seller_liable",
        condition={"always": True},
        priority=50,
        action="refund",
        source_url="https://example.com/policy",
        grants_refund=True,
    )


class FakeRepo:
    def __init__(self, rules):
        self.rules = rules

    def load_rules(self, rule_ids=None):
        return [r for r in self.rules if not rule_ids or r.rule_id in rule_ids]


class FakeRetriever:
    def search(self, query, **kwargs):
        return [
            {
                "rule_id": "SHOPEE-BR-TEST-1",
                "version": "2024-06-18",
                "title": "测试规则",
                "score": 0.9,
                "text": "条款原文内容" * 20,
            }
        ]


@pytest.mark.asyncio
async def test_tools_registered():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "judge_ticket",
        "get_ticket",
        "search_rules",
        "get_rule",
        "list_review_tasks",
    }


@pytest.mark.asyncio
async def test_get_rule_returns_condition(monkeypatch):
    ctx = SimpleNamespace(repo=FakeRepo([fake_rule()]))
    monkeypatch.setattr(mcp_server, "get_context", lambda: ctx)

    async with Client(mcp) as client:
        result = await client.call_tool("get_rule", {"rule_id": "SHOPEE-BR-TEST-1"})
    assert result.data["rule_id"] == "SHOPEE-BR-TEST-1"
    assert result.data["condition"] == {"always": True}
    assert result.data["grants_refund"] is True


@pytest.mark.asyncio
async def test_get_rule_not_found(monkeypatch):
    ctx = SimpleNamespace(repo=FakeRepo([]))
    monkeypatch.setattr(mcp_server, "get_context", lambda: ctx)

    async with Client(mcp) as client:
        result = await client.call_tool("get_rule", {"rule_id": "NOPE"})
    assert "error" in result.data


@pytest.mark.asyncio
async def test_search_rules_truncates_snippet(monkeypatch):
    ctx = SimpleNamespace(retriever=FakeRetriever())
    monkeypatch.setattr(mcp_server, "get_context", lambda: ctx)

    async with Client(mcp) as client:
        result = await client.call_tool("search_rules", {"query": "破损", "top_k": 3})
    hits = result.data["hits"]
    assert hits[0]["rule_id"] == "SHOPEE-BR-TEST-1"
    assert len(hits[0]["snippet"]) <= 300
