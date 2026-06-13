"""
Greedy Distributed Algorithm
=============================
The fleet is split into groups, each group assigned to a priority tier:
  - proportion_p1 of plows → priority-1 edges
  - proportion_p2 of plows → priority-2 edges
  - remainder             → priority-3/4 edges

Within each group, plows follow the greedy rule (highest priority edge first).
Once a group finishes its tier it joins the general pool.

Entry point: run(G, depot, num_plows, proportions, show_paths)
"""

import networkx as nx
from typing import Dict, List, Tuple, Optional
import math

from cost_analysis.cost_model import cost_fleet

from utils.garage_helper import get_garages, assign_plow_garages, complete_path_with_garages, find_next_unvisited_path


# ---------------------------------------------------------------------------
# Helpers (shared with greedy_uniform internals)
# ---------------------------------------------------------------------------

def _get_edge_data(G: nx.DiGraph, u: str, v: str) -> dict:
    if G.is_multigraph():
        return next(iter(G[u][v].values()))
    return G[u][v]


def _find_nearest_unvisited_priority(G: nx.DiGraph, source: str,
                                     edge_done: Dict[Tuple, bool],
                                     max_priority: int) -> Optional[str]:
    """BFS to find closest node with an unvisited edge of at most max_priority."""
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
                ed = _get_edge_data(G, node, nbr)
                if (not edge_done.get(edge_id, False)
                        and ed.get("priority", 4) <= max_priority):
                    return node
                if nbr not in visited:
                    next_queue.append(nbr)
        queue = next_queue
    return None


def _find_nearest_unvisited(G: nx.DiGraph, source: str,
                             edge_done: Dict[Tuple, bool]) -> Optional[str]:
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
                    return node
                if nbr not in visited:
                    next_queue.append(nbr)
        queue = next_queue
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run(G: nx.DiGraph, depot: str, num_plows: int,
        proportions: Tuple[float, float, float] = (0.2, 0.4, 0.4),
        show_paths: bool = False) -> Dict:
    """
    Run the greedy distributed algorithm.

    Parameters
    ----------
    G            : directed graph
    depot        : depot node id (ignored in favor of arrondissement garages)
    num_plows    : total number of snowplows
    proportions  : (frac_p1, frac_p2, frac_rest) — must sum to 1.0
    show_paths   : whether to return per-plow paths

    Returns
    -------
    dict with cost breakdown and optionally paths
    """
    # Load garages and assign to plows
    garages = get_garages(G)
    plow_garages = assign_plow_garages(G, num_plows, garages)

    frac_p1, frac_p2, frac_rest = proportions
    n1 = max(1, round(num_plows * frac_p1))
    n2 = max(1, round(num_plows * frac_p2))
    n3 = max(1, num_plows - n1 - n2)

    # Group assignment: group 0 → priority ≤ 1, group 1 → ≤ 2, group 2 → all
    group_max_priority = [1, 2, 99]
    groups = [list(range(n1)),
              list(range(n1, n1 + n2)),
              list(range(n1 + n2, n1 + n2 + n3))]

    edge_done: Dict[Tuple, bool] = {}
    unvisited_nodes: Dict[str, int] = {}
    if G.is_multigraph():
        for u, v, key in G.edges(keys=True):
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1
    else:
        for u, v in G.edges():
            unvisited_nodes[u] = unvisited_nodes.get(u, 0) + 1

    plow_current = [plow_garages[k] for k in range(num_plows)]
    plow_paths = [[plow_garages[k]] for k in range(num_plows)]
    plow_dist = [0.0] * num_plows
    plow_group = {}
    for g, members in enumerate(groups):
        for k in members:
            plow_group[k] = g

    max_iterations = len(G.edges()) * 3
    iterations = 0

    while iterations < max_iterations:
        iterations += 1
        moved = False

        for k in range(num_plows):
            current = plow_current[k]
            g = plow_group[k]
            max_p = group_max_priority[g]

            # Collect candidates in this plow's priority tier
            candidates = []
            for nbr, edata_dict in G[current].items():
                for key, edata in (edata_dict.items() if G.is_multigraph()
                                   else [(0, edata_dict)]):
                    edge_id = (current, nbr, key) if G.is_multigraph() else (current, nbr)
                    p = edata.get("priority", 4)
                    if not edge_done.get(edge_id, False) and p <= max_p:
                        length_km = edata.get("length", 100.0) / 1000.0
                        candidates.append((p, length_km, nbr, edge_id))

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
                # Upgrade group if no edges remain in tier
                if g < len(groups) - 1:
                    plow_group[k] = g + 1
                    moved = True
                    continue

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
        "algorithm": "greedy_distributed",
        "proportions": proportions,
        **fleet_result,
    }
    if show_paths:
        result["paths"] = completed_paths

    return result
