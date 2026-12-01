"""按类目查不允许的投诉类型（Neo4j 只读）。

图查询失败时返回空列表，按“无类目例外”降级。
"""
from __future__ import annotations

import logging
from functools import lru_cache

from neo4j import GraphDatabase

log = logging.getLogger(__name__)


class CategoryRepo:
    def __init__(self, uri: str, user: str, password: str):
        self._driver = GraphDatabase.driver(uri, auth=(user, password))

    @lru_cache(maxsize=1024)
    def blocked_types(self, category_id: str | None) -> tuple[str, ...]:
        """返回该类目及其父类目上配置的例外（多跳继承）。"""
        if not category_id:
            return ()
        try:
            with self._driver.session() as session:
                record = session.run(
                    """
                    MATCH (c:Category {id: $id})
                    MATCH (anc:Category)-[:PARENT_OF*0..2]->(c)
                    WITH collect(DISTINCT anc) AS cats
                    UNWIND cats AS cat
                    MATCH (cat)-[:BLOCKS]->(t:ComplaintType)
                    RETURN collect(DISTINCT t.code) AS blocked
                    """,
                    id=category_id,
                ).single()
            return tuple(record["blocked"]) if record else ()
        except Exception as exc:  # noqa: BLE001
            log.warning("neo4j 查询失败，按无类目例外处理：%s", exc)
            return ()

    def close(self) -> None:
        self._driver.close()


def build_category_repo(settings) -> CategoryRepo | None:
    if not settings.neo4j_uri:
        return None
    return CategoryRepo(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
