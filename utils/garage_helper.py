import networkx as nx
import math
import statistics
from typing import List, Tuple, Dict, Optional

# The 19 global garages coordinates (longitude, latitude) computed from montreal_complete
MONTREAL_GARAGES_COORDS = [
    (-73.5043631, 45.6631645),
    (-73.6345662, 45.4858023),
    (-73.8787629, 45.4823677),
    (-73.6505862, 45.5513746),
    (-73.5808494, 45.5918006),
    (-73.7352558, 45.5067049),
    (-73.5638309, 45.4796905),
    (-73.6933926, 45.4456511),
    (-73.5807888, 45.6419011),
    (-73.6080129, 45.5237475),
    (-73.5374328, 45.5972063),
    (-73.6899083, 45.5199288),
    (-73.6312534, 45.4328289),
    (-73.5995184, 45.559409),
    (-73.8294513, 45.5056361),
    (-73.627976, 45.5984822),
    (-73.5636921, 45.5189006),
    (-73.550333, 45.5558947),
    (-73.5929685, 45.4565267)
]

def get_edge_length_km(G: nx.Graph, u, v) -> float:
    """Helper to get the length of an edge (u, v) in kilometers.

    If the directed edge doesn't exist, fall back to the reverse edge if present.
    """
    if G.has_edge(u, v):
        if G.is_multigraph():
            lengths = []
            for key, data in G[u][v].items():
                lengths.append(float(data.get("length", 100.0)) / 1000.0)
            return min(lengths) if lengths else 0.1
        else:
            return float(G[u][v].get("length", 100.0)) / 1000.0

    if G.has_edge(v, u):
        if G.is_multigraph():
            lengths = []
            for key, data in G[v][u].items():
                lengths.append(float(data.get("length", 100.0)) / 1000.0)
            return min(lengths) if lengths else 0.1
        else:
            return float(G[v][u].get("length", 100.0)) / 1000.0

    return 0.1

def get_path_distance_km(G: nx.Graph, path: List) -> float:
    """Compute the total distance of a node path in kilometers."""
    if not path or len(path) < 2:
        return 0.0
    dist = 0.0
    for i in range(len(path) - 1):
        dist += get_edge_length_km(G, path[i], path[i+1])
    return dist

def get_garages(G: nx.Graph) -> List:
    """Find which of the 19 Montreal garages fall inside the bounding box of G.
    If none match, fallback to the centroid of the graph nodes."""
    xs = [float(d.get("x", 0)) for n, d in G.nodes(data=True)]
    ys = [float(d.get("y", 0)) for n, d in G.nodes(data=True)]
    if not xs:
        return []
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    
    # 500m margin in degrees approx (0.005)
    margin = 0.005
    garages_in_graph = []
    for gx, gy in MONTREAL_GARAGES_COORDS:
        if x_min - margin <= gx <= x_max + margin and y_min - margin <= gy <= y_max + margin:
            # find closest node in G to this garage coord
            closest_node = min(G.nodes(data=True), key=lambda n: (float(n[1]['x']) - gx)**2 + (float(n[1]['y']) - gy)**2)
            garages_in_graph.append(closest_node[0])
            
    # Fallback to centroid if none matched
    if not garages_in_graph:
        cx, cy = statistics.mean(xs), statistics.mean(ys)
        depot = min(G.nodes(), key=lambda n: (float(G.nodes[n].get("x", 0)) - cx) ** 2 + (float(G.nodes[n].get("y", 0)) - cy) ** 2)
        garages_in_graph.append(depot)
        
    return list(set(garages_in_graph))

def assign_plow_garages(G: nx.Graph, num_plows: int, garages: List) -> List:
    """Assign starting garages to each plow in the fleet.
    Distributes evenly if num_plows >= len(garages),
    otherwise groups garages using K-Means to find 'epicentres' and assigns one to each."""
    if num_plows >= len(garages):
        assignments = []
        for i in range(num_plows):
            assignments.append(garages[i % len(garages)])
        return assignments
    else:
       #  greedy k-center on Euclidean coords
            coords = {g: (float(G.nodes[g]['x']), float(G.nodes[g]['y'])) for g in garages}
            xs = [c[0] for c in coords.values()]
            ys = [c[1] for c in coords.values()]
            cx, cy = statistics.mean(xs), statistics.mean(ys)
            # pick first centre as the garage closest to centroid
            first = min(garages, key=lambda g: (coords[g][0] - cx) ** 2 + (coords[g][1] - cy) ** 2)
            centres = [first]
            while len(centres) < num_plows:
                # choose the garage that maximizes distance to current centres
                candidate = max(
                    garages,
                    key=lambda g: min((coords[g][0] - coords[c][0]) ** 2 + (coords[g][1] - coords[c][1]) ** 2 for c in centres)
                )
                if candidate in centres:
                    break
                centres.append(candidate)
            return centres

def complete_path_with_garages(G: nx.Graph, path: List, start_garage, garages: List) -> Tuple[List, float]:
    """Prepends dead-heading from start_garage to the start of path, and appends
    dead-heading from the end of path to the closest garage in garages.
    Returns (completed_path, dead_heading_dist_km)."""
    if not path:
        return [start_garage], 0.0
        
    # 1. Path from start_garage to path[0]
    deadhead_start = []
    dist_start = 0.0
    u0 = path[0]
    if start_garage != u0:
        try:
            deadhead_start = nx.shortest_path(G, start_garage, u0, weight="length")
            dist_start = get_path_distance_km(G, deadhead_start)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            try:
                deadhead_start = nx.shortest_path(G.to_undirected(as_view=True), start_garage, u0, weight="length")
                dist_start = get_path_distance_km(G, deadhead_start)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                pass
            
    # 2. Path from path[-1] to closest garage
    un = path[-1]
    
    # We find the closest garage using shortest path length, fallback to euclidean
    closest_garage = None
    min_dist = float('inf')
    for g in garages:
        try:
            d = nx.shortest_path_length(G, un, g, weight="length")
            if d < min_dist:
                min_dist = d
                closest_garage = g
        except nx.NetworkXNoPath:
            pass
            
    if closest_garage is None:
        # Euclidean fallback
        closest_garage = min(garages, key=lambda g: (float(G.nodes[g]['x']) - float(G.nodes[un]['x']))**2 + 
                                                   (float(G.nodes[g]['y']) - float(G.nodes[un]['y']))**2)
        
    deadhead_end = []
    dist_end = 0.0
    if un != closest_garage:
        try:
            deadhead_end = nx.shortest_path(G, un, closest_garage, weight="length")
            dist_end = get_path_distance_km(G, deadhead_end)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            try:
                deadhead_end = nx.shortest_path(G.to_undirected(as_view=True), un, closest_garage, weight="length")
                dist_end = get_path_distance_km(G, deadhead_end)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                pass
            
    # Combine the paths
    full_path = []
    if deadhead_start:
        full_path.extend(deadhead_start[:-1])
    full_path.extend(path)
    if deadhead_end:
        full_path.extend(deadhead_end[1:])
        
    return full_path, dist_start + dist_end

def _dijkstra_multigoal(G, start: str, goals: set, max_dist: float = 10000.0) -> Tuple[Optional[List[str]], Optional[float]]:
    """
    Run Dijkstra starting at start node and stop as soon as any node in goals is reached.
    Returns (path, distance_in_meters).
    """
    import heapq
    if start not in G:
        return None, None
    queue = [(0.0, start)]
    visited = {start: 0.0}
    predecessor = {start: None}
    found_goal = None
    while queue:
        dist, node = heapq.heappop(queue)
        if dist > max_dist:
            break
        if dist > visited.get(node, float("inf")):
            continue
        if node in goals:
            found_goal = node
            break
        
        # Expand neighbors
        if node in G:
            for nbr, edata_dict in G[node].items():
                for key, edata in (edata_dict.items() if G.is_multigraph() else [(0, edata_dict)]):
                    l = float(edata.get("length", 100.0))
                    new_dist = dist + l
                    if new_dist < visited.get(nbr, float("inf")):
                        visited[nbr] = new_dist
                        predecessor[nbr] = node
                        heapq.heappush(queue, (new_dist, nbr))
                        
    if found_goal is not None:
        path = []
        curr = found_goal
        while curr is not None:
            path.append(curr)
            curr = predecessor[curr]
        path.reverse()
        return path, visited[found_goal]
    return None, None


def find_next_unvisited_path(G: nx.DiGraph, current: str, edge_done: Dict[Tuple, bool], unvisited_nodes: Optional[set] = None, max_dist: float = 10000.0) -> Tuple[List[str], float]:
    """
    Find the closest node that has at least one unvisited outgoing edge in G,
    and return the path and distance to it.
    
    Tries:
      1. Directed Dijkstra on G.
      2. Undirected Dijkstra on G.to_undirected(as_view=True).
      3. Euclidean coordinate distance fallback (teleportation).
    """
    # 1. Identify all nodes in G with at least one unvisited outgoing edge
    if unvisited_nodes is None:
        unvisited_nodes = set()
        if G.is_multigraph():
            for u, v, key in G.edges(keys=True):
                if not edge_done.get((u, v, key), False):
                    unvisited_nodes.add(u)
        else:
            for u, v in G.edges():
                if not edge_done.get((u, v), False):
                    unvisited_nodes.add(u)
            
    if not unvisited_nodes:
        return [], 0.0

    # 2. Try directed Dijkstra from current
    path, dist = _dijkstra_multigoal(G, current, unvisited_nodes, max_dist)
    if path:
        return path, dist / 1000.0

    # 3. Try undirected Dijkstra from current
    try:
        UG = G.to_undirected(as_view=True)
        path, dist = _dijkstra_multigoal(UG, current, unvisited_nodes, max_dist)
        if path:
            return path, dist / 1000.0
    except Exception:
        pass

    # 4. Try Euclidean distance fallback (teleportation)
    cx, cy = float(G.nodes[current].get("x", 0)), float(G.nodes[current].get("y", 0))
    best_node = None
    best_eucl = float("inf")
    for node in unvisited_nodes:
        nx_val = float(G.nodes[node].get("x", 0))
        ny_val = float(G.nodes[node].get("y", 0))
        d2 = (nx_val - cx) ** 2 + (ny_val - cy) ** 2
        if d2 < best_eucl:
            best_eucl = d2
            best_node = node
            
    if best_node is not None:
        dx = (float(G.nodes[best_node].get("x", 0)) - cx) * 78.0
        dy = (float(G.nodes[best_node].get("y", 0)) - cy) * 111.0
        dist_km = math.sqrt(dx**2 + dy**2)
        return [current, best_node], dist_km

    return [], 0.0


def find_next_unvisited_path_subgraph(subG: nx.DiGraph, G_full: nx.DiGraph, current: str, edge_done: Dict[Tuple, bool], unvisited_nodes: Optional[set] = None, max_dist: float = 10000.0) -> Tuple[List[str], float]:
    """
    Find the closest node that has at least one unvisited outgoing edge in subG,
    and return the path and distance to it.
    
    Tries:
      1. Directed Dijkstra on subG.
      2. Undirected Dijkstra on subG.
      3. Directed Dijkstra on G_full.
      4. Undirected Dijkstra on G_full.
      5. Euclidean coordinate distance fallback (teleportation).
    """
    # 1. Identify all nodes in subG with at least one unvisited outgoing edge in subG
    if unvisited_nodes is None:
        unvisited_nodes = set()
        if subG.is_multigraph():
            for u, v, key in subG.edges(keys=True):
                if not edge_done.get((u, v, key), False):
                    unvisited_nodes.add(u)
        else:
            for u, v in subG.edges():
                if not edge_done.get((u, v), False):
                    unvisited_nodes.add(u)
            
    if not unvisited_nodes:
        return [], 0.0

    # 2. Try directed Dijkstra on subG
    path, dist = _dijkstra_multigoal(subG, current, unvisited_nodes, max_dist)
    if path:
        return path, dist / 1000.0

    # 3. Try undirected Dijkstra on subG
    try:
        path, dist = _dijkstra_multigoal(subG.to_undirected(as_view=True), current, unvisited_nodes, max_dist)
        if path:
            return path, dist / 1000.0
    except Exception:
        pass

    # 4. Try directed Dijkstra on G_full
    path, dist = _dijkstra_multigoal(G_full, current, unvisited_nodes, max_dist)
    if path:
        return path, dist / 1000.0

    # 5. Try undirected Dijkstra on G_full
    try:
        path, dist = _dijkstra_multigoal(G_full.to_undirected(as_view=True), current, unvisited_nodes, max_dist)
        if path:
            return path, dist / 1000.0
    except Exception:
        pass

    # 6. Try Euclidean distance fallback (teleportation)
    cx, cy = float(G_full.nodes[current].get("x", 0)), float(G_full.nodes[current].get("y", 0))
    best_node = None
    best_eucl = float("inf")
    for node in unvisited_nodes:
        nx_val = float(G_full.nodes[node].get("x", 0))
        ny_val = float(G_full.nodes[node].get("y", 0))
        d2 = (nx_val - cx) ** 2 + (ny_val - cy) ** 2
        if d2 < best_eucl:
            best_eucl = d2
            best_node = node
            
    if best_node is not None:
        dx = (float(G_full.nodes[best_node].get("x", 0)) - cx) * 78.0
        dy = (float(G_full.nodes[best_node].get("y", 0)) - cy) * 111.0
        dist_km = math.sqrt(dx**2 + dy**2)
        return [current, best_node], dist_km

    return [], 0.0
