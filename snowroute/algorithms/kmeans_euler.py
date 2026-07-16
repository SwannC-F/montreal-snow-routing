"""
K-Means Partition + Euler/Greedy Algorithm
==========================================
Steps:
  1. Partition the graph nodes into k clusters using geographic k-means
     (using node lat/lon coordinates).
  2. For each cluster subgraph:
     a. If the subgraph has (or can be made) Eulerian → Chinese Postman.
     b. Otherwise → Greedy uniform on the subgraph.
  3. Assign one snowplow per cluster (k = num_plows).

Entry point: run(G, depot, num_plows, show_paths)
"""

import networkx as nx
import numpy as np

from snowroute.algorithms.chinese_postman import _hierholzer, _make_eulerian
from snowroute.cost import cost_fleet
from snowroute.garages import (
    assign_plow_garages,
    complete_path_with_garages,
    find_next_unvisited_path_subgraph,
    get_garages,
)

# ---------------------------------------------------------------------------
# Geographic k-means (simple Lloyd's algorithm on lat/lon)
# ---------------------------------------------------------------------------


def _kmeans_nodes(G: nx.DiGraph, k: int, max_iter: int = 50):
    """
    Cluster graph nodes into k groups based on their (x, y) coordinates.
    Returns a dict: node → cluster_id.
    """
    nodes = list(G.nodes())
    coords = np.array([[float(G.nodes[n].get("x", 0)), float(G.nodes[n].get("y", 0))] for n in nodes])

    if len(nodes) <= k:
        return {n: i for i, n in enumerate(nodes)}

    # Initialize centroids randomly from data points
    rng = np.random.default_rng(42)
    idx = rng.choice(len(nodes), size=k, replace=False)
    centroids = coords[idx]

    labels = np.zeros(len(nodes), dtype=int)

    for _ in range(max_iter):
        # Assign
        dists = np.linalg.norm(coords[:, None, :] - centroids[None, :, :], axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.all(new_labels == labels):
            break
        labels = new_labels
        # Update centroids
        for c in range(k):
            mask = labels == c
            if mask.any():
                centroids[c] = coords[mask].mean(axis=0)

    return {n: int(labels[i]) for i, n in enumerate(nodes)}


# ---------------------------------------------------------------------------
# Greedy solver for a subgraph
# ---------------------------------------------------------------------------


def _greedy_on_subgraph(subG: nx.DiGraph, start: str, G_full: nx.DiGraph | None = None) -> tuple[list[str], float]:
    """Simple greedy traversal on a subgraph."""
    if G_full is None:
        G_full = subG
    edge_done: dict[tuple, bool] = {}
    unvisited_nodes: dict[str, int] = {}
    if subG.is_multigraph():
        for u, v, key in subG.edges(keys=True):
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1
    else:
        for u, v in subG.edges():
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1

    current = start
    path = [current]
    total_dist = 0.0
    max_iter = len(subG.edges()) * 3

    for _ in range(max_iter):
        candidates = []
        for nbr, edata_dict in subG[current].items():
            for key, edata in edata_dict.items() if subG.is_multigraph() else [(0, edata_dict)]:
                edge_id = (current, nbr, key) if subG.is_multigraph() else (current, nbr)
                if not edge_done.get(edge_id, False):
                    p = edata.get("priority", 4)
                    length = edata.get("length", 100.0) / 1000.0
                    candidates.append((p, length, nbr, edge_id, edata))

        if candidates:
            candidates.sort(key=lambda x: (x[0], x[1]))
            _, length_km, nbr, edge_id, _ = candidates[0]
            edge_done[edge_id] = True
            u_node = edge_id[0]
            if u_node in unvisited_nodes:
                unvisited_nodes[u_node] -= 1
                if unvisited_nodes[u_node] <= 0:
                    del unvisited_nodes[u_node]
            total_dist += length_km
            path.append(nbr)
            current = nbr
        else:
            dp, d_dist = find_next_unvisited_path_subgraph(
                subG, G_full, current, edge_done, set(unvisited_nodes.keys())
            )
            if not dp or len(dp) < 2:
                break
            for node in dp[1:]:
                path.append(node)
            total_dist += d_dist
            current = dp[-1]

    return path, total_dist


# ---------------------------------------------------------------------------
# Euler solver for a subgraph
# ---------------------------------------------------------------------------


def _euler_on_subgraph(subG: nx.DiGraph, start: str, G_full: nx.DiGraph | None = None) -> tuple[list[str], float]:
    """Apply Chinese Postman on a subgraph."""
    UG = nx.MultiGraph()
    for u, v, data in subG.edges(data=True):
        UG.add_edge(u, v, **data)
    for n, data in subG.nodes(data=True):
        if n in UG.nodes():
            UG.nodes[n].update(data)

    if start not in UG.nodes():
        if len(UG.nodes()) == 0:
            return [start], 0.0
        start = list(UG.nodes())[0]

    try:
        UG = _make_eulerian(UG)
        circuit = _hierholzer(UG, start)
    except Exception:
        circuit = []

    if not circuit:
        return _greedy_on_subgraph(subG, start, G_full)

    dist = 0.0
    for i in range(len(circuit) - 1):
        u, v = circuit[i], circuit[i + 1]
        if UG.has_edge(u, v):
            edge_data = next(iter(UG[u][v].values()))
            dist += edge_data.get("length", 100.0) / 1000.0
        else:
            dist += 0.1

    return circuit, dist


# ---------------------------------------------------------------------------
# Eulerian feasibility check (simple heuristic)
# ---------------------------------------------------------------------------


def _is_eulerian_feasible(subG: nx.DiGraph) -> bool:
    """
    Heuristic: a subgraph is worth solving with Euler if it's
    connected enough (weakly) and small enough for matching.
    """
    if len(subG.nodes()) == 0:
        return False
    if not nx.is_weakly_connected(subG):
        return False
    # Count odd-degree nodes (undirected sense)
    UG = nx.Graph(subG)
    odd = sum(1 for n in UG.nodes() if UG.degree(n) % 2 == 1)
    # Only use Euler if the number of odd nodes is manageable
    return odd <= 20


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run(G: nx.DiGraph, depot: str, num_plows: int, show_paths: bool = False) -> dict:
    """
    Run the k-means partition + Euler/Greedy algorithm.

    Parameters
    ----------
    G          : directed graph
    depot      : depot node id (ignored in favor of arrondissement garages)
    num_plows  : number of snowplows (= number of clusters k)
    show_paths : include paths in result

    Returns
    -------
    dict with cost breakdown
    """
    # Load garages and assign to plows
    garages = get_garages(G)
    plow_garages = assign_plow_garages(G, num_plows, garages)

    # Partition nodes
    node_cluster = _kmeans_nodes(G, num_plows)

    plow_paths: list[list[str]] = []
    plow_dist: list[float] = []
    methods_used: list[str] = []

    for k in range(num_plows):
        cluster_nodes = [n for n, c in node_cluster.items() if c == k]
        start_garage = plow_garages[k]

        if not cluster_nodes:
            plow_paths.append([start_garage])
            plow_dist.append(0.0)
            methods_used.append("empty")
            continue

        # Each street segment belongs to the cluster of the node it starts from. A node-induced
        # subgraph would drop every segment that crosses a cluster boundary, and those streets
        # were never plowed (8 % of Outremont with three plows).
        cluster_set = set(cluster_nodes)
        edges = (
            [(u, v, key) for u, v, key in G.edges(keys=True) if u in cluster_set]
            if G.is_multigraph()
            else [(u, v) for u, v in G.edges() if u in cluster_set]
        )
        subG = G.edge_subgraph(edges).copy()
        cluster_nodes = list(subG.nodes()) or cluster_nodes

        # Find closest cluster node to start_garage
        if start_garage in subG:
            start = start_garage
        else:
            try:
                # Find reachable cluster node closest to start_garage
                distances = nx.single_source_shortest_path_length(G, start_garage)
                reachable = [(d, n) for n, d in distances.items() if n in cluster_nodes]
                if reachable:
                    start = min(reachable)[1]
                else:
                    start = cluster_nodes[0]
            except Exception:
                start = cluster_nodes[0]

        if _is_eulerian_feasible(subG):
            path, dist = _euler_on_subgraph(subG, start, G)
            methods_used.append("euler")
        else:
            path, dist = _greedy_on_subgraph(subG, start, G)
            methods_used.append("greedy")

        # Prepend dead-heading from start garage and append dead-heading to closest garage
        full_path, deadhead_dist = complete_path_with_garages(G, path, start_garage, garages)
        plow_paths.append(full_path)
        plow_dist.append(dist + deadhead_dist)

    fleet_result = cost_fleet(plow_dist)
    result = {
        "algorithm": "kmeans_euler",
        "methods_per_cluster": methods_used,
        **fleet_result,
    }
    if show_paths:
        result["paths"] = plow_paths

    return result
