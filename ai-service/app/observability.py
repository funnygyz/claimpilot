"""每次判定写一条 JSONL trace（节点耗时、事件、结果）。

产物默认 `logs/traces.jsonl`，已 gitignore。
"""
from __future__ import annotations

import contextlib
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


@dataclass
class Trace:
    ticket_id: int
    path: str = "logs/traces.jsonl"
    enabled: bool = True
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    spans: dict[str, float] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    _started: float = field(default_factory=time.perf_counter)
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    @contextlib.contextmanager
    def span(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.spans[name] = round((time.perf_counter() - t0) * 1000, 2)

    def event(self, name: str, **meta: Any) -> None:
        self.events.append({"name": name, **meta})

    def finish(self, **summary: Any) -> dict[str, Any]:
        record = {
            "trace_id": self.trace_id,
            "ticket_id": self.ticket_id,
            "started_at": self.started_at,
            "total_ms": round((time.perf_counter() - self._started) * 1000, 2),
            "spans": self.spans,
            "events": self.events,
            **summary,
        }
        if self.enabled:
            path = Path(self.path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record
