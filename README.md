# Finding Influential Taxi Zones in NYC with Weighted PageRank in Neo4j

![Neo4j](https://img.shields.io/badge/Neo4j-2025.08.0-008CC1?logo=neo4j&logoColor=white)
![GDS](https://img.shields.io/badge/Graph%20Data%20Science-2.21.0-4C8EDA)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

This project models March 2022 NYC yellow taxi trips in the Bronx as a property graph and analyzes it with Neo4j and the Graph Data Science (GDS) library. It uses **weighted PageRank** to find the most influential pickup and dropoff zones and **breadth-first search (BFS)** to explore which zones can be reached from a given starting point. Everything runs inside a single Docker image, so the environment builds and runs the same way on any machine.

## Highlights

- **One-command environment.** The Dockerfile installs Neo4j, Java 21, the GDS plugin and the Python dependencies, configures the server and sets the credentials.
- **Automated data loading.** The NYC TLC parquet file is downloaded and loaded into Neo4j during the image build. No manual import steps.
- **Weighted PageRank.** Rank zones by trip distance or fare, with a configurable number of iterations.
- **BFS traversal.** Visit zones in order of hop distance from a source until a target is reached.
- **Clean Python API.** Two methods, `pagerank()` and `bfs()`, wrap the GDS calls and return plain Python structures.

## How it works

```mermaid
flowchart LR
    A[NYC TLC parquet<br/>March 2022] --> B[data_loader.py<br/>filter + export CSV]
    B --> C[(Neo4j 2025.08<br/>Location / TRIP graph)]
    C --> D[GDS 2.21 projection]
    D --> E[Weighted PageRank]
    D --> F[BFS]
    E --> G[interface.py<br/>Python API]
    F --> G
```

1. **Build time.** `docker build` installs the toolchain, downloads the taxi data, starts Neo4j and runs `data_loader.py`, which filters the trips and loads them into the graph.
2. **Run time.** The container starts Neo4j with the data already loaded. Neo4j Browser is on port 7474 and the Bolt endpoint is on port 7687.
3. **Analysis.** `interface.py` creates an in-memory GDS projection for each call, runs the algorithm, returns the result and drops the projection, so repeated calls never conflict.

## Graph model

| Element | Label / type | Properties |
|---|---|---|
| Node | `Location` | `name` (integer TLC location ID) |
| Relationship | `(:Location)-[:TRIP]->(:Location)` | `distance` (float), `fare` (float), `pickup_dt` (datetime), `dropoff_dt` (datetime) |

- One `Location` node per distinct pickup or dropoff zone ID. A zone that appears in both columns is a single node.
- One directed `TRIP` relationship per trip, from pickup zone to dropoff zone. Repeated trips between the same pair stay as separate relationships.
- Trips are filtered to Bronx zones with `trip_distance > 0.1` and `fare_amount > 2.5`.

The resulting graph has **42 nodes** and **1,530 relationships**.

## Getting started

### Prerequisites

- [Docker](https://www.docker.com/) (Docker Desktop on Windows or macOS)
- Python 3.10+ with `neo4j` installed on the host: `python3 -m pip install neo4j`
- An internet connection for the first build (Neo4j, the GDS plugin and the taxi data are downloaded)

### Build and run

```bash
# Build the image (installs Neo4j + GDS and loads the data)
docker build -t taxi-graph .

# Start the container
docker run -d -p 7474:7474 -p 7687:7687 --name taxi-graph taxi-graph

# Wait until Neo4j accepts queries (about 2-4 minutes), repeat until it prints 1
docker exec taxi-graph cypher-shell -u neo4j -p graphprocessing "RETURN 1;"
```

### Explore in Neo4j Browser

Open <http://localhost:7474> and log in with the credentials below. The Connect URL is `neo4j://localhost:7687`.

| Setting | Value |
|---|---|
| Username | `neo4j` |
| Password | `graphprocessing` |

```cypher
// Graph schema
CALL db.schema.visualization();

// Sample of the trip graph
MATCH (a:Location)-[r:TRIP]->(b:Location) RETURN a, r, b LIMIT 25;

// Sanity checks: expect 42 and 1530
MATCH (n:Location) RETURN count(n);
MATCH ()-[r:TRIP]->() RETURN count(r);
```

> The credentials are for local development only. Change the password in the Dockerfile before exposing the container anywhere else.

## Usage

```python
from interface import Interface

db = Interface("neo4j://localhost:7687", "neo4j", "graphprocessing")

# Weighted PageRank: 20 iterations, weighted by trip distance (or "fare")
top, bottom = db.pagerank(20, "distance")
print(top)      # {'name': <zone id>, 'score': <float>}
print(bottom)

# BFS from zone 159 until zone 212 is visited
path = db.bfs(159, 212)[0]["path"]
print([node["name"] for node in path])

db.close()
```

A ready-to-run version is in [`examples/run_analysis.py`](examples/run_analysis.py):

```bash
python3 examples/run_analysis.py
```

### API

| Method | Description | Returns |
|---|---|---|
| `pagerank(max_iterations, weight_property)` | PageRank with damping factor 0.85, using `distance` or `fare` as the relationship weight. | `[{"name": id, "score": s}, ...]` with the highest-scoring zone first and the lowest second |
| `bfs(start_node, last_node)` | BFS from the start zone, stopping when the target zone is visited. | `[{"path": [{"name": id}, ...]}]` with nodes in visit order |

Both methods take `Location.name` values (TLC zone IDs), not Neo4j internal IDs. BFS ignores weights. Its path lists nodes in traversal order up to the target. It is not necessarily a route made only of real `TRIP` edges.

## Sample results

PageRank with 20 iterations and damping factor 0.85:

| Weight | Highest-ranked zone | Score | Lowest-ranked zone | Score |
|---|---|---|---|---|
| `distance` | 159 | 3.228 | 59 | 0.182 |
| `fare` | 242 | 2.123 | 59 | 0.187 |

Zone IDs follow the [NYC TLC taxi zone lookup](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). Scores are not normalized, and they change with the iteration count.

## Project structure

```
.
├── Dockerfile            # Neo4j + Java 21 + GDS + data download + config
├── data_loader.py        # Filters trips and loads Location/TRIP into Neo4j
├── interface.py          # pagerank() and bfs() built on GDS
├── examples/
│   └── run_analysis.py   # Runs both algorithms against a running container
├── LICENSE
└── README.md
```

## Design notes

- **Natural direction.** Projections use the pickup-to-dropoff direction, so PageRank measures how much traffic flows into a zone from other busy zones.
- **Parallel trips are kept.** Each trip is its own relationship, so frequently travelled zone pairs carry more weight.
- **Projections are temporary.** Each call drops any old in-memory graph first and drops its own when done.
- **Pinned versions.** Neo4j 2025.08.0 and GDS 2.21.0 are pinned together, since GDS releases are tied to specific Neo4j versions.

## Troubleshooting

| Problem | What to try |
|---|---|
| `Cannot connect to the Docker daemon` | Start Docker Desktop. |
| Port 7474 or 7687 already in use | `docker rm -f taxi-graph`, or stop whatever else is using the port. |
| Connection refused right after `docker run` | Neo4j is still starting. Wait 2-4 minutes and retry the `cypher-shell` check. |
| `localhost:7687` shows a blank page in a browser | Expected. 7687 is the Bolt port. Use <http://localhost:7474> for the browser. |
| Container exits immediately | Check `docker logs taxi-graph`. |

## Data

[NYC Taxi & Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) yellow taxi trip records, March 2022. The data is downloaded during the image build and is not stored in this repository.

## References

- Brin, S. and Page, L. *The Anatomy of a Large-Scale Hypertextual Web Search Engine.* 1998.
- [Neo4j Graph Data Science: PageRank](https://neo4j.com/docs/graph-data-science/current/algorithms/page-rank/)
- [Neo4j Graph Data Science: Breadth First Search](https://neo4j.com/docs/graph-data-science/current/algorithms/bfs/)

## License

Released under the [MIT License](LICENSE).
