"""把类目树与例外写入 Neo4j（幂等；只重置 source=demo_policy 的例外关系）。

图结构：
    (:Category:Parent {id, name_zh}) -[:PARENT_OF]-> (:Category:Leaf {id})
    (:Category:Parent) -[:BLOCKS {source}]-> (:ComplaintType {code})

用法（在 ai-service 下）：
    python scripts/seed_neo4j_categories.py
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.category_taxonomy import COMPLAINT_TYPE_NAMES, EXCEPTIONS, PARENTS
from app.config import get_settings
from neo4j import GraphDatabase


def main() -> int:
    s = get_settings()
    driver = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
    with driver.session() as session:
        session.run(
            "CREATE CONSTRAINT category_id IF NOT EXISTS "
            "FOR (c:Category) REQUIRE c.id IS UNIQUE"
        )
        session.run(
            "CREATE CONSTRAINT complaint_type_code IF NOT EXISTS "
            "FOR (t:ComplaintType) REQUIRE t.code IS UNIQUE"
        )
        # 只清掉本脚本自己写的例外关系，不动其它数据
        session.run(
            "MATCH (:Category)-[b:BLOCKS {source: 'demo_policy'}]->(:ComplaintType) DELETE b"
        )
        # 兼容早期没有 :Leaf 标签的类目节点（MERGE 多标签要求标签集合一致）
        session.run(
            "MATCH (c:Category) WHERE NOT c:Parent AND NOT c:Leaf "
            "SET c:Leaf, c.level = 'leaf'"
        )

        for parent, (name_zh, children) in PARENTS.items():
            session.run(
                """
                MERGE (p:Category:Parent {id: $id})
                SET p.name_zh = $name, p.level = 'parent'
                WITH p
                UNWIND $children AS child
                MERGE (c:Category:Leaf {id: child})
                SET c.level = 'leaf'
                MERGE (p)-[:PARENT_OF]->(c)
                """,
                id=parent,
                name=name_zh,
                children=children,
            )

        for parent, codes in EXCEPTIONS.items():
            for code in codes:
                session.run(
                    """
                    MERGE (t:ComplaintType {code: $code})
                    SET t.name_zh = $name
                    WITH t
                    MATCH (p:Category {id: $parent})
                    MERGE (p)-[b:BLOCKS]->(t)
                    SET b.source = 'demo_policy'
                    """,
                    code=code,
                    name=COMPLAINT_TYPE_NAMES.get(code, code),
                    parent=parent,
                )

        nodes = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        rels = session.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        parents = session.run("MATCH (n:Parent) RETURN count(n) AS c").single()["c"]
        leaves = session.run("MATCH (n:Leaf) RETURN count(n) AS c").single()["c"]
        blocks = session.run("MATCH ()-[b:BLOCKS]->() RETURN count(b) AS c").single()["c"]
    driver.close()
    print(
        f"Neo4j 已写入：{nodes} 节点（父类目 {parents} / 叶子 {leaves}），"
        f"{rels} 条关系（例外 {blocks}）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
