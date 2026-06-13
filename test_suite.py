"""
Unified test suite for the snowplow optimization project.

This script runs the routing algorithms on one or more boroughs and scenarios,
then prints a cost/time comparison.

Usage:
    python3 clem_src/test_suite.py --graph data/montreal_complete.graphml \
                                   --areas outremont verdun anjou rdp_pat \
                                   --plows 1-5 \
                                   --scenarios p1 p2 p3
"""

import sys
import os
import csv
import argparse
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from utils.graph_loader import load_graph, load_borough, BOROUGH_BBOX
from cost_analysis.cost_model import summarize_fleet
from cost_analysis.analysis import (
    compare_algorithms,
    scenario_summary,
    plot_actual_cost_vs_fleet,
    plot_algorithm_comparison,
    plot_overall_algorithm_comparison,
)

from algorithms.greedy_uniform.greedy_uniform import run as run_greedy_uniform
from algorithms.greedy_distributed.greedy_distributed import run as run_greedy_distributed
from algorithms.chinese_postman.chinese_postman import run as run_chinese_postman
from algorithms.kmeans_euler.kmeans_euler import run as run_kmeans_euler

ALGORITHMS = {
    "greedy_uniform":     run_greedy_uniform,
    "greedy_distributed": run_greedy_distributed,
    "chinese_postman":    run_chinese_postman,
    "kmeans_euler":       run_kmeans_euler,
}

ALGORITHM_ALIASES = {
    "greedy-uniform": "greedy_uniform",
    "greedy-distributed": "greedy_distributed",
    "chinese-postman": "chinese_postman",
    "kmeans-euler": "kmeans_euler",
}

SCENARIO_LABELS = {
    "p1": "P1 — Emergency services",
    "p2": "P2 — Major road axes",
    "p3": "P3 — Public transit",
}


def pick_depot(G):
    """Pick the node closest to the graph centroid as depot."""
    import statistics
    xs = [float(d.get("x", 0)) for n, d in G.nodes(data=True)]
    ys = [float(d.get("y", 0)) for n, d in G.nodes(data=True)]
    if not xs:
        return list(G.nodes())[0]
    cx, cy = statistics.mean(xs), statistics.mean(ys)
    return min(G.nodes(), key=lambda n: (
        (float(G.nodes[n].get("x", 0)) - cx) ** 2 +
        (float(G.nodes[n].get("y", 0)) - cy) ** 2
    ))


def parse_plows(plow_args):
    plows = set()
    for token in plow_args:
        token = token.strip()
        if not token:
            continue
        if "-" in token:
            parts = token.split("-", 1)
            if len(parts) != 2:
                raise ValueError(f"Invalid plow range '{token}'")
            start = int(parts[0])
            end = int(parts[1])
            if start <= 0 or end < start:
                raise ValueError(f"Invalid plow range '{token}'")
            plows.update(range(start, end + 1))
        else:
            value = int(token)
            if value <= 0:
                raise ValueError(f"Invalid plow value '{token}'")
            plows.add(value)
    if not plows:
        raise ValueError("At least one plow count must be provided via --plows")
    return sorted(plows)


def normalize_areas(area_args):
    areas = []
    for token in area_args:
        token = token.strip().lower()
        if token == "all":
            areas.extend(BOROUGH_BBOX.keys())
        elif token == "montreal" or token in BOROUGH_BBOX:
            areas.append(token)
        else:
            raise ValueError(
                f"Unknown area '{token}'. Use montreal, all, or one of {list(BOROUGH_BBOX)}"
            )
    seen = set()
    normalized = []
    for area in areas:
        if area not in seen:
            seen.add(area)
            normalized.append(area)
    return normalized


def select_algorithms(algo_name: str):
    algo_name = algo_name.strip().lower()
    if algo_name == "all":
        return ALGORITHMS
    if algo_name in ALGORITHMS:
        return {algo_name: ALGORITHMS[algo_name]}
    if algo_name in ALGORITHM_ALIASES:
        canonical = ALGORITHM_ALIASES[algo_name]
        return {canonical: ALGORITHMS[canonical]}
    raise ValueError(
        f"Unknown algorithm '{algo_name}'. Choose one of {list(ALGORITHMS)} or 'all'"
    )


def load_area(graph_path: str, area: str, scenario: str):
    if area == "montreal":
        return load_graph(graph_path, scenario=scenario)
    return load_borough(graph_path, area, scenario)


def export_paths_csv(results: list, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "all_paths_export.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["borough", "scenario", "algorithm", "num_vehicles", "plow_id", "step", "node_id"])
        for r in results:
            borough = r.get("borough", "montreal")
            scenario = r.get("scenario", "unknown")
            algo = r.get("algorithm", "unknown")
            k = r.get("num_vehicles", 0)
            paths = r.get("paths", [])
            for plow_id, path in enumerate(paths, start=1):
                for step, node in enumerate(path, start=1):
                    writer.writerow([borough, scenario, algo, k, plow_id, step, node])
    print(f"Exported combined CSV to {csv_path}")


def create_result_gif(graph_path: str, result: dict, out_dir: str):
    try:
        import imageio
        import matplotlib.pyplot as plt
        import networkx as nx
    except ImportError:
        print("GIF export skipped: imageio or matplotlib not installed.")
        return

    os.makedirs(out_dir, exist_ok=True)
    if result.get("borough") == "montreal":
        G = load_graph(graph_path, scenario=result.get("scenario", "p2"))
    else:
        G = load_borough(graph_path, result.get("borough"), result.get("scenario", "p2"))

    paths = result.get("paths", [])
    if not paths:
        return

    filename = os.path.join(
        out_dir,
        f"{result.get('algorithm')}_{result.get('scenario')}_{result.get('num_vehicles')}_paths.gif"
    )
    pos = {n: (float(d.get("x", 0)), float(d.get("y", 0))) for n, d in G.nodes(data=True)}
    if not pos:
        pos = nx.spring_layout(G, seed=42)

    frames = []
    for plow_id, path in enumerate(paths, start=1):
        for i in range(1, min(len(path), 50)):
            plt.figure(figsize=(8, 6))
            nx.draw(G, pos, node_size=10, node_color="#cccccc", edge_color="#eeeeee",
                    linewidths=0.2, with_labels=False)
            nx.draw_networkx_edges(
                G,
                pos,
                edgelist=[(path[j - 1], path[j]) for j in range(1, i + 1)],
                edge_color="red",
                width=2,
            )
            plt.title(
                f"{result.get('algorithm')} {result.get('scenario')} k={result.get('num_vehicles')} plow={plow_id}"
            )
            plt.axis("off")
            frame_path = os.path.join(
                out_dir,
                f"tmp_{result.get('algorithm')}_{result.get('scenario')}_{result.get('num_vehicles')}_{plow_id}_{i}.png"
            )
            plt.savefig(frame_path, dpi=100)
            plt.close()
            frames.append(imageio.imread(frame_path))
            os.remove(frame_path)

def analyze_simulation_paths(G, paths: list) -> dict:
    """
    Perform a post-hoc analysis of the vehicle paths to compute:
      - total_distance_km
      - total_plowed_km
      - total_deadhead_km
      - deadhead_ratio_pct
      - clearance_times_hr (P1, P2, P3/P4)
      - makespan
    """
    from cost_analysis.cost_model import cost_fleet
    import networkx as nx
    import math

    # Map (u, v) -> list of edges with their key, priority, length, and plowed state
    # This allows tracking coverage of individual parallel edges in MultiGraphs.
    available_edges = {}
    if G.is_multigraph():
        for u, v, key, data in G.edges(keys=True, data=True):
            available_edges.setdefault((u, v), []).append({
                "key": key,
                "priority": data.get("priority", 4),
                "length": float(data.get("length", 100.0)) / 1000.0, # km
                "plowed": False,
                "plowed_time": None
            })
    else:
        for u, v, data in G.edges(data=True):
            available_edges.setdefault((u, v), []).append({
                "key": 0,
                "priority": data.get("priority", 4),
                "length": float(data.get("length", 100.0)) / 1000.0, # km
                "plowed": False,
                "plowed_time": None
            })

    # Sort parallel edges so that the highest priority (lowest value) is plowed first
    for uv in available_edges:
        available_edges[uv].sort(key=lambda x: (x["priority"], x["length"]))

    # Step through paths to calculate cumulative distance along each path
    # and mark parallel edges as plowed.
    vehicle_steps = []
    for path in paths:
        steps = []
        curr_dist = 0.0
        if path:
            steps.append((path[0], 0.0))
            for i in range(len(path) - 1):
                u, v = path[i], path[i+1]
                length = 0.1
                # Find length of edge
                if (u, v) in available_edges:
                    # If there's an unplowed edge, use its length, otherwise use minimum length of parallel edges
                    unplowed = [e for e in available_edges[(u, v)] if not e["plowed"]]
                    if unplowed:
                        length = unplowed[0]["length"]
                    else:
                        length = min(e["length"] for e in available_edges[(u, v)])
                elif (v, u) in available_edges:
                    unplowed = [e for e in available_edges[(v, u)] if not e["plowed"]]
                    if unplowed:
                        length = unplowed[0]["length"]
                    else:
                        length = min(e["length"] for e in available_edges[(v, u)])
                
                curr_dist += length
                steps.append((v, curr_dist))
        vehicle_steps.append(steps)

    # Now simulate the plowing: traverse steps and assign plow times to edges
    for k, steps in enumerate(vehicle_steps):
        for i in range(len(steps) - 1):
            u, _ = steps[i]
            v, dist = steps[i+1]
            time_hr = dist / 10.0 # 10 km/h plow speed

            # Try to plow an unplowed directed edge
            if (u, v) in available_edges:
                unplowed = [e for e in available_edges[(u, v)] if not e["plowed"]]
                if unplowed:
                    unplowed[0]["plowed"] = True
                    unplowed[0]["plowed_time"] = time_hr
                    continue
            
            # Undirected fallback: try to plow an unplowed reverse edge
            if (v, u) in available_edges:
                unplowed = [e for e in available_edges[(v, u)] if not e["plowed"]]
                if unplowed:
                    unplowed[0]["plowed"] = True
                    unplowed[0]["plowed_time"] = time_hr

    # Calculate metrics
    vehicle_dists = [steps[-1][1] for steps in vehicle_steps if steps]
    total_distance_km = sum(vehicle_dists)
    makespan_hours = max((d / 10.0 for d in vehicle_dists), default=0.0)
    fleet_result = cost_fleet(vehicle_dists)

    # Calculate total plowed distance
    total_plowed_km = 0.0
    for uv, edges in available_edges.items():
        for e in edges:
            if e["plowed"]:
                total_plowed_km += e["length"]

    total_deadhead_km = max(0.0, total_distance_km - total_plowed_km)
    deadhead_ratio_pct = (total_deadhead_km / total_distance_km * 100.0) if total_distance_km > 0 else 0.0

    # Clearance times for priority layers
    p1_times = []
    p2_times = []
    p3_times = []

    for uv, edges in available_edges.items():
        for e in edges:
            p = e["priority"]
            t = e["plowed_time"]
            if t is not None:
                if p == 1:
                    p1_times.append(t)
                elif p == 2:
                    p2_times.append(t)
                else:
                    p3_times.append(t)

    clearance_p1 = max(p1_times) if p1_times else 0.0
    clearance_p2 = max(p2_times) if p2_times else 0.0
    clearance_p3 = max(p3_times) if p3_times else 0.0

    return {
        "fleet_total_cost": fleet_result["fleet_total_cost"],
        "fleet_total_distance_km": total_distance_km,
        "fleet_makespan_hours": makespan_hours,
        "deadhead_ratio_pct": deadhead_ratio_pct,
        "clearance_p1_hours": clearance_p1,
        "clearance_p2_hours": clearance_p2,
        "clearance_p3_hours": clearance_p3,
    }


def run_suite(graph_path: str,
              areas: list,
              num_plows_list: list,
              scenarios: list,
              algorithms: dict,
              show_paths: bool = False,
              plot: bool = False,
              export_paths: bool = False,
              export_gif: bool = False,
              out_dir: str = "results") -> None:

    print("=" * 70)
    print("SNOWPLOW OPTIMIZATION — UNIFIED TEST SUITE")
    print("=" * 70)

    all_results = []

    for area in areas:
        print(f"\n{'='*70}")
        print(f"Area: {area.upper()}")
        print(f"{'='*70}")

        for scenario in scenarios:
            print(f"\n  Scenario: {SCENARIO_LABELS.get(scenario, scenario)}")

            try:
                G = load_area(graph_path, area, scenario)
                print(f"  Graph: {len(G.nodes())} nodes, {len(G.edges())} edges")
            except Exception as e:
                print(f"  ERROR loading graph: {e}")
                continue

            if len(G.nodes()) == 0:
                print("  WARNING: empty subgraph, skipping")
                continue

            depot = pick_depot(G)
            print(f"  Depot: {depot}")

            scenario_results = []
            for num_plows in num_plows_list:
                print(f"\n  --- {num_plows} snowplow(s) ---")
                algo_results = []

                for algo_name, algo_fn in algorithms.items():
                    print(f"    Running {algo_name}...")
                    t0 = time.time()
                    try:
                        # Always enable show_paths internally so we can analyze paths
                        result = algo_fn(G, depot, num_plows, show_paths=True)
                        elapsed = time.time() - t0

                        metrics = analyze_simulation_paths(G, result.get("paths", []))
                        result.update(metrics)

                        result["borough"] = area
                        result["scenario"] = scenario
                        result["elapsed_s"] = elapsed
                        result["algorithm"] = algo_name
                        result["num_vehicles"] = num_plows
                        
                        # Clean up paths if they weren't explicitly requested
                        if not show_paths:
                            result.pop("paths", None)

                        algo_results.append(result)
                        scenario_results.append(result)
                        all_results.append(result)

                        print(f"      cost=${result.get('fleet_total_cost', 0):,.2f}  "
                              f"dist={result.get('fleet_total_distance_km', 0):.1f}km  "
                              f"deadhead={result.get('deadhead_ratio_pct', 0.0):.1f}%  "
                              f"makespan={result.get('fleet_makespan_hours', 0):.1f}h  "
                              f"({elapsed:.1f}s)")
                    except Exception as e:
                        print(f"      ERROR: {e}")
                        import traceback
                        traceback.print_exc()

                if algo_results:
                    print(f"\n  {scenario_summary(scenario, algo_results)}")

            if plot and scenario_results:
                plot_dir = os.path.join(ROOT, "cost_analysis")
                os.makedirs(plot_dir, exist_ok=True)
                plot_path = os.path.join(plot_dir, f"{area}_{scenario}_actual_cost_vs_fleet.png")
                plot_actual_cost_vs_fleet(scenario_results, save_path=plot_path)
                plot_algorithm_comparison(scenario_results, plot_dir)

    if export_paths and all_results:
        export_paths_csv(all_results, out_dir)

    if export_gif and all_results:
        if len(num_plows_list) != 1:
            print("GIF export requires a single --plows value; skipping GIF generation.")
        else:
            print("Exporting GIFs for requested paths...")
            for result in [r for r in all_results if r.get('paths')]:
                create_result_gif(graph_path, result, out_dir)

    print(f"\n{'='*70}")
    print("GLOBAL SUMMARY")
    print(f"{'='*70}")
    if all_results:
        print(compare_algorithms(all_results))
        if plot:
            plot_algorithm_comparison(all_results, os.path.join(ROOT, "cost_analysis"))
            plot_overall_algorithm_comparison(
                all_results,
                os.path.join(ROOT, "cost_analysis", "overall_algorithm_comparison.png")
            )

    print("\nDone.")


def main():
    parser = argparse.ArgumentParser(description="Unified snowplow test suite")
    parser.add_argument("--graph", default="data/montreal_complete.graphml",
                        help="GraphML file path")
    parser.add_argument("--areas", nargs="+",
                        default=["outremont", "verdun", "anjou", "rdp_pat"],
                        help="Areas to test: montreal, outremont, verdun, anjou, rdp_pat, or all")
    parser.add_argument("--plows", nargs="+", default=["1", "2", "5"],
                        help="Fleet sizes to test; supports exact values and ranges like 1-5")
    parser.add_argument("--scenarios", nargs="+", default=["p1", "p2", "p3"],
                        choices=["p1", "p2", "p3"],
                        help="Priority scenarios")
    parser.add_argument("--show-paths", action="store_true",
                        help="Include route paths in output")
    parser.add_argument("--plot", action="store_true",
                        help="Generate comparison plots")
    parser.add_argument("--algo", default="all",
                        choices=["all", "greedy_uniform", "greedy_distributed", "chinese_postman", "kmeans_euler", "greedy-uniform", "greedy-distributed", "chinese-postman", "kmeans-euler"],
                        help="Run only one specific algorithm (e.g. chinese-postman)")
    parser.add_argument("--export-paths", action="store_true",
                        help="Export CSV of all requested paths")
    parser.add_argument("--export-gif", action="store_true",
                        help="Export GIF for requested k only; requires exactly one --plows value")
    parser.add_argument("--out-dir", default="results",
                        help="Output directory for CSV/GIF results")

    args = parser.parse_args()

    try:
        plow_list = parse_plows(args.plows)
        areas = normalize_areas(args.areas)
        selected_algorithms = select_algorithms(args.algo)
    except ValueError as exc:
        parser.error(str(exc))

    graph_path = args.graph
    if not os.path.isabs(graph_path):
        graph_path = os.path.join(ROOT, graph_path)

    run_suite(
        graph_path=graph_path,
        areas=areas,
        num_plows_list=plow_list,
        scenarios=args.scenarios,
        algorithms=selected_algorithms,
        show_paths=args.show_paths or args.export_paths or args.export_gif,
        plot=args.plot,
        export_paths=args.export_paths,
        export_gif=args.export_gif,
        out_dir=args.out_dir,
    )


if __name__ == "__main__":
    main()
