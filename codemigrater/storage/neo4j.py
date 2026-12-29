"""Optional Neo4j snapshot writer. Neo4j is not required for local discovery."""
from __future__ import annotations

import json
from codemigrater.models import GraphSnapshot


class Neo4jSnapshotStore:
    def __init__(self, uri: str, username: str, password: str, database: str = "neo4j"):
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            raise RuntimeError("Install CodeMigrater with the 'neo4j' extra") from exc
        self._driver = GraphDatabase.driver(uri, auth=(username, password))
        self._database = database

    def close(self) -> None:
        self._driver.close()

    def write_snapshot(self, snapshot: GraphSnapshot) -> None:
        payload = snapshot.model_dump(mode="json")
        with self._driver.session(database=self._database) as session:
            session.execute_write(self._write, payload)

    @staticmethod
    def _write(tx, snapshot: dict) -> None:
        tx.run(
            "MERGE (s:CM_Snapshot {id: $id}) SET s.graph_id=$graph_id, "
            "s.schema_version=$schema_version, s.payload=$payload",
            id=snapshot["snapshot_id"], graph_id=snapshot["graph_id"],
            schema_version=snapshot["schema_version"],
            payload=json.dumps(snapshot, separators=(",", ":")),
        )
        for node in snapshot["nodes"]:
            tx.run(
                "MERGE (n:CM_Node {id: $id}) SET n.node_type=$node_type, "
                "n.label=$label, n.properties=$properties",
                id=node["id"], node_type=node["type"], label=node["label"],
                properties=json.dumps(node["properties"], separators=(",", ":")),
            )
        for rel in snapshot["relationships"]:
            tx.run(
                "MERGE (a:CM_Node {id: $source}) "
                "MERGE (b:CM_Node {id: $target}) "
                "MERGE (a)-[r:CM_RELATIONSHIP {id: $id}]->(b) "
                "SET r.rel_type=$rel_type, r.properties=$properties",
                source=rel["source_id"], target=rel["target_id"], id=rel["id"],
                rel_type=rel["type"],
                properties=json.dumps(rel["properties"], separators=(",", ":")),
            )
