"""Run an algorithm on a borough and measure what the fleet actually did.

The algorithms return one node path per plow. `simulate` replays those paths at the plows'
speed, marks each street segment as plowed the first time a plow drives it, and derives the
cost, the share of distance driven without plowing (deadhead), the share of the network
covered and the time at which each priority level is fully clear.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from typing import Any

from snowroute.algorithms.chinese_postman import run as run_chinese_postman
from snowroute.algorithms.greedy_distributed import run as run_greedy_distributed
from snowroute.algorithms.greedy_uniform import run as run_greedy_uniform
from snowroute.algorithms.kmeans_euler import run as run_kmeans_euler
from snowroute.cost import SPEED_KMH, cost_fleet

ALGORITHMS: dict[str, Callable[..., dict[str, Any]]] = {
    "greedy_uniform": run_greedy_uniform,
    "greedy_distributed": run_greedy_distributed,
    "chinese_postman": run_chinese_postman,
    "kmeans_euler": run_kmeans_euler,
}

SCENARIOS = {
    "p1": "Emergency services first",
    "p2": "Major roads first",
    "p3": "Public transit first",
}


def pick_depot(G):
    """Pick the node closest to the graph centroid as depot."""
    xs = [float(d.get("x", 0)) for n, d in G.nodes(data=True)]
    ys = [float(d.get("y", 0)) for n, d in G.nodes(data=True)]
    if not xs:
        return list(G.nodes())[0]
    cx, cy = statistics.mean(xs), statistics.mean(ys)
    return min(
        G.nodes(), key=lambda n: (float(G.nodes[n].get("x", 0)) - cx) ** 2 + (float(G.nodes[n].get("y", 0)) - cy) ** 2
    )


def simulate(G, paths: list) -> dict:
    """
    Perform a post-hoc analysis of the vehicle paths to compute:
      - total_distance_km
      - total_plowed_km
      - total_deadhead_km
      - deadhead_ratio_pct
      - clearance_times_hr (P1, P2, P3/P4)
      - makespan
    """
    # Map (u, v) -> list of edges with their key, priority, length, and plowed state
    # This allows tracking coverage of individual parallel edges in MultiGraphs.
    available_edges = {}
    if G.is_multigraph():
        for u, v, key, data in G.edges(keys=True, data=True):
            available_edges.setdefault((u, v), []).append(
                {
                    "key": key,
                    "priority": data.get("priority", 4),
                    "length": float(data.get("length", 100.0)) / 1000.0,  # km
                    "plowed": False,
                    "plowed_time": None,
                }
            )
    else:
        for u, v, data in G.edges(data=True):
            available_edges.setdefault((u, v), []).append(
                {
                    "key": 0,
                    "priority": data.get("priority", 4),
                    "length": float(data.get("length", 100.0)) / 1000.0,  # km
                    "plowed": False,
                    "plowed_time": None,
                }
            )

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
                u, v = path[i], path[i + 1]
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
            v, dist = steps[i + 1]
            time_hr = dist / SPEED_KMH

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
    makespan_hours = max((d / SPEED_KMH for d in vehicle_dists), default=0.0)
    fleet_result = cost_fleet(vehicle_dists)

    # Calculate total plowed distance
    total_plowed_km = 0.0
    for uv, edges in available_edges.items():
        for e in edges:
            if e["plowed"]:
                total_plowed_km += e["length"]

    network_km = sum(e["length"] for edges in available_edges.values() for e in edges)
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
        "plow_km": vehicle_dists,  # as replayed, which the cost and the makespan are computed from
        "fleet_makespan_hours": makespan_hours,
        "deadhead_ratio_pct": deadhead_ratio_pct,
        "network_km": network_km,
        "plowed_km": total_plowed_km,
        "coverage_pct": (total_plowed_km / network_km * 100.0) if network_km > 0 else 0.0,
        "clearance_p1_hours": clearance_p1,
        "clearance_p2_hours": clearance_p2,
        "clearance_p3_hours": clearance_p3,
    }


def run_one(G, algorithm: str, num_plows: int, depot=None) -> dict[str, Any]:
    """Run one algorithm with `num_plows` plows and return its paths and measured metrics."""
    depot = depot if depot is not None else pick_depot(G)
    t0 = time.perf_counter()
    result = ALGORITHMS[algorithm](G, depot, num_plows, show_paths=True)
    elapsed = time.perf_counter() - t0
    metrics = simulate(G, result.get("paths", []))
    return {
        **result,
        **metrics,
        "algorithm": algorithm,
        "num_vehicles": num_plows,
        "elapsed_s": elapsed,
    }
