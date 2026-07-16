"""
Graph loader and priority assignment for Montreal snowplow optimization.

Priorities (weight 1=highest, 3=lowest):
  P1 - Public safety & emergency services (motorway, trunk, primary → hospitals/fire/police)
  P2 - Major road axes (primary, secondary, trunk)
  P3 - Public transit corridors (busway, secondary near metro/bus lines)
"""

from __future__ import annotations

import gzip
import json
import os
from functools import lru_cache
from pathlib import Path

import networkx as nx
import numpy as np
from scipy.spatial import KDTree

# ---------------------------------------------------------------------------
# Highway-type → base priority (lower = more urgent)
# ---------------------------------------------------------------------------
HIGHWAY_PRIORITY = {
    # P1 – emergency / trunk arterials
    "motorway": 1,
    "trunk": 1,
    "motorway_link": 1,
    "trunk_link": 1,
    # P2 – major axes
    "primary": 2,
    "primary_link": 2,
    "secondary": 2,
    "secondary_link": 2,
    # P3 – transit / tertiary
    "busway": 3,
    "tertiary": 3,
    "tertiary_link": 3,
    # lowest priority
    "unclassified": 4,
    "residential": 4,
    "living_street": 4,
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
        "motorway": 1,
        "trunk": 1,
        "motorway_link": 1,
        "trunk_link": 1,
        "primary": 1,
        "primary_link": 1,
        "secondary": 2,
        "secondary_link": 2,
        "busway": 3,
        "tertiary": 3,
        "tertiary_link": 3,
        "unclassified": 4,
        "residential": 4,
        "living_street": 4,
    }
    return mapping.get(hw, 4)


def _priority_p3(hw: str) -> int:
    """Priority for scenario 3: public transit corridors first."""
    mapping = {
        "busway": 1,
        "secondary": 2,
        "secondary_link": 2,  # bus lines often on secondaries
        "primary": 2,
        "primary_link": 2,
        "motorway": 2,
        "trunk": 2,
        "motorway_link": 2,
        "trunk_link": 2,
        "tertiary": 3,
        "tertiary_link": 3,
        "unclassified": 4,
        "residential": 4,
        "living_street": 4,
    }
    return mapping.get(hw, 4)


SCENARIO_PRIORITY_FN = {
    "p1": _priority_p1,
    "p2": _priority_p2,
    "p3": _priority_p3,
}


DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT_GRAPH = DATA / "montreal.graphml.gz"
SERVICE_POINTS = DATA / "service_points.json"
# A street within this distance of a fire station or police post (P1), or of a metro station
# (P3), is raised to priority 1. 150 m is about one block in Montreal.
NEAR_DEG = 150 / 111_000


@lru_cache(maxsize=2)
def _read(graphml_path: str) -> nx.DiGraph:
    """Parse the GraphML once per process: the Montreal file takes seconds to read."""
    if graphml_path.endswith(".gz"):
        with gzip.open(graphml_path, "rb") as f:
            return nx.read_graphml(f)
    return nx.read_graphml(graphml_path)


def service_points() -> dict:
    """Emergency services and metro stations, from Montreal's and the STM's open data."""
    with open(SERVICE_POINTS, encoding="utf-8") as f:
        return json.load(f)


def load_graph(graphml_path: str | os.PathLike = DEFAULT_GRAPH, scenario: str = "p2") -> nx.DiGraph:
    """
    Load the street network and annotate each edge with:
      - length    (metres, from OSM 'length')
      - highway   (cleaned highway type)
      - priority  (1-4, lower = more urgent, depends on the scenario)
      - name      (street name if available)

    P1 also raises streets near fire stations and police posts to priority 1; P3 does the same
    near metro stations.
    """
    if scenario not in SCENARIO_PRIORITY_FN:
        raise ValueError(f"scenario must be one of {list(SCENARIO_PRIORITY_FN)}, got '{scenario}'")

    G = _read(str(graphml_path)).copy()
    priority_fn = SCENARIO_PRIORITY_FN[scenario]

    for u, v, data in G.edges(data=True):
        hw = _parse_highway(data.get("highway", "residential"))
        data["highway"] = hw
        try:
            data["length"] = float(data.get("length", 100.0))
        except (TypeError, ValueError):
            data["length"] = 100.0
        data["priority"] = priority_fn(hw)
        data.setdefault("name", "")

    if scenario in ("p1", "p3") and G.number_of_nodes():
        points = service_points()["emergency" if scenario == "p1" else "transit"]
        nodes = list(G.nodes())
        coords = np.array([[float(G.nodes[n].get("y", 0)), float(G.nodes[n].get("x", 0))] for n in nodes])
        tree = KDTree(coords)
        near = set()
        for p in points:
            for idx in tree.query_ball_point([p["lat"], p["lon"]], r=NEAR_DEG):
                near.add(nodes[idx])
        for u, v, data in G.edges(data=True):
            if u in near or v in near:
                data["priority"] = 1

    return G


def get_subgraph_by_bbox(G: nx.DiGraph, lat_min: float, lat_max: float, lon_min: float, lon_max: float) -> nx.DiGraph:
    """Return the subgraph whose nodes fall inside the bounding box."""
    keep = [
        n
        for n, d in G.nodes(data=True)
        if lat_min <= float(d.get("y", 0)) <= lat_max and lon_min <= float(d.get("x", 0)) <= lon_max
    ]
    return G.subgraph(keep).copy()


# Bounding boxes for the four requested boroughs (approximate)
BOROUGH_BBOX = {
    "outremont": (45.508, 45.530, -73.625, -73.595),
    "verdun": (45.455, 45.480, -73.585, -73.545),
    "anjou": (45.590, 45.635, -73.590, -73.540),
    "rdp_pat": (45.620, 45.680, -73.530, -73.460),  # Rivière-des-Prairies–Pointe-aux-Trembles
}


def load_borough(graphml_path: str | os.PathLike, borough: str, scenario: str = "p2") -> nx.DiGraph:
    """Load the full graph and extract a borough subgraph."""
    if borough not in BOROUGH_BBOX:
        raise ValueError(f"Unknown borough '{borough}'. Choose from {list(BOROUGH_BBOX)}")
    G = load_graph(graphml_path, scenario)
    bbox = BOROUGH_BBOX[borough]
    sub = get_subgraph_by_bbox(G, *bbox)
    # Cutting the city along a rectangle leaves a few street stubs that connect to the borough
    # only through streets outside it. No plow route can reach them from inside, so they are
    # left out, for every algorithm alike; `dropped_km` says how much.
    if sub.number_of_nodes():
        main = max(nx.weakly_connected_components(sub), key=len)
        total = sum(float(d.get("length", 0)) for *_, d in sub.edges(data=True))
        sub = sub.subgraph(main).copy()
        kept = sum(float(d.get("length", 0)) for *_, d in sub.edges(data=True))
        sub.graph["dropped_km"] = (total - kept) / 1000
    return sub
