"""
Detour calculation: how far must a rider travel to reach the nearest legal
U-turn and come back, versus the wrong-side shortcut?

Uses the free OSRM routing server on OpenStreetMap data. If it can't be
reached, falls back to a straight-line estimate (clearly labelled).
"""
import math

import httpx

from ..config import OSRM_URL


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def osrm_distance_m(lat1, lon1, lat2, lon2, timeout: float = 8.0) -> float | None:
    url = f"{OSRM_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
    try:
        r = httpx.get(url, params={"overview": "false"}, timeout=timeout,
                      headers={"User-Agent": "SahiDisha road-safety PoC"})
        r.raise_for_status()
        data = r.json()
        if data.get("code") == "Ok" and data.get("routes"):
            return float(data["routes"][0]["distance"])
    except Exception:
        return None
    return None


def legal_detour(cam_lat, cam_lon, uturn_lat, uturn_lon) -> dict | None:
    """Distance for the legal route: camera spot -> U-turn -> back to camera spot."""
    if None in (cam_lat, cam_lon, uturn_lat, uturn_lon):
        return None
    there = osrm_distance_m(cam_lat, cam_lon, uturn_lat, uturn_lon)
    back = osrm_distance_m(uturn_lat, uturn_lon, cam_lat, cam_lon)
    if there is not None and back is not None:
        return {"meters": round(there + back), "source": "OSRM road network (OpenStreetMap)"}
    straight = haversine_m(cam_lat, cam_lon, uturn_lat, uturn_lon)
    # 1.25 = typical ratio of road distance to straight-line distance in cities
    return {"meters": round(2 * straight * 1.25), "source": "straight-line estimate (routing server unreachable)"}
