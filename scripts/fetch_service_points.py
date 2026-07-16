"""Rebuild data/service_points.json from Montreal's and the STM's open data.

    python scripts/fetch_service_points.py

Emergency services: fire stations (Casernes de pompiers) and neighbourhood police posts
(Postes de quartier du SPVM), both from donnees.montreal.ca. Transit: metro stations from the
STM's GTFS feed. Scenario P1 raises the priority of streets near the first, P3 near the second.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

CKAN = "https://donnees.montreal.ca/api/3/action/package_show?id="
GTFS = "https://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip"
OUT = Path(__file__).resolve().parents[1] / "data" / "service_points.json"
UA = {"User-Agent": "Mozilla/5.0 montreal-snow-routing"}


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
        return bytes(r.read())


def _csv_resource(package: str) -> list[dict[str, str]]:
    meta = json.loads(_get(CKAN + package))
    url = next(r["url"] for r in meta["result"]["resources"] if r["format"] == "CSV")
    return list(csv.DictReader(io.StringIO(_get(url).decode("utf-8-sig"))))


def main() -> None:
    emergency = [
        {
            "kind": "fire station",
            "name": f"Caserne {r['CASERNE']}",
            "lat": float(r["LATITUDE"]),
            "lon": float(r["LONGITUDE"]),
        }
        for r in _csv_resource("casernes-pompiers")
        if r.get("LATITUDE") and not r.get("DATE_FIN")
    ]
    emergency += [
        {
            "kind": "police post",
            "name": r["DESC_LIEU"].title(),
            "lat": float(r["LATITUDE"]),
            "lon": float(r["LONGITUDE"]),
        }
        for r in _csv_resource("carte-postes-quartier")
        if r.get("LATITUDE")
    ]
    with zipfile.ZipFile(io.BytesIO(_get(GTFS))) as z:
        stops = csv.DictReader(io.StringIO(z.read("stops.txt").decode("utf-8-sig")))
        transit = [
            {
                "kind": "metro station",
                "name": s["stop_name"].title(),
                "lat": float(s["stop_lat"]),
                "lon": float(s["stop_lon"]),
            }
            for s in stops
            if s.get("location_type") == "1"
        ]
    data = {
        "retrieved": date.today().isoformat(),
        "sources": {
            "fire stations": "donnees.montreal.ca, Casernes de pompiers sur l'île de Montréal",
            "police posts": "donnees.montreal.ca, Postes de police de quartier sur l'île de Montréal",
            "metro stations": "STM GTFS feed (stops.txt, location_type = 1)",
        },
        "emergency": emergency,
        "transit": transit,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}: {len(emergency)} emergency services, {len(transit)} metro stations")


if __name__ == "__main__":
    main()
