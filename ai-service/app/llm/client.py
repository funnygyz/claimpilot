"""极简 Chat 客户端（OpenAI 兼容协议），只做一件事：发消息、拿文本。

不引入 SDK 的原因：只需一个 POST，方便替换成 DeepSeek / 通义 / 本地 vLLM。
"""
from __future__ import annotations

import json
import time

import httpx

from app.config import Settings


class LLMError(RuntimeError):
    """调用失败（网络、鉴权、限流、返回格式）。"""


class ChatClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.1,
        timeout: float = 45.0,
        max_retries: int = 2,
    ):
        if not api_key:
            raise LLMError("LLM_API_KEY 为空")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries

    def chat(
        self,
        messages: list[dict],
        *,
        json_mode: bool = False,
        max_tokens: int = 512,
    ) -> str:
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
                if resp.status_code >= 400:
                    # 某些模型不支持 response_format，去掉重试一次
                    if resp.status_code == 400 and "response_format" in payload:
                        payload.pop("response_format", None)
                        continue
                    raise LLMError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                if not content:
                    raise LLMError("模型返回空内容")
                return content
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(0.8 * (attempt + 1))
        raise LLMError(f"chat 调用失败：{last_err}")


def build_chat_client(settings: Settings | None = None) -> ChatClient | None:
    from app.config import get_settings

    s = settings or get_settings()
    if not s.llm_api_key:
        return None
    return ChatClient(
        base_url=s.llm_base_url or "https://api.siliconflow.cn/v1",
        api_key=s.llm_api_key,
        model=s.llm_model,
        temperature=s.llm_temperature,
    )


def parse_json_block(text: str) -> dict | None:
    """从模型输出里抠出 JSON（兼容 ```json 包裹、前后废话）。"""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
