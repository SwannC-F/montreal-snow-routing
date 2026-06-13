"""
Greedy Uniform Algorithm
========================
All snowplows in the fleet follow the same priority rules:
at each intersection, the snowplow takes the unvisited edge
with the highest priority (lowest priority number).
Ties broken by shortest edge first.

Entry point: run(G, depot, num_plows, show_paths)
"""

import networkx as nx
from typing import Dict, List, Tuple, Optional
import heapq

from cost_analysis.cost_model import cost_fleet, summarize_fleet


from utils.garage_helper import get_garages, assign_plow_garages, complete_path_with_garages, find_next_unvisited_path


# ---------------------------------------------------------------------------
# Core greedy traversal for a single snowplow
# ---------------------------------------------------------------------------


def _greedy_path(G: nx.DiGraph, start: str,
                 edge_done: Dict[Tuple, bool]) -> Tuple[List[str], float]:
    """
    Walk the graph greedily from `start`.
    At each step choose the outgoing edge with:
      1. lowest priority value (most urgent)
      2. shortest length (tie-break)
    that has NOT been covered yet.
    If no unvisited edge is reachable, stop.

    Returns (path_nodes, total_distance_km).
    edge_done is mutated in place.
    """
    current = start
    path = [current]
    total_dist = 0.0

    while True:
        # Collect outgoing edges from current node
        candidates = []
        for nbr, edata_dict in G[current].items():
            for key, edata in edata_dict.items() if G.is_multigraph() else [(0, edata_dict)]:
                edge_id = (current, nbr)
                if not edge_done.get(edge_id, False):
                    priority = edata.get("priority", 4)
                    length = edata.get("length", 100.0) / 1000.0  # metres → km
                    candidates.append((priority, length, nbr, edge_id, edata))

        if not candidates:
            # Try BFS to find nearest unvisited edge
            target = _find_nearest_unvisited(G, current, edge_done)
            if target is None:
                break  # done
            # Travel to target (dead-heading, counted in distance)
            try:
                dead_path = nx.shortest_path(G, current, target, weight="length")
                for i in range(len(dead_path) - 1):
                    u, v = dead_path[i], dead_path[i + 1]
                    path.append(v)
                    edata = _get_edge_data(G, u, v)
                    total_dist += edata.get("length", 100.0) / 1000.0
                current = target
            except nx.NetworkXNoPath:
                break
            continue

        # Sort: primary by priority, secondary by length
        candidates.sort(key=lambda x: (x[0], x[1]))
        best = candidates[0]
        _, length_km, nbr, edge_id, _ = best

        edge_done[edge_id] = True
        total_dist += length_km
        path.append(nbr)
        current = nbr

    return path, total_dist


def _get_edge_data(G: nx.DiGraph, u: str, v: str) -> dict:
    """Return edge data dict (handles multigraph)."""
    if G.is_multigraph():
        return next(iter(G[u][v].values()))
    return G[u][v]


def _find_nearest_unvisited(G: nx.DiGraph, source: str,
                             edge_done: Dict[Tuple, bool]) -> Optional[str]:
    """BFS to find the closest node that has an unvisited outgoing edge."""
    visited = set()
    queue = [source]
    while queue:
        next_queue = []
        for node in queue:
            if node in visited:
                continue
            visited.add(node)
            for nbr in G.successors(node):
                edge_id = (node, nbr)
                if not edge_done.get(edge_id, False):
                    return node  # this node has an unvisited edge
                if nbr not in visited:
                    next_queue.append(nbr)
        queue = next_queue
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run(G: nx.DiGraph, depot: str, num_plows: int,
        show_paths: bool = False) -> Dict:
    """
    Run the greedy uniform algorithm.

    Parameters
    ----------
    G          : directed graph with 'priority', 'length' edge attributes
    depot      : node id of the depot (ignored in favor of arrondissement garages)
    num_plows  : number of snowplows
    show_paths : if True, include per-snowplow path in result

    Returns
    -------
    dict with cost breakdown and optionally paths
    """
    # Load garages and assign to plows
    garages = get_garages(G)
    plow_garages = assign_plow_garages(G, num_plows, garages)

    # Shared edge coverage state
    edge_done: Dict[Tuple, bool] = {}
    unvisited_nodes: Dict[str, int] = {}
    if G.is_multigraph():
        for u, v, key in G.edges(keys=True):
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1
    else:
        for u, v in G.edges():
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1

    paths: List[List[str]] = []
    distances: List[float] = []

    # Each snowplow starts from its assigned garage and works until no edges remain
    plow_current = [plow_garages[k] for k in range(num_plows)]
    plow_paths = [[plow_garages[k]] for k in range(num_plows)]
    plow_dist = [0.0] * num_plows

    max_iterations = len(G.edges()) * 2
    iterations = 0

    while iterations < max_iterations:
        iterations += 1
        moved = False
        #if iterations % 100 == 0 or len(unvisited_nodes) < 100:
        #    print(f"      Iteration {iterations}/{max_iterations}, remaining unvisited: {len(unvisited_nodes)}", flush=True)

        for k in range(num_plows):
            current = plow_current[k]
            candidates = []

            for nbr, edata_dict in G[current].items():
                for key, edata in (edata_dict.items() if G.is_multigraph()
                                   else [(0, edata_dict)]):
                    edge_id = (current, nbr, key) if G.is_multigraph() else (current, nbr)
                    if not edge_done.get(edge_id, False):
                        priority = edata.get("priority", 4)
                        length = edata.get("length", 100.0) / 1000.0
                        candidates.append((priority, length, nbr, edge_id))

            if candidates:
                candidates.sort(key=lambda x: (x[0], x[1]))
                _, length_km, nbr, edge_id = candidates[0]
                edge_done[edge_id] = True
                u_node = edge_id[0]
                if u_node in unvisited_nodes:
                    unvisited_nodes[u_node] -= 1
                    if unvisited_nodes[u_node] <= 0:
                        del unvisited_nodes[u_node]
                plow_dist[k] += length_km
                plow_current[k] = nbr
                plow_paths[k].append(nbr)
                moved = True
            else:
                # Dead-head to nearest unvisited using find_next_unvisited_path
                dp, d_dist = find_next_unvisited_path(G, current, edge_done, set(unvisited_nodes.keys()))
                if dp and len(dp) > 1:
                    for node in dp[1:]:
                        plow_paths[k].append(node)
                    plow_dist[k] += d_dist
                    plow_current[k] = dp[-1]
                    moved = True

        if not moved:
            break

    # Return to closest garage when finished
    completed_paths = []
    completed_dists = []
    for k in range(num_plows):
        full_path, deadhead_dist = complete_path_with_garages(G, plow_paths[k], plow_garages[k], garages)
        completed_paths.append(full_path)
        completed_dists.append(plow_dist[k] + deadhead_dist)

    fleet_result = cost_fleet(completed_dists)
    result = {
        "algorithm": "greedy_uniform",
        **fleet_result,
    }
    if show_paths:
        result["paths"] = completed_paths

    return result
