"""Precompute every run the web page can show, as gzipped JSON files.

    python -m snowroute.export            # writes site/data/, about 15 minutes
    python -m snowroute.export --borough outremont
    python -m snowroute.export --city-only   # rebuild the city summaries from the files above

One file per borough and scenario holds the street network (nodes and segments with their
priority), and for each algorithm and fleet size the measured metrics and each plow's route as
a list of node indices. One small summary per scenario, ``city_{scenario}.json``, keeps only what
the whole-city view needs: each run's kilometres per plow and its measured metrics, without the
network or the routes. The page draws everything from these files: there is no server, so it
opens instantly, and the cost model and the replay run in the browser.
"""

from __future__ import annotations

import argparse
import gzip
import json
from datetime import date
from pathlib import Path

from snowroute.cost import COST_PER_KM, DAILY_FIXED, HOURLY_NORMAL, HOURLY_OVERTIME, SPEED_KMH
from snowroute.graph import boroughs, load_borough, service_points
from snowroute.simulate import ALGORITHMS, SCENARIOS, pick_depot, run_one

FLEET = range(1, 13)
METRICS = (
    "fleet_total_cost",
    "fleet_total_distance_km",
    "fleet_makespan_hours",
    "deadhead_ratio_pct",
    "coverage_pct",
    "clearance_p1_hours",
    "clearance_p2_hours",
    "clearance_p3_hours",
)
OUT = Path(__file__).resolve().parents[1] / "site" / "data"
CITY_METRICS = ("fleet_total_distance_km", "deadhead_ratio_pct", "coverage_pct", "clearance_p1_hours", "plow_km")


def read_gz(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_city(out: Path) -> None:
    """Sum up every borough file of each scenario into the small file the whole-city view loads."""
    for scenario in SCENARIOS:
        city = {}
        for slug in boroughs():
            path = out / f"{slug}_{scenario}.json.gz"
            if not path.exists():
                continue
            data = read_gz(path)
            city[slug] = {
                "network_km": data["network_km"],
                "runs": {
                    algorithm: {k: {m: run[m] for m in CITY_METRICS} for k, run in by_k.items()}
                    for algorithm, by_k in data["runs"].items()
                },
            }
        path = out / f"city_{scenario}.json"
        path.write_text(json.dumps({"scenario": scenario, "boroughs": city}, separators=(",", ":")))
        print(f"{path.name}: {len(city)} boroughs, {path.stat().st_size / 1e3:.0f} kB")


def export_one(borough: str, scenario: str) -> dict:
    G = load_borough(borough, scenario)
    nodes = list(G.nodes())
    index = {n: i for i, n in enumerate(nodes)}
    depot = pick_depot(G)
    runs: dict[str, dict[str, dict]] = {}
    for algorithm in ALGORITHMS:
        runs[algorithm] = {}
        for k in FLEET:
            r = run_one(G, algorithm, k, depot)
            runs[algorithm][str(k)] = {
                **{m: round(float(r[m]), 3) for m in METRICS},
                "plow_km": [round(float(km), 3) for km in r["plow_km"]],
                "paths": [[index[n] for n in path if n in index] for path in r.get("paths", [])],
            }
    seen = set()
    segments = []
    for u, v, d in G.edges(data=True):
        key = (min(index[u], index[v]), max(index[u], index[v]))
        if key in seen:
            continue
        seen.add(key)
        segments.append([key[0], key[1], int(d.get("priority", 4))])
    return {
        "borough": borough,
        "name": boroughs()[borough]["name"],
        "scenario": scenario,
        "network_km": round(sum(float(d["length"]) for *_, d in G.edges(data=True)) / 1000, 2),
        "dropped_km": round(G.graph.get("dropped_km", 0.0), 2),
        "joined_km": round(G.graph.get("joined_km", 0.0), 2),
        "nodes": [[round(float(G.nodes[n]["x"]), 5), round(float(G.nodes[n]["y"]), 5)] for n in nodes],
        "segments": segments,
        "runs": runs,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--borough", action="append", choices=sorted(boroughs()), help="only these boroughs")
    parser.add_argument("--city-only", action="store_true", help="only rebuild the whole-city summaries")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.city_only:
        write_city(args.out)
        return
    points = service_points()
    index = {
        "generated": date.today().isoformat(),
        "boroughs": {
            slug: {"name": b["name"], "short": b["short"], "outline": b["outline"]} for slug, b in boroughs().items()
        },
        "scenarios": SCENARIOS,
        "algorithms": list(ALGORITHMS),
        "fleet": list(FLEET),
        "cost_model": {
            "speed_kmh": SPEED_KMH,
            "cost_per_km": COST_PER_KM,
            "daily_fixed": DAILY_FIXED,
            "hourly_first_8h": HOURLY_NORMAL,
            "hourly_after_8h": HOURLY_OVERTIME,
        },
        "service_points": {
            "emergency": points["emergency"],
            "transit": points["transit"],
            "sources": points["sources"],
        },
    }
    (args.out / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    for old in args.out.glob("*_p[123].json"):
        old.unlink()  # the previous format, uncompressed
    for borough in args.borough or boroughs():
        for scenario in SCENARIOS:
            data = export_one(borough, scenario)
            path = args.out / f"{borough}_{scenario}.json.gz"
            # mtime=0 keeps the file identical from one export to the next when nothing changed.
            with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
                f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
            best = min(data["runs"]["chinese_postman"].items(), key=lambda kv: kv[1]["fleet_total_cost"])
            print(f"{path.name}: {path.stat().st_size / 1e3:.0f} kB, cheapest Chinese postman fleet = {best[0]} plows")
    write_city(args.out)


if __name__ == "__main__":
    main()
