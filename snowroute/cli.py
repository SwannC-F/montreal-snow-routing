"""Compare the routing methods on a borough from the command line.

snowroute --borough verdun --scenario p2 --plows 1-4
"""

from __future__ import annotations

import argparse

from snowroute.graph import BOROUGH_BBOX, DEFAULT_GRAPH, load_borough
from snowroute.simulate import ALGORITHMS, SCENARIOS, pick_depot, run_one


def _plows(text: str) -> list[int]:
    out: set[int] = set()
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        out.update(range(int(lo), int(hi or lo) + 1))
    if not out or min(out) < 1:
        raise argparse.ArgumentTypeError("plows must be positive, e.g. 3 or 1-4 or 2,4")
    return sorted(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--borough", choices=sorted(BOROUGH_BBOX), default="verdun")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="p2")
    parser.add_argument("--plows", type=_plows, default=[1, 2, 3, 4])
    parser.add_argument("--algorithms", nargs="+", choices=sorted(ALGORITHMS), default=list(ALGORITHMS))
    parser.add_argument("--graph", default=str(DEFAULT_GRAPH))
    args = parser.parse_args(argv)

    G = load_borough(args.graph, args.borough, args.scenario)
    depot = pick_depot(G)
    km = sum(float(d["length"]) for *_, d in G.edges(data=True)) / 1000
    scenario = SCENARIOS[args.scenario].lower()
    print(f"{args.borough}, {scenario}: {G.number_of_nodes()} intersections, {km:.0f} km of streets")
    print(f"{'method':<20}{'plows':>6}{'cost':>11}{'clear (h)':>11}{'driven km':>11}{'deadhead':>10}{'covered':>9}")
    for k in args.plows:
        for algorithm in args.algorithms:
            r = run_one(G, algorithm, k, depot)
            print(
                f"{algorithm:<20}{k:>6}{r['fleet_total_cost']:>11,.0f}{r['fleet_makespan_hours']:>11.1f}"
                f"{r['fleet_total_distance_km']:>11.0f}{r['deadhead_ratio_pct']:>9.0f}%{r['coverage_pct']:>8.0f}%"
            )


if __name__ == "__main__":
    main()
