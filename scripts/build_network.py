"""Build the compact street network and the borough boundaries the routing reads.

    python scripts/build_network.py

Reads data/montreal.graphml.gz (the OpenStreetMap drivable network of the island) and the
boundaries of Montreal's 19 boroughs from donnees.montreal.ca, then writes:

- data/network.json.gz: every intersection (longitude, latitude, borough) and every street
  segment (from, to, length in metres, road class). Only what the routing uses is kept, so the
  server holds the whole island in a fraction of the memory the GraphML takes.
- data/boroughs.json: each borough's name and a simplified outline, for the map.

An intersection belongs to the borough whose boundary contains it; a borough's network is the
set of streets between two of its intersections.
"""

from __future__ import annotations

import gzip
import json
import re
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path

import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
GRAPHML = ROOT / "data" / "montreal.graphml.gz"
BOUNDARIES = (
    "https://donnees.montreal.ca/dataset/9797a946-9da8-41ec-8815-f6b276dec7e9/resource/"
    "e18bfd07-edc8-4ce8-8a5a-3b617662a794/download/limites-administratives-agglomeration.geojson"
)
UA = {"User-Agent": "Mozilla/5.0 montreal-snow-routing"}
# Slugs already used in the page's links; every other borough gets one from its name.
KEPT_SLUGS = {
    "Outremont": "outremont",
    "Verdun": "verdun",
    "Anjou": "anjou",
    "Rivière-des-Prairies-Pointe-aux-Trembles": "rdp_pat",
}
# Shortest name each borough is known by, for buttons and headlines.
SHORT = {
    "Rivière-des-Prairies-Pointe-aux-Trembles": "RDP–PAT",
    "Villeray-Saint-Michel-Parc-Extension": "Villeray–Saint-Michel–Parc-Ex",
    "Côte-des-Neiges-Notre-Dame-de-Grâce": "CDN–NDG",
    "Mercier-Hochelaga-Maisonneuve": "Mercier–Hochelaga-Maisonneuve",
    "L'Île-Bizard-Sainte-Geneviève": "L'Île-Bizard–Sainte-Geneviève",
}


def slug(name: str) -> str:
    if name in KEPT_SLUGS:
        return KEPT_SLUGS[name]
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def inside(lon: np.ndarray, lat: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    """Even-odd rule over every ring of a multipolygon, holes included."""
    hit = np.zeros(lon.shape, dtype=bool)
    for ring in rings:
        x0, y0 = ring[:-1, 0], ring[:-1, 1]
        x1, y1 = ring[1:, 0], ring[1:, 1]
        for a, b, c, d in zip(x0, y0, x1, y1):
            crosses = (b > lat) != (d > lat)
            if not crosses.any():
                continue
            x_at = a + (lat - b) * (c - a) / ((d - b) or 1e-12)
            hit ^= crosses & (lon < x_at)
    return hit


def simplify(points: np.ndarray, tol: float) -> np.ndarray:
    """Douglas-Peucker, enough to draw an outline at city scale."""
    if len(points) < 3:
        return points
    start, end = points[0], points[-1]
    seg = end - start
    norm = np.hypot(*seg) or 1e-12
    dist = np.abs(seg[0] * (points[:, 1] - start[1]) - seg[1] * (points[:, 0] - start[0])) / norm
    i = int(np.argmax(dist))
    if dist[i] <= tol:
        return np.array([start, end])
    return np.vstack([simplify(points[: i + 1], tol)[:-1], simplify(points[i:], tol)])


def outline_of(ring: np.ndarray, tol: float = 0.00015) -> list[list[float]]:
    """A closed ring starts and ends on the same point: split it at its farthest point first."""
    far = int(np.argmax(np.hypot(*(ring - ring[0]).T)))
    half = np.vstack([simplify(ring[: far + 1], tol)[:-1], simplify(ring[far:], tol)])
    return half.round(5).tolist()


def main() -> None:
    with urllib.request.urlopen(urllib.request.Request(BOUNDARIES, headers=UA), timeout=300) as r:
        features = json.load(r)["features"]
    boroughs = [f for f in features if f["properties"]["TYPE"] == "Arrondissement"]
    boroughs.sort(key=lambda f: f["properties"]["NOM"])

    with gzip.open(GRAPHML, "rb") as f:
        G = nx.read_graphml(f)
    ids = list(G.nodes())
    lon = np.array([float(G.nodes[n]["x"]) for n in ids])
    lat = np.array([float(G.nodes[n]["y"]) for n in ids])
    owner = np.full(len(ids), -1)

    out = []
    for b, feature in enumerate(boroughs):
        name = feature["properties"]["NOM"]
        rings = [np.array(ring) for poly in feature["geometry"]["coordinates"] for ring in poly]
        owner[inside(lon, lat, rings) & (owner < 0)] = b
        outline = [outline_of(np.array(poly[0])) for poly in feature["geometry"]["coordinates"]]
        out.append({"slug": slug(name), "name": name, "short": SHORT.get(name, name), "outline": outline})
        print(f"{name}: {(owner == b).sum()} intersections")

    position = {n: i for i, n in enumerate(ids)}
    edges = []
    for u, v, d in G.edges(data=True):
        hw = d.get("highway", "residential")
        edges.append([position[u], position[v], round(float(d.get("length", 100.0)), 1), hw])
    network = {
        "source": "OpenStreetMap contributors (ODbL), drivable network of the island of Montreal",
        "boroughs": [b["slug"] for b in out],
        "nodes": [[round(float(x), 6), round(float(y), 6), int(o)] for x, y, o in zip(lon, lat, owner)],
        "edges": edges,
    }
    with gzip.open(ROOT / "data" / "network.json.gz", "wt", encoding="utf-8") as f:
        json.dump(network, f, separators=(",", ":"))
    meta = {
        "retrieved": date.today().isoformat(),
        "source": "Limites administratives de l'agglomération de Montréal, donnees.montreal.ca (CC BY 4.0)",
        "boroughs": out,
    }
    (ROOT / "data" / "boroughs.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(ids)} intersections, {len(edges)} segments, {(owner < 0).sum()} outside any borough")


if __name__ == "__main__":
    main()
