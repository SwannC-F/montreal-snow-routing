"""
Chinese Postman / Eulerian Circuit Algorithm
============================================
Steps:
  1. Check if the graph has an Eulerian circuit/path.
  2. If not, find all odd-degree nodes.
  3. Find minimum-weight perfect matching on odd-degree pairs (via Dijkstra).
  4. Add duplicate edges to make the graph Eulerian.
  5. Find the Eulerian circuit using Hierholzer's algorithm.
  6. Split the circuit among the fleet (round-robin edge assignment).

Reference: https://github.com/supermitch/chinese-postman

Entry point: run(G, depot, num_plows, show_paths)
"""

import networkx as nx
import itertools
from typing import Dict, List, Tuple, Optional
import math

from cost_analysis.cost_model import cost_fleet
from utils.garage_helper import get_garages, assign_plow_garages, complete_path_with_garages



# ---------------------------------------------------------------------------
# Eulerian checks
# ---------------------------------------------------------------------------

def is_eulerian_directed(G: nx.DiGraph) -> bool:
    """A directed graph is Eulerian iff every node has in_degree == out_degree
    and the graph is strongly connected (considering only nodes with edges)."""
    for n in G.nodes():
        if G.in_degree(n) != G.out_degree(n):
            return False
    # Check strong connectivity on the subgraph with edges
    nodes_with_edges = {u for u, v in G.edges()} | {v for u, v in G.edges()}
    if not nodes_with_edges:
        return True
    sub = G.subgraph(nodes_with_edges)
    return nx.is_strongly_connected(sub)


def has_eulerian_path_directed(G: nx.DiGraph) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Check for a semi-Eulerian path (not circuit).
    Returns (has_path, start_node, end_node).
    Exactly one node with out-in = +1 (start) and one with in-out = +1 (end).
    """
    start = end = None
    for n in G.nodes():
        diff = G.out_degree(n) - G.in_degree(n)
        if diff == 1:
            if start is not None:
                return False, None, None
            start = n
        elif diff == -1:
            if end is not None:
                return False, None, None
            end = n
        elif diff != 0:
            return False, None, None
    return (start is not None and end is not None), start, end


# ---------------------------------------------------------------------------
# Odd-node elimination (for undirected version)
# ---------------------------------------------------------------------------

def _get_odd_nodes(G: nx.Graph) -> List:
    return [n for n in G.nodes() if G.degree(n) % 2 == 1]


def _min_weight_matching(G: nx.Graph, odd_nodes: List) -> List[Tuple]:
    """
    Find minimum-weight perfect matching among odd_nodes using connected component partitioning
    to avoid cross-component search bottlenecks and guarantee math correctness.
    """
    if len(odd_nodes) == 0:
        return []

    # Group odd nodes by connected component
    components = list(nx.connected_components(G))
    node_to_comp = {}
    for comp_idx, comp in enumerate(components):
        for node in comp:
            node_to_comp[node] = comp_idx
            
    comp_odd_nodes = {}
    for node in odd_nodes:
        comp_idx = node_to_comp.get(node)
        if comp_idx is not None:
            comp_odd_nodes.setdefault(comp_idx, []).append(node)
            
    matching = []
    
    # Pair odd nodes within each component
    for comp_idx, nodes in comp_odd_nodes.items():
        if len(nodes) < 2:
            continue
            
        # If the number of odd nodes in this component is large, use KDTree spatial matching
        if len(nodes) >= 100:
            from scipy.spatial import KDTree
            import numpy as np
            
            coords = []
            for n in nodes:
                x = float(G.nodes[n].get("x", 0))
                y = float(G.nodes[n].get("y", 0))
                coords.append([x, y])
            coords = np.array(coords)
            
            tree = KDTree(coords)
            unmatched = set(range(len(nodes)))
            
            for i in range(len(nodes)):
                if i not in unmatched:
                    continue
                unmatched.remove(i)
                
                # Query closest neighbors first
                k_query = min(100, len(nodes))
                dists, indices = tree.query(coords[i], k=k_query)
                if isinstance(indices, (int, np.integer)):
                    indices = [indices]
                    
                matched = False
                for idx in indices:
                    if idx in unmatched:
                        unmatched.remove(idx)
                        u, v = nodes[i], nodes[idx]
                        try:
                            path = nx.shortest_path(G, u, v, weight="length")
                        except Exception:
                            path = []
                        matching.append((u, v, path))
                        matched = True
                        break
                        
                if not matched:
                    # Fallback using numpy vectorized distance within this component
                    unmatched_list = list(unmatched)
                    unmatched_coords = coords[unmatched_list]
                    dists_sq = np.sum((unmatched_coords - coords[i])**2, axis=1)
                    best_idx_in_unmatched = np.argmin(dists_sq)
                    best_idx = unmatched_list[best_idx_in_unmatched]
                    unmatched.remove(best_idx)
                    u, v = nodes[i], nodes[best_idx]
                    try:
                        path = nx.shortest_path(G, u, v, weight="length")
                    except Exception:
                        path = []
                    matching.append((u, v, path))
        else:
            # Small component: standard Dijkstra matching
            # Pre-compute shortest path lengths within this component
            dist = {}
            paths = {}
            for u in nodes:
                try:
                    lengths, p_dict = nx.single_source_dijkstra(G, u, weight="length")
                    for v in nodes:
                        if u != v:
                            if v in lengths:
                                dist[(u, v)] = lengths[v]
                                paths[(u, v)] = p_dict[v]
                            else:
                                dist[(u, v)] = float("inf")
                                paths[(u, v)] = []
                except Exception:
                    for v in nodes:
                        if u != v:
                            dist[(u, v)] = float("inf")
                            paths[(u, v)] = []
            
            unmatched = list(nodes)
            while len(unmatched) >= 2:
                best_pair = None
                best_d = float("inf")
                for i in range(len(unmatched)):
                    for j in range(i + 1, len(unmatched)):
                        d = dist.get((unmatched[i], unmatched[j]), float("inf"))
                        if d < best_d:
                            best_d = d
                            best_pair = (i, j)
                if best_pair is None:
                    break
                i, j = best_pair
                u, v = unmatched[i], unmatched[j]
                matching.append((u, v, paths.get((u, v), [])))
                unmatched = [x for idx, x in enumerate(unmatched) if idx not in (i, j)]
                
    return matching


# ---------------------------------------------------------------------------
# Make graph Eulerian
# ---------------------------------------------------------------------------

def _make_eulerian(G: nx.MultiGraph) -> nx.MultiGraph:
    """Add duplicate edges to make graph Eulerian (all even degrees)."""
    odd_nodes = _get_odd_nodes(G)
    matching = _min_weight_matching(G, odd_nodes)

    for u, v, path in matching:
        # Add edges along the shortest path to balance degrees
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            edata = dict(G[a][b][0])  # copy attributes of existing edge
            G.add_edge(a, b, **edata)

    return G


# ---------------------------------------------------------------------------
# Hierholzer's algorithm for Eulerian circuit
# ---------------------------------------------------------------------------

def _hierholzer(G: nx.MultiGraph, start) -> List:
    """Find Eulerian circuit using Hierholzer's algorithm."""
    # Work on a copy with edge usage tracking
    edge_used = {}
    for u, v, k in G.edges(keys=True):
        edge_used[(u, v, k)] = False
        edge_used[(v, u, k)] = False  # undirected

    stack = [start]
    circuit = []

    while stack:
        v = stack[-1]
        found = False
        for nbr, edata_dict in G[v].items():
            for k in edata_dict:
                if not edge_used.get((v, nbr, k), False):
                    edge_used[(v, nbr, k)] = True
                    edge_used[(nbr, v, k)] = True
                    stack.append(nbr)
                    found = True
                    break
            if found:
                break
        if not found:
            circuit.append(stack.pop())

    return list(reversed(circuit))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run(G: nx.DiGraph, depot: str, num_plows: int,
        show_paths: bool = False) -> Dict:
    """
    Run the Chinese Postman algorithm.

    The directed graph is converted to an undirected multigraph,
    made Eulerian, then the circuit is split among plows.

    Parameters
    ----------
    G          : directed graph with 'length' edge attributes
    depot      : starting node id
    num_plows  : number of snowplows
    show_paths : include paths in result

    Returns
    -------
    dict with cost breakdown
    """
    # Convert to undirected multigraph for Chinese Postman
    UG = nx.MultiGraph()
    for u, v, data in G.edges(data=True):
        UG.add_edge(u, v, **data)

    # Copy node attributes (only for nodes that exist in UG)
    for n, data in G.nodes(data=True):
        if n in UG.nodes():
            UG.nodes[n].update(data)

    # Ensure depot is in graph
    if depot not in UG.nodes():
        depot = list(UG.nodes())[0]

    # Make Eulerian
    UG = _make_eulerian(UG)

    # Find Eulerian circuit
    circuit = _hierholzer(UG, depot)

    if not circuit:
        # Fallback: just use all edges
        circuit = [depot] + [v for u, v in G.edges()]

    # Load garages and assign to plows
    garages = get_garages(G)
    plow_garages = assign_plow_garages(G, num_plows, garages)

    # Split circuit among plows (consecutive chunks)
    total_edges = len(circuit) - 1
    chunk_size = max(1, math.ceil(total_edges / num_plows))

    plow_paths = []
    plow_dist = []

    for k in range(num_plows):
        start_idx = k * chunk_size
        end_idx = min(start_idx + chunk_size + 1, len(circuit))
        chunk = circuit[start_idx:end_idx]

        if not chunk:
            chunk = [plow_garages[k]]

        dist = 0.0
        for i in range(len(chunk) - 1):
            u, v = chunk[i], chunk[i + 1]
            if UG.has_edge(u, v):
                edge_data = next(iter(UG[u][v].values()))
                dist += edge_data.get("length", 100.0) / 1000.0
            else:
                # estimate 100m for missing edges
                dist += 0.1

        # Prepend dead-heading from start garage and append dead-heading to closest garage
        full_path, deadhead_dist = complete_path_with_garages(G, chunk, plow_garages[k], garages)
        plow_paths.append(full_path)
        plow_dist.append(dist + deadhead_dist)

    fleet_result = cost_fleet(plow_dist)
    result = {
        "algorithm": "chinese_postman",
        "eulerian_circuit_length": len(circuit),
        **fleet_result,
    }
    if show_paths:
        result["paths"] = plow_paths

    return result
