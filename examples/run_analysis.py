"""Run weighted PageRank and BFS against a running Neo4j container.

Start the container first (see the README), then run:

    python3 examples/run_analysis.py
"""
import sys
from pathlib import Path

# Make the repository root importable so `interface.py` can be found.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from interface import Interface  # noqa: E402

URI = "neo4j://localhost:7687"
USER = "neo4j"
PASSWORD = "graphprocessing"

MAX_ITERATIONS = 20
BFS_SOURCE = 159
BFS_TARGET = 212


def main():
    db = Interface(URI, USER, PASSWORD)
    try:
        for weight in ("distance", "fare"):
            top, bottom = db.pagerank(MAX_ITERATIONS, weight)
            print(f"PageRank ({MAX_ITERATIONS} iterations, weight={weight})")
            print(f"  highest: zone {top['name']}  score {top['score']:.5f}")
            print(f"  lowest:  zone {bottom['name']}  score {bottom['score']:.5f}")
            print()

        path = db.bfs(BFS_SOURCE, BFS_TARGET)[0]["path"]
        print(f"BFS traversal from zone {BFS_SOURCE} to zone {BFS_TARGET}")
        print("  " + " -> ".join(str(node["name"]) for node in path))
    finally:
        db.close()


if __name__ == "__main__":
    main()
