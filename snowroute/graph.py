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
DEFAULT_NETWORK = DATA / "network.json.gz"
BOROUGHS_FILE = DATA / "boroughs.json"
SERVICE_POINTS = DATA / "service_points.json"
# A street within this distance of a fire station or police post (P1), or of a metro station
# (P3), is raised to priority 1. 150 m is about one block in Montreal.
NEAR_DEG = 150 / 111_000


def boroughs() -> dict[str, dict]:
    """Montreal's 19 boroughs, by slug: name, short name and a simplified outline."""
    with open(BOROUGHS_FILE, encoding="utf-8") as f:
        return {b["slug"]: b for b in json.load(f)["boroughs"]}


@lru_cache(maxsize=1)
def _read(path: str = str(DEFAULT_NETWORK)) -> nx.MultiDiGraph:
    """The whole island's street network, read once per process.

    Built by scripts/build_network.py from the OpenStreetMap GraphML: only coordinates, the
    borough of each intersection, segment lengths and road classes, which is all the routing uses.
    """
    with gzip.open(path, "rt", encoding="utf-8") as f:
        raw = json.load(f)
    G = nx.MultiDiGraph(boroughs=raw["boroughs"])
    for i, (x, y, b) in enumerate(raw["nodes"]):
        G.add_node(i, x=x, y=y, borough=b)
    for u, v, length, highway in raw["edges"]:
        G.add_edge(u, v, length=float(length), highway=highway)
    return G


def service_points() -> dict:
    """Emergency services and metro stations, from Montreal's and the STM's open data."""
    with open(SERVICE_POINTS, encoding="utf-8") as f:
        return json.load(f)


def annotate(G: nx.MultiDiGraph, scenario: str) -> nx.MultiDiGraph:
    """
    Give each edge of G, in place, its cleaned road class and its priority for the scenario
    (1-4, lower = more urgent). P1 also raises streets near fire stations and police posts to
    priority 1; P3 does the same near metro stations.
    """
    if scenario not in SCENARIO_PRIORITY_FN:
        raise ValueError(f"scenario must be one of {list(SCENARIO_PRIORITY_FN)}, got '{scenario}'")
    priority_fn = SCENARIO_PRIORITY_FN[scenario]
    for _, _, data in G.edges(data=True):
        hw = _parse_highway(data.get("highway", "residential"))
        data["highway"] = hw
        data["priority"] = priority_fn(hw)

    if scenario in ("p1", "p3") and G.number_of_nodes():
        points = service_points()["emergency" if scenario == "p1" else "transit"]
        nodes = list(G.nodes())
        tree = KDTree(np.array([[G.nodes[n]["y"], G.nodes[n]["x"]] for n in nodes]))
        near = set()
        for p in points:
            for idx in tree.query_ball_point([p["lat"], p["lon"]], r=NEAR_DEG):
                near.add(nodes[idx])
        for u, v, data in G.edges(data=True):
            if u in near or v in near:
                data["priority"] = 1
    return G


# A part of a borough this long or longer that touches the rest only through streets outside
# the boundary (Île-des-Sœurs and its bridges, in Verdun) is joined to it by the shortest such
# path; shorter stubs are left out.
JOIN_MIN_KM = 0.5
JOIN_MAX_M = 5_000


def _km(G: nx.MultiDiGraph, nodes) -> float:
    return sum(d["length"] for *_, d in G.subgraph(nodes).edges(data=True)) / 1000


def load_borough(borough: str, scenario: str = "p2", network: str | os.PathLike = DEFAULT_NETWORK) -> nx.MultiDiGraph:
    """The streets of one borough, between two of its intersections, with their priorities.

    `dropped_km` is the length of the small pieces left out; `joined_km` is the length of the
    streets outside the boundary added to join a larger piece to the rest.
    """
    G = _read(str(network))
    slugs = G.graph["boroughs"]
    if borough not in slugs:
        raise ValueError(f"Unknown borough '{borough}'. Choose from {slugs}")
    b = slugs.index(borough)
    inside = {n for n, d in G.nodes(data=True) if d["borough"] == b}
    pieces = sorted(nx.weakly_connected_components(G.subgraph(inside)), key=len, reverse=True)
    keep = set(pieces[0]) if pieces else set()
    dropped = 0.0
    undirected = G.to_undirected(as_view=True)
    for piece in pieces[1:]:
        if _km(G, piece) < JOIN_MIN_KM:
            dropped += _km(G, piece)
            continue
        dist, paths = nx.multi_source_dijkstra(undirected, piece, cutoff=JOIN_MAX_M, weight="length")
        reached = [n for n in dist if n in keep]
        if not reached:
            dropped += _km(G, piece)
            continue
        target = min(reached, key=dist.get)
        keep |= set(piece) | set(paths[target])
    sub = G.subgraph(keep).copy()
    sub.graph["dropped_km"] = dropped
    sub.graph["joined_km"] = _km(G, keep) - _km(G, keep & inside)
    return annotate(sub, scenario)
