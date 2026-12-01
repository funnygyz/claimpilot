"""规则切块。

规则条款通常很短（1–2 句），多数情况整条就是一个 chunk；只有超长条款才按句切。
切块必须保留 rule_id / version / clause_no，否则引用校验无从锚定。
"""
from __future__ import annotations

import re

# 中英文句末标点 + 换行
_SENT_SPLIT = re.compile(r"(?<=[。；;！!？?\n])")

DEFAULT_MAX_LEN = 400
DEFAULT_MIN_LEN = 20


def split_text(text: str, max_len: int = DEFAULT_MAX_LEN, min_len: int = DEFAULT_MIN_LEN) -> list[str]:
    """按句切分并合并到不超过 max_len 的片段；过短的尾段并入上一段。"""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= max_len:
        return [text]

    sentences = [s for s in _SENT_SPLIT.split(text) if s and s.strip()]
    chunks: list[str] = []
    buf = ""
    for sent in sentences:
        if len(buf) + len(sent) <= max_len:
            buf += sent
            continue
        if buf:
            chunks.append(buf.strip())
        # 单句本身超长，硬切
        while len(sent) > max_len:
            chunks.append(sent[:max_len].strip())
            sent = sent[max_len:]
        buf = sent
    if buf.strip():
        chunks.append(buf.strip())

    # 尾段过短时并回上一段，但合并后不能超过 max_len
    if (
        len(chunks) > 1
        and len(chunks[-1]) < min_len
        and len(chunks[-2]) + len(chunks[-1]) <= max_len
    ):
        chunks[-2] = (chunks[-2] + chunks[-1]).strip()
        chunks.pop()
    return chunks


def build_chunks(rule: dict, max_len: int = DEFAULT_MAX_LEN) -> list[dict]:
    """把一条规则展开成若干 chunk 记录（可直接写 Milvus）。

    rule 需包含: rule_id, version, title, text, platform, country, category,
                 status, effective_from, effective_to, source_url, is_placeholder
    """
    rule_id = str(rule["rule_id"])
    version = str(rule.get("version") or "v1")
    # 标题并入正文：检索时标题里的关键词（如"破损""时效"）很关键
    body = f"{rule.get('title', '')}。{rule.get('text', '')}".strip("。")
    pieces = split_text(body, max_len=max_len)

    out: list[dict] = []
    for i, piece in enumerate(pieces):
        out.append(
            {
                "pk": f"{rule_id}#{version}#{i}",
                "text": piece,
                "rule_id": rule_id,
                "version": version,
                "title": str(rule.get("title") or "")[:200],
                "platform": str(rule.get("platform") or "")[:32],
                "country": str(rule.get("country") or "")[:8],
                "category": str(rule.get("category") or "")[:64],
                "status": str(rule.get("status") or "active")[:16],
                "effect": str(rule.get("effect") or "")[:32],
                "effective_from": int(rule.get("effective_from") or 0),
                "effective_to": int(rule.get("effective_to") or 0),
                "is_placeholder": bool(rule.get("is_placeholder")),
                "chunk_no": i,
            }
        )
    return out
