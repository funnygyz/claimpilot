"""ClaimPilot AI 服务入口：接收工单，跑判定链路，返回结构化结论。"""
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.api.health import router as ops_router
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title="ClaimPilot AI Service",
    version="0.1.0",
    description="售后纠纷判定编排服务：LangGraph + 规则引擎 + 混合检索",
)
app.include_router(ops_router, prefix="/ai")


class JudgeRequest(BaseModel):
    """`assume` 用于覆盖启发式抽取的投诉事实。"""

    assume: dict = Field(default_factory=dict)


@app.get("/")
def root() -> dict:
    return {"service": settings.service_name, "docs": "/docs", "health": "/ai/health"}


@app.post("/ai/judge/{ticket_id}")
def judge_ticket(
    ticket_id: int,
    req: JudgeRequest | None = None,
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
) -> dict:
    """对一个工单跑完整判定链路。仅接受工作台的内网调用。"""
    if settings.internal_token and x_internal_token != settings.internal_token:
        raise HTTPException(status_code=401, detail="invalid internal token")

    from app.deps import get_graph
    from app.graph.build import summarize
    from app.observability import Trace

    graph = get_graph()
    assume = (req.assume if req else {}) or {}
    trace = Trace(
        ticket_id=ticket_id,
        path=settings.trace_log_path,
        enabled=settings.trace_enabled,
    )
    state = graph.invoke({"ticket_id": ticket_id, "assume": assume, "trace": trace})
    out = summarize(state)
    verdict = state.get("verdict")
    record = trace.finish(
        status=getattr(verdict, "status", None),
        route=state.get("route"),
        amount=(state.get("refund") or {}).get("amount"),
        errors=state.get("errors", []),
    )
    out["trace_id"] = record["trace_id"]
    return out
