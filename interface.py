import re

from neo4j import GraphDatabase


class Interface:
    def __init__(self, uri, user, password):
        self._driver = GraphDatabase.driver(uri, auth=(user, password), encrypted=False)
        self._driver.verify_connectivity()

    def close(self):
        self._driver.close()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _drop_projection(session, graph_name):
        """Drop an in-memory GDS graph if it exists (no error if it doesn't)."""
        session.run("CALL gds.graph.drop($name, false) YIELD graphName RETURN graphName",
                    name=graph_name).consume()

    # ------------------------------------------------------------------
    # BFS
    # ------------------------------------------------------------------
    def bfs(self, start_node, last_node):
        """
        Breadth First Search from start_node until last_node is visited.

        start_node / last_node are Location.name values (integer location IDs),
        not Neo4j internal ids.

        Returns a list with one record: {"path": [{"name": <int>}, ...]},
        where the path lists the visited nodes in BFS order, starting with
        start_node and ending with last_node.
        """
        graph_name = "bfs_graph"
        with self._driver.session() as session:
            self._drop_projection(session, graph_name)
            try:
                # Natural (pickup -> dropoff) direction; BFS ignores weights.
                session.run(
                    "CALL gds.graph.project($name, 'Location', 'TRIP') "
                    "YIELD graphName RETURN graphName",
                    name=graph_name,
                ).consume()

                query = """
                    MATCH (s:Location {name: $start}), (t:Location {name: $last})
                    CALL gds.bfs.stream($name, {sourceNode: s, targetNodes: [t]})
                    YIELD nodeIds
                    RETURN [id IN nodeIds | {name: gds.util.asNode(id).name}] AS path
                """
                result = session.run(query, name=graph_name,
                                     start=int(start_node), last=int(last_node))
                return result.data()
            finally:
                self._drop_projection(session, graph_name)

    # ------------------------------------------------------------------
    # PageRank
    # ------------------------------------------------------------------
    def pagerank(self, max_iterations, weight_property):
        """
        Weighted PageRank (damping factor 0.85) over Location nodes / TRIP edges.

        Returns [{"name": <id of max score>, "score": <max>},
                 {"name": <id of min score>, "score": <min>}]
        """
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(weight_property)):
            raise ValueError(f"Invalid weight property: {weight_property!r}")

        graph_name = "pagerank_graph"
        with self._driver.session() as session:
            self._drop_projection(session, graph_name)
            try:
                # Natural direction; project the chosen weight so it can be used
                # as the relationship weight.
                project_query = (
                    "CALL gds.graph.project($name, 'Location', "
                    "{TRIP: {orientation: 'NATURAL', properties: [$prop]}}) "
                    "YIELD graphName RETURN graphName"
                )
                session.run(project_query, name=graph_name, prop=weight_property).consume()

                pr_query = """
                    CALL gds.pageRank.stream($name, {
                        maxIterations: $max_iter,
                        dampingFactor: 0.85,
                        relationshipWeightProperty: $prop
                    })
                    YIELD nodeId, score
                    RETURN gds.util.asNode(nodeId).name AS name, score
                """
                rows = session.run(pr_query, name=graph_name,
                                   max_iter=int(max_iterations),
                                   prop=weight_property).data()
            finally:
                self._drop_projection(session, graph_name)

        if not rows:
            return []
        best = max(rows, key=lambda r: r["score"])
        worst = min(rows, key=lambda r: r["score"])
        return [
            {"name": best["name"], "score": float(best["score"])},
            {"name": worst["name"], "score": float(worst["score"])},
        ]
