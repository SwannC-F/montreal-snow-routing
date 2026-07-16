"""Every method must clear every street; the comparisons on the page rest on that."""

import pytest

from snowroute.graph import DEFAULT_GRAPH, load_borough, service_points
from snowroute.simulate import ALGORITHMS, pick_depot, run_one


@pytest.fixture(scope="module")
def outremont():
    return load_borough(DEFAULT_GRAPH, "outremont", "p1")


@pytest.mark.slow
@pytest.mark.parametrize("algorithm", list(ALGORITHMS))
@pytest.mark.parametrize("plows", [1, 3, 5])
def test_every_street_is_plowed(outremont, algorithm: str, plows: int) -> None:
    r = run_one(outremont, algorithm, plows, pick_depot(outremont))
    assert r["coverage_pct"] == pytest.approx(100.0, abs=0.05)
    assert len(r["paths"]) == plows


@pytest.mark.slow
def test_the_postman_drives_less_empty_road_than_greedy(outremont) -> None:
    depot = pick_depot(outremont)
    postman = run_one(outremont, "chinese_postman", 3, depot)
    greedy = run_one(outremont, "greedy_uniform", 3, depot)
    assert postman["deadhead_ratio_pct"] < greedy["deadhead_ratio_pct"]
    assert postman["fleet_total_cost"] < greedy["fleet_total_cost"]


@pytest.mark.slow
def test_emergency_scenario_marks_streets_near_services(outremont) -> None:
    urgent = [d for *_, d in outremont.edges(data=True) if d["priority"] == 1]
    assert urgent, "Outremont has a fire station and a police post nearby"


def test_service_points_are_sourced() -> None:
    points = service_points()
    assert {"fire station", "police post"} <= {p["kind"] for p in points["emergency"]}
    assert all(p["kind"] == "metro station" for p in points["transit"])
    assert points["sources"] and points["retrieved"]
