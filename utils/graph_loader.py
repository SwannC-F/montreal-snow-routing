"""
Graph loader and priority assignment for Montreal snowplow optimization.

Priorities (weight 1=highest, 3=lowest):
  P1 - Public safety & emergency services (motorway, trunk, primary → hospitals/fire/police)
  P2 - Major road axes (primary, secondary, trunk)
  P3 - Public transit corridors (busway, secondary near metro/bus lines)
"""

import networkx as nx
import os

# ---------------------------------------------------------------------------
# Highway-type → base priority (lower = more urgent)
# ---------------------------------------------------------------------------
HIGHWAY_PRIORITY = {
    # P1 – emergency / trunk arterials
    "motorway":        1,
    "trunk":           1,
    "motorway_link":   1,
    "trunk_link":      1,
    # P2 – major axes
    "primary":         2,
    "primary_link":    2,
    "secondary":       2,
    "secondary_link":  2,
    # P3 – transit / tertiary
    "busway":          3,
    "tertiary":        3,
    "tertiary_link":   3,
    # lowest priority
    "unclassified":    4,
    "residential":     4,
    "living_street":   4,
}


def _parse_highway(hw_raw: str) -> str:
    """Return the dominant highway type even when the field is a list string."""
    if hw_raw is None:
        return "residential"
    hw = hw_raw.strip()
    if hw.startswith("["):
        # e.g. "['primary', 'primary_link']"
        parts = hw.strip("[]").replace("'", "").split(", ")
        # pick highest priority element
        best = min(parts, key=lambda h: HIGHWAY_PRIORITY.get(h.strip(), 99))
        return best.strip()
    return hw


def _priority_p1(hw: str) -> int:
    """Priority for scenario 1: emergency services first."""
    base = HIGHWAY_PRIORITY.get(hw, 4)
    return base  # already: 1=motor/trunk, 2=primary/secondary, 3=tertiary/bus, 4=residential


def _priority_p2(hw: str) -> int:
    """Priority for scenario 2: major axes first."""
    mapping = {
        "motorway": 1, "trunk": 1, "motorway_link": 1, "trunk_link": 1,
        "primary": 1, "primary_link": 1,
        "secondary": 2, "secondary_link": 2,
        "busway": 3, "tertiary": 3, "tertiary_link": 3,
        "unclassified": 4, "residential": 4, "living_street": 4,
    }
    return mapping.get(hw, 4)


def _priority_p3(hw: str) -> int:
    """Priority for scenario 3: public transit corridors first."""
    mapping = {
        "busway": 1,
        "secondary": 2, "secondary_link": 2,   # bus lines often on secondaries
        "primary": 2, "primary_link": 2,
        "motorway": 2, "trunk": 2, "motorway_link": 2, "trunk_link": 2,
        "tertiary": 3, "tertiary_link": 3,
        "unclassified": 4, "residential": 4, "living_street": 4,
    }
    return mapping.get(hw, 4)


SCENARIO_PRIORITY_FN = {
    "p1": _priority_p1,
    "p2": _priority_p2,
    "p3": _priority_p3,
}


def load_graph(graphml_path: str, scenario: str = "p2") -> nx.DiGraph:
    """
    Load a GraphML file and annotate each edge with:
      - length  (metres, from OSM 'length' attribute)
      - highway  (cleaned highway type)
      - priority  (1–4, lower = more urgent, depends on scenario)
      - name  (street name if available)

    Parameters
    ----------
    graphml_path : path to the .graphml file
    scenario     : 'p1', 'p2', or 'p3'

    Returns
    -------
    nx.DiGraph with enriched edge attributes.
    """
    if scenario not in SCENARIO_PRIORITY_FN:
        raise ValueError(f"scenario must be one of {list(SCENARIO_PRIORITY_FN)}, got '{scenario}'")

    G = nx.read_graphml(graphml_path)

    priority_fn = SCENARIO_PRIORITY_FN[scenario]

    for u, v, data in G.edges(data=True):
        hw_raw = data.get("highway", "residential")
        hw = _parse_highway(hw_raw)
        data["highway"] = hw

        # length in metres → keep as float
        try:
            data["length"] = float(data.get("length", 100.0))
        except (TypeError, ValueError):
            data["length"] = 100.0

        data["priority"] = priority_fn(hw)
        # name fallback
        data.setdefault("name", "")

    # Load emergency and transit coordinates
    import json
    coords_path = None
    for path in ["data/emergency_coords.json", "../data/emergency_coords.json", "emergency_coords.json"]:
        if os.path.exists(path):
            coords_path = path
            break
    if not coords_path:
        possible = os.path.join(os.path.dirname(__file__), "../../data/emergency_coords.json")
        if os.path.exists(possible):
            coords_path = possible

    emergency_points = []
    transit_points = []
    if coords_path:
        try:
            with open(coords_path, "r") as f:
                coords_data = json.load(f)
            for key, val in coords_data.items():
                if "emergency" in val:
                    emergency_points.extend(val["emergency"])
                if "transit" in val:
                    transit_points.extend(val["transit"])
        except Exception as e:
            print(f"Warning: failed to load emergency coordinates: {e}")

    # Build KDTree for spatial queries
    emergency_nodes = set()
    transit_nodes = set()
    
    if len(G.nodes()) > 0 and (emergency_points or transit_points):
        from scipy.spatial import KDTree
        import numpy as np
        
        node_list = list(G.nodes())
        node_coords = []
        for n in node_list:
            y = float(G.nodes[n].get("y", 0))
            x = float(G.nodes[n].get("x", 0))
            node_coords.append([y, x])
        
        tree = KDTree(np.array(node_coords))
        
        # 150m in degrees approx (150 / 111000 = 0.00135)
        r_deg = 0.00135
        
        if scenario == "p1" and emergency_points:
            for lat, lon in emergency_points:
                indices = tree.query_ball_point([lat, lon], r=r_deg)
                for idx in indices:
                    emergency_nodes.add(node_list[idx])
                    
        if scenario == "p3" and transit_points:
            for lat, lon in transit_points:
                indices = tree.query_ball_point([lat, lon], r=r_deg)
                for idx in indices:
                    transit_nodes.add(node_list[idx])

    # For scenario p1, prefer actual emergency/service nodes or coordinate-matched nodes
    if scenario == "p1":
        emergency_keywords = {"hospital", "police", "fire_station", "clinic", "ambulance", "emergency"}
        for n, d in G.nodes(data=True):
            amen = str(d.get("amenity", "")).lower()
            em = str(d.get("emergency", "")).lower()
            if amen in emergency_keywords or em in emergency_keywords:
                emergency_nodes.add(n)

        for u, v, data in G.edges(data=True):
            if u in emergency_nodes or v in emergency_nodes:
                data["priority"] = 1

    # For scenario p3, prefer public transit coordinate-matched nodes
    if scenario == "p3":
        for u, v, data in G.edges(data=True):
            if u in transit_nodes or v in transit_nodes:
                data["priority"] = 1

    return G


def get_subgraph_by_bbox(G: nx.DiGraph, lat_min: float, lat_max: float,
                          lon_min: float, lon_max: float) -> nx.DiGraph:
    """Return the subgraph whose nodes fall inside the bounding box."""
    keep = [
        n for n, d in G.nodes(data=True)
        if lat_min <= float(d.get("y", 0)) <= lat_max
        and lon_min <= float(d.get("x", 0)) <= lon_max
    ]
    return G.subgraph(keep).copy()


# Bounding boxes for the four requested boroughs (approximate)
BOROUGH_BBOX = {
    "outremont":   (45.508, 45.530, -73.625, -73.595),
    "verdun":      (45.455, 45.480, -73.585, -73.545),
    "anjou":       (45.590, 45.635, -73.590, -73.540),
    "rdp_pat":     (45.620, 45.680, -73.530, -73.460),  # Rivière-des-Prairies–Pointe-aux-Trembles
}


def load_borough(graphml_path: str, borough: str, scenario: str = "p2") -> nx.DiGraph:
    """Load the full graph and extract a borough subgraph."""
    if borough not in BOROUGH_BBOX:
        raise ValueError(f"Unknown borough '{borough}'. Choose from {list(BOROUGH_BBOX)}")
    G = load_graph(graphml_path, scenario)
    bbox = BOROUGH_BBOX[borough]
    return get_subgraph_by_bbox(G, *bbox)
