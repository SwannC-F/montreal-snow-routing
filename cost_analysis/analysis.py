"""
Cost & Time Analysis
====================
Analyse results across algorithms, scenarios, and fleet sizes.
Produces summary tables and plots.
"""

import math
from typing import Dict, List, Optional
import sys
import os

# Add parent to path so imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cost_analysis.cost_model import cost_fleet, cost_snowplow, SPEED_KMH


# ---------------------------------------------------------------------------
# Analysis functions
# ---------------------------------------------------------------------------

def analyse_fleet_size_impact(
    total_distance_km: float,
    fleet_sizes: List[int],
    algorithm_name: str = "theoretical",
) -> List[Dict]:
    """
    Simulate cost as a function of fleet size for a fixed total distance.
    Assumes distance splits roughly evenly across plows.

    Returns list of dicts per fleet size.
    """
    results = []
    for k in fleet_sizes:
        dist_per_plow = total_distance_km / k
        distances = [dist_per_plow] * k
        fr = cost_fleet(distances)
        results.append({
            "algorithm": algorithm_name,
            "num_plows": k,
            "total_cost": fr["fleet_total_cost"],
            "makespan_hours": fr["fleet_makespan_hours"],
            "cost_per_km": fr["fleet_total_cost"] / total_distance_km if total_distance_km > 0 else 0,
        })
    return results


def compare_algorithms(results: List[Dict]) -> str:
    """
    Pretty-print a full comparison table of algorithm results.

    Parameters
    ----------
    results : list of result dicts from algorithm run() functions
    """
    header = f"{'Algorithm':<20} {'Plows':>5} {'Cost ($)':>10} {'Dist (km)':>10} {'Deadhead %':>11} {'Makespan (h)':>13} {'P1 Clear (h)':>13} {'P2 Clear (h)':>13} {'P3 Clear (h)':>13}"
    separator = "-" * len(header)
    lines = [header, separator]

    for r in results:
        lines.append(
            f"{r.get('algorithm','?'):<20} "
            f"{r.get('num_vehicles', 0):>5} "
            f"{r.get('fleet_total_cost', 0):>10,.2f} "
            f"{r.get('fleet_total_distance_km', 0):>10,.1f} "
            f"{r.get('deadhead_ratio_pct', 0.0):>10.1f}% "
            f"{r.get('fleet_makespan_hours', 0):>13.1f} "
            f"{r.get('clearance_p1_hours', 0.0):>13.1f} "
            f"{r.get('clearance_p2_hours', 0.0):>13.1f} "
            f"{r.get('clearance_p3_hours', 0.0):>13.1f}"
        )

    return "\n".join(lines)


def compare_algorithms_slim(results: List[Dict]) -> str:
    """
    Pretty-print a slim comparison table containing only the columns requested for scenario summaries.
    """
    header = f"{'Algorithm':<20} {'Plows':>5} {'Cost ($)':>10} {'Dist (km)':>10} {'Makespan (h)':>13}"
    separator = "-" * len(header)
    lines = [header, separator]

    for r in results:
        lines.append(
            f"{r.get('algorithm','?'):<20} "
            f"{r.get('num_vehicles', 0):>5} "
            f"{r.get('fleet_total_cost', 0):>10,.2f} "
            f"{r.get('fleet_total_distance_km', 0):>10,.1f} "
            f"{r.get('fleet_makespan_hours', 0):>13.1f}"
        )

    return "\n".join(lines)


def scenario_summary(scenario: str, algorithm_results: List[Dict]) -> str:
    """
    Summarise results for a given priority scenario across algorithms.
    """
    lines = [
        f"=== Scenario {scenario.upper()} ===",
        "",
        compare_algorithms_slim(algorithm_results),
        "",
    ]

    if algorithm_results:
        best = min(algorithm_results, key=lambda r: r.get("fleet_total_cost", float("inf")))
        fastest = min(algorithm_results, key=lambda r: r.get("fleet_makespan_hours", float("inf")))
        lines += [
            f"  Best cost    : {best['algorithm']} → ${best.get('fleet_total_cost',0):,.2f}",
            f"  Fastest      : {fastest['algorithm']} → {fastest.get('fleet_makespan_hours',0):.1f} h",
        ]

    return "\n".join(lines)


def plot_cost_vs_fleet(total_distance_km: float,
                       max_plows: int = 20,
                       save_path: Optional[str] = None) -> None:
    """
    Plot total cost and makespan as a function of fleet size.
    Requires matplotlib.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed. Skipping plot.")
        return

    fleet_sizes = list(range(1, max_plows + 1))
    data = analyse_fleet_size_impact(total_distance_km, fleet_sizes)

    costs = [d["total_cost"] for d in data]
    makespans = [d["makespan_hours"] for d in data]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    ax1.plot(fleet_sizes, costs, marker="o", color="#2196F3")
    ax1.set_xlabel("Number of snowplows")
    ax1.set_ylabel("Total cost ($)")
    ax1.set_title("Total cost vs fleet size")
    ax1.grid(True, alpha=0.3)

    ax2.plot(fleet_sizes, makespans, marker="o", color="#4CAF50")
    ax2.set_xlabel("Number of snowplows")
    ax2.set_ylabel("Makespan (hours)")
    ax2.set_title("Makespan vs fleet size")
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"Plot saved to {save_path}")
    else:
        plt.show()
    plt.close()


def plot_actual_cost_vs_fleet(results: List[Dict], save_path: Optional[str] = None) -> None:
    """
    Plot actual algorithm results: cost and makespan by fleet size for each algorithm.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed. Skipping actual result plot.")
        return

    if not results:
        print("No results available to plot.")
        return

    algo_styles = {
        "greedy_uniform": {"color": "#2196F3", "marker": "o", "label": "Greedy Uniform"},
        "greedy_distributed": {"color": "#FF9800", "marker": "s", "label": "Greedy Distributed"},
        "chinese_postman": {"color": "#4CAF50", "marker": "^", "label": "Chinese Postman"},
        "kmeans_euler": {"color": "#9C27B0", "marker": "D", "label": "K-Means Euler"},
    }

    algo_groups = {}
    for r in results:
        algo_groups.setdefault(r.get("algorithm", "unknown"), []).append(r)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    for algo_name, algo_data in algo_groups.items():
        algo_data = sorted(algo_data, key=lambda x: x.get("num_vehicles", 1))
        plows = [r.get("num_vehicles", 0) for r in algo_data]
        costs = [r.get("fleet_total_cost", 0.0) for r in algo_data]
        makespans = [r.get("fleet_makespan_hours", 0.0) for r in algo_data]
        style = algo_styles.get(algo_name, {"color": "#757575", "marker": "x", "label": algo_name})

        ax1.plot(plows, costs, marker=style["marker"], color=style["color"], linewidth=2, label=style["label"])
        ax2.plot(plows, makespans, marker=style["marker"], color=style["color"], linewidth=2, label=style["label"])

    ax1.set_xlabel("Number of snowplows")
    ax1.set_ylabel("Total cost ($)")
    ax1.set_title("Actual total cost vs fleet size")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=9)

    ax2.set_xlabel("Number of snowplows")
    ax2.set_ylabel("Makespan (hours)")
    ax2.set_title("Actual makespan vs fleet size")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=9)

    plt.tight_layout()
    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"Actual results plot saved to {save_path}")
    else:
        plt.show()
    plt.close()


def plot_overall_algorithm_comparison(results: List[Dict], save_path: Optional[str] = None) -> None:
    """
    Plot a single combined cost vs makespan comparison for all algorithms.
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed. Skipping overall algorithm summary plot.")
        return

    if not results:
        print("No results available to plot.")
        return

    algo_styles = {
        "greedy_uniform": {"color": "#2196F3", "marker": "o", "label": "Greedy Uniform"},
        "greedy_distributed": {"color": "#FF9800", "marker": "s", "label": "Greedy Distributed"},
        "chinese_postman": {"color": "#4CAF50", "marker": "^", "label": "Chinese Postman"},
        "kmeans_euler": {"color": "#9C27B0", "marker": "D", "label": "K-Means Euler"},
    }

    groups = {}
    for r in results:
        groups.setdefault(r.get("algorithm", "unknown"), []).append(r)

    plt.figure(figsize=(10, 7))
    for algo_name, algo_data in groups.items():
        algo_data = sorted(algo_data, key=lambda x: (x.get("num_vehicles", 0), x.get("borough", ""), x.get("scenario", "")))
        costs = [r.get("fleet_total_cost", 0.0) for r in algo_data]
        makespans = [r.get("fleet_makespan_hours", 0.0) for r in algo_data]
        style = algo_styles.get(algo_name, {"color": "#757575", "marker": "x", "label": algo_name})

        plt.plot(costs, makespans, linestyle="-", linewidth=2, marker=style["marker"],
                 color=style["color"], label=style["label"])

    plt.xlabel("Total Cost ($)", fontsize=12)
    plt.ylabel("Makespan (hours)", fontsize=12)
    plt.title("Overall cost vs makespan comparison for all algorithms", fontsize=14, weight='bold')
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(fontsize=10, loc="best")
    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"Overall algorithm comparison plot saved to {save_path}")
    else:
        plt.show()
    plt.close()


def compute_priority_coverage_rate(G, path: List, priority: int) -> float:
    """
    Compute the fraction of priority-{priority} edges covered by a path.
    """
    total = sum(1 for u, v, d in G.edges(data=True) if d.get("priority", 4) == priority)
    if total == 0:
        return 1.0

    covered = set()
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        if G.has_edge(u, v):
            d = G[u][v] if not G.is_multigraph() else next(iter(G[u][v].values()))
            if d.get("priority", 4) == priority:
                covered.add((u, v))

    return len(covered) / total


def plot_algorithm_comparison(results: List[Dict], save_dir: str) -> None:
    """
    Generate a 2D cost-benefit plot comparing all algorithms under various fleet sizes.
    X-axis: fleet_total_cost ($)
    Y-axis: fleet_makespan_hours (hours)
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed. Skipping algorithm comparison plot.")
        return

    # Group by (borough, scenario)
    groups = {}
    for r in results:
        key = (r.get("borough", "unknown"), r.get("scenario", "unknown"))
        groups.setdefault(key, []).append(r)

    # Distinct markers and colors for algorithms
    algo_styles = {
        "greedy_uniform": {"color": "#2196F3", "marker": "o", "label": "Greedy Uniform"},
        "greedy_distributed": {"color": "#FF9800", "marker": "s", "label": "Greedy Distributed"},
        "chinese_postman": {"color": "#4CAF50", "marker": "^", "label": "Chinese Postman"},
        "kmeans_euler": {"color": "#9C27B0", "marker": "D", "label": "K-Means Euler"}
    }

    for (borough, scenario), group_results in groups.items():
        plt.figure(figsize=(10, 7))
        
        # Group by algorithm
        algo_groups = {}
        for r in group_results:
            algo_groups.setdefault(r.get("algorithm", "unknown"), []).append(r)

        for algo_name, algo_data in algo_groups.items():
            # Sort by num_vehicles to draw a sequential line
            algo_data = sorted(algo_data, key=lambda x: x.get("num_vehicles", 1))
            costs = [r.get("fleet_total_cost", 0.0) for r in algo_data]
            makespans = [r.get("fleet_makespan_hours", 0.0) for r in algo_data]
            num_vehicles = [r.get("num_vehicles", 1) for r in algo_data]

            style = algo_styles.get(algo_name, {"color": "#757575", "marker": "x", "label": algo_name})
            
            plt.plot(costs, makespans, linestyle="-", linewidth=2, 
                     color=style["color"], marker=style["marker"], 
                     markersize=8, label=style["label"])

            # Annotate each point with K (number of plows)
            for x, y, k in zip(costs, makespans, num_vehicles):
                plt.annotate(f"K={k}", (x, y), textcoords="offset points", 
                             xytext=(5,5), ha='left', fontsize=9, 
                             weight='bold', color=style["color"])

        plt.xlabel("Total Cost ($)", fontsize=12, labelpad=10)
        plt.ylabel("Makespan (hours)", fontsize=12, labelpad=10)
        plt.title(f"Cost vs. Makespan Trade-off - {borough.upper()} ({scenario.upper()})", 
                  fontsize=14, weight='bold', pad=15)
        plt.grid(True, linestyle="--", alpha=0.5)
        plt.legend(fontsize=10, loc="best")
        plt.tight_layout()

        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, f"{borough}_{scenario}_comparison_2d.png")
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"Comparison plot saved to {save_path}")
        plt.close()
