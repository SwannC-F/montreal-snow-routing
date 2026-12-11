"""Every method must clear every street; the comparisons on the page rest on that."""

import pytest

from snowroute.graph import boroughs, load_borough, service_points
from snowroute.simulate import ALGORITHMS, pick_depot, run_one


@pytest.fixture(scope="module")
def outremont():
    return load_borough("outremont", "p1")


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


def test_all_nineteen_boroughs_are_known() -> None:
    known = boroughs()
    assert len(known) == 19
    assert {"outremont", "verdun", "anjou", "rdp_pat"} <= set(known)


@pytest.mark.slow
def test_a_borough_keeps_only_its_own_streets() -> None:
    G = load_borough("le_plateau_mont_royal", "p2")
    slug_index = 6  # position of Le Plateau-Mont-Royal in the sorted list of boroughs
    assert {d["borough"] for _, d in G.nodes(data=True)} == {slug_index}
    assert G.graph["dropped_km"] < 0.05 * sum(d["length"] for *_, d in G.edges(data=True)) / 1000


@pytest.mark.slow
def test_each_plows_kilometres_add_up_to_the_fleet_figures(outremont) -> None:
    """The page recomputes cost and time from each plow's kilometres: they must be the replayed ones."""
    from snowroute.cost import cost_fleet

    for algorithm in ALGORITHMS:
        r = run_one(outremont, algorithm, 3, pick_depot(outremont))
        assert sum(r["plow_km"]) == pytest.approx(r["fleet_total_distance_km"])
        assert cost_fleet(r["plow_km"])["fleet_total_cost"] == pytest.approx(r["fleet_total_cost"])


@pytest.mark.slow
def test_ile_des_soeurs_stays_in_verdun() -> None:
    """The island reaches the rest of Verdun only by bridges outside the boundary: it is joined, not dropped."""
    G = load_borough("verdun", "p2")
    km = sum(d["length"] for *_, d in G.edges(data=True)) / 1000
    assert km > 150
    assert G.graph["dropped_km"] < 1
    assert 0 < G.graph["joined_km"] < 3


def test_the_city_summaries_cover_every_borough_and_match_the_borough_files() -> None:
    """The whole-city view adds up these summaries: they must hold every borough, and the same runs."""
    import gzip
    import json
    from pathlib import Path

    data = Path(__file__).resolve().parents[1] / "site" / "data"
    for scenario in ("p1", "p2", "p3"):
        city = json.loads((data / f"city_{scenario}.json").read_text())["boroughs"]
        assert set(city) == set(boroughs())
        with gzip.open(data / f"verdun_{scenario}.json.gz", "rt") as f:
            verdun = json.load(f)
        for algorithm, by_k in verdun["runs"].items():
            for k, run in by_k.items():
                summary = city["verdun"]["runs"][algorithm][k]
                assert summary["plow_km"] == run["plow_km"]
                assert summary["coverage_pct"] == run["coverage_pct"]
