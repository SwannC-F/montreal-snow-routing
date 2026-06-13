"""
Cost model for snowplow operations.

Snowplow k cost:
  C_k = C_dist(D_k) + C_temps(T_k)

where:
  C_dist(D_k) = 1.1 * D_k                         [$/km]

  C_temps(T_k) = 529.6 * floor(T_k/24)
               + 500 + (T_k mod 24) * 1.1          if 0 < T_k mod 24 <= 8
               + 508.8 + (T_k mod 24) * 1.3        if T_k mod 24 > 8
               + 0                                  if T_k mod 24 == 0

  Speed = 10 km/h  →  T_k = D_k / 10

Units:
  D_k  in km
  T_k  in hours
"""

import math
from typing import List, Dict


SPEED_KMH = 10.0          # average snowplow speed
COST_PER_KM = 1.1         # $/km
DAILY_FIXED = 500.0       # $ per day
HOURLY_NORMAL = 1.1       # $/h for first 8 h of a day
HOURLY_OVERTIME = 1.3     # $/h beyond 8 h of a day
DAILY_COEFF = 529.6       # = DAILY_FIXED + 8*HOURLY_NORMAL + 16*HOURLY_OVERTIME


def cost_distance(distance_km: float) -> float:
    """Distance cost for one snowplow."""
    return COST_PER_KM * distance_km


def cost_time(time_hours: float) -> float:
    """
    Time cost for one snowplow given total operating hours.

    C_temps(T) = 529.6 * floor(T/24)
               + { 500 + (T mod 24)*1.1   if 0 < T mod 24 <= 8
               + { 508.8 + (T mod 24)*1.3 if T mod 24 > 8
               + { 0                       if T mod 24 == 0
    """
    full_days = math.floor(time_hours / 24)
    remainder = time_hours % 24

    base = DAILY_COEFF * full_days

    if 0 < remainder <= 8:
        base += DAILY_FIXED + remainder * HOURLY_NORMAL
    elif remainder > 8:
        base += DAILY_FIXED + 8 * HOURLY_NORMAL + (remainder - 8) * HOURLY_OVERTIME
    # else remainder == 0: nothing extra

    return base


def cost_snowplow(distance_km: float, time_hours: float = None) -> Dict[str, float]:
    """
    Total cost for one snowplow.

    Parameters
    ----------
    distance_km  : total distance travelled (km)
    time_hours   : total operating time (h). If None, derived from distance at 10 km/h.

    Returns
    -------
    dict with keys: distance_km, time_hours, cost_dist, cost_time, total
    """
    if time_hours is None:
        time_hours = distance_km / SPEED_KMH

    c_dist = cost_distance(distance_km)
    c_time = cost_time(time_hours)

    return {
        "distance_km": distance_km,
        "time_hours": time_hours,
        "cost_dist": c_dist,
        "cost_time": c_time,
        "total": c_dist + c_time,
    }


def cost_fleet(snowplow_distances: List[float],
               snowplow_times: List[float] = None) -> Dict:
    """
    Total cost for a fleet of snowplows.

    Parameters
    ----------
    snowplow_distances : list of distances (km) per snowplow
    snowplow_times     : optional list of times (h) per snowplow

    Returns
    -------
    dict with per-vehicle breakdown and fleet totals.
    """
    if snowplow_times is None:
        snowplow_times = [d / SPEED_KMH for d in snowplow_distances]

    vehicles = []
    for dist, t in zip(snowplow_distances, snowplow_times):
        vehicles.append(cost_snowplow(dist, t))

    total_cost = sum(v["total"] for v in vehicles)
    total_dist = sum(v["distance_km"] for v in vehicles)
    total_time = max(v["time_hours"] for v in vehicles)  # makespan

    return {
        "vehicles": vehicles,
        "fleet_total_cost": total_cost,
        "fleet_total_distance_km": total_dist,
        "fleet_makespan_hours": total_time,
        "num_vehicles": len(vehicles),
    }


def summarize_fleet(result: Dict) -> str:
    """Pretty-print fleet cost summary."""
    lines = [
        f"Fleet summary ({result['num_vehicles']} snowplows)",
        f"  Total cost       : ${result['fleet_total_cost']:,.2f}",
        f"  Total distance   : {result['fleet_total_distance_km']:,.1f} km",
        f"  Makespan         : {result['fleet_makespan_hours']:.1f} h",
        "",
        "Per-vehicle breakdown:",
    ]
    for i, v in enumerate(result["vehicles"]):
        lines.append(
            f"  Snowplow {i+1:02d}: "
            f"{v['distance_km']:.1f} km, "
            f"{v['time_hours']:.1f} h → "
            f"dist=${v['cost_dist']:.2f}, "
            f"time=${v['cost_time']:.2f}, "
            f"total=${v['total']:.2f}"
        )
    return "\n".join(lines)
