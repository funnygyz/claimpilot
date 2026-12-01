"""Neo4j 连通性冒烟：写入一条「政策→依赖→规则」关系，多跳读回，再清理。

用法（在 ai-service 的 venv 里跑）：
    ai-service\\.venv\\Scripts\\python.exe scripts\\check-neo4j.py
"""
from neo4j import GraphDatabase

URI = "bolt://127.0.0.1:7687"
AUTH = ("neo4j", "claimpilot")


def main() -> None:
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        driver.verify_connectivity()
        with driver.session() as session:
            ver = session.run("RETURN 1 AS ok").single()["ok"]
            print("connect:", ver)

            session.run(
                """
                MERGE (c:Category {id: 'fragile'})
                MERGE (r:Rule {id: 'R-质量-02'})
                MERGE (x:Rule {id: 'R-物流-07'})
                MERGE (r)-[:APPLIES_TO]->(c)
                MERGE (x)-[:APPLIES_TO]->(c)
                """
            )
            rec = session.run(
                """
                MATCH (c:Category {id: 'fragile'})<-[:APPLIES_TO]-(r:Rule)
                RETURN c.id AS category, collect(r.id) AS rules
                """
            ).single()
            print("graph:", rec["category"], rec["rules"])

            session.run("MATCH (n) WHERE n.id IN ['fragile','R-质量-02','R-物流-07'] DETACH DELETE n")

    print("OK")


if __name__ == "__main__":
    main()
