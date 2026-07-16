"""The course's cost model, on cases worked out by hand."""

import pytest

from snowroute.cost import cost_fleet, cost_snowplow, cost_time


def test_a_short_shift_pays_the_day_and_normal_hours() -> None:
    # 5 hours: $500 for the day + 5 x $1.10
    assert cost_time(5) == pytest.approx(505.5)


def test_overtime_starts_after_eight_hours() -> None:
    # 10 hours: $500 + 8 x $1.10 + 2 x $1.30
    assert cost_time(10) == pytest.approx(500 + 8.8 + 2.6)


def test_each_full_day_costs_the_daily_coefficient() -> None:
    # 30 hours: one full day (529.6) + 6 hours of a second day (500 + 6 x 1.1)
    assert cost_time(30) == pytest.approx(529.6 + 506.6)


def test_a_plow_pays_distance_and_time() -> None:
    # 60 km at 10 km/h = 6 h: 60 x 1.1 + 500 + 6 x 1.1
    c = cost_snowplow(60)
    assert c["time_hours"] == pytest.approx(6)
    assert c["total"] == pytest.approx(66 + 506.6)


def test_fleet_cost_adds_plows_and_makespan_is_the_slowest() -> None:
    fleet = cost_fleet([60, 30])
    assert fleet["fleet_total_cost"] == pytest.approx(cost_snowplow(60)["total"] + cost_snowplow(30)["total"])
    assert fleet["fleet_makespan_hours"] == pytest.approx(6)
