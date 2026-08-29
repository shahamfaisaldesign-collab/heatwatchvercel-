"""Shared helpers for the Vercel serverless functions in api/.

Unlike the original heatwatch_server.py (a single long-lived process with
in-memory LIVE/EXCEEDANCE dicts), each Vercel function invocation is a fresh,
stateless process. So instead of caching the FortyGuard result locally, every
status check re-queries FortyGuard's own /v1/status/{activity_id} endpoint
directly -- that endpoint is already the source of truth, so no local state
is needed at all.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "public" / "data" / "concho_county_june_2026.geojson"

THRESHOLDS = {"caution": 85.0, "high": 90.0, "extreme": 100.0}
DEFAULT_EXCEEDANCE_THRESHOLD_F = 90.0


def classify(maximum: float) -> str:
    if maximum >= THRESHOLDS["extreme"]:
        return "EXTREME"
    if maximum >= THRESHOLDS["high"]:
        return "HIGH"
    if maximum >= THRESHOLDS["caution"]:
        return "MODERATE"
    return "LOW"


def celsius_to_fahrenheit(value: float) -> float:
    return value * 9 / 5 + 32


def fahrenheit_to_celsius(value: float) -> float:
    return (value - 32) * 5 / 9


def normalize_heatmap_result(result: dict[str, Any], day: str) -> dict[str, Any] | None:
    """Adapt a completed daily tcm response to the browser's HeatWatch schema."""
    map_data = result.get("map_data")
    if not isinstance(map_data, dict) or not isinstance(map_data.get("features"), list):
        return None
    features = []
    values = []
    for feature in map_data["features"]:
        properties = feature.get("properties", {})
        if not isinstance(properties, dict):
            continue
        average = properties.get("average_temperature")
        minimum = properties.get("min_temperature")
        maximum = properties.get("max_temperature")
        if not all(isinstance(value, (int, float)) for value in (average, minimum, maximum)):
            continue
        values.append((average, minimum, maximum))
        features.append(
            {
                **feature,
                "properties": {
                    day: {
                        "mean": celsius_to_fahrenheit(average),
                        "min": celsius_to_fahrenheit(minimum),
                        "max": celsius_to_fahrenheit(maximum),
                    }
                },
            }
        )
    if not values:
        return None
    mean = sum(value[0] for value in values) / len(values)
    minimum = sum(value[1] for value in values) / len(values)
    maximum = sum(value[2] for value in values) / len(values)
    return {
        "features": features,
        "rows": [
            {
                "date": day,
                "mean": celsius_to_fahrenheit(mean),
                "min": celsius_to_fahrenheit(minimum),
                "max": celsius_to_fahrenheit(maximum),
                "level": classify(celsius_to_fahrenheit(maximum)),
            }
        ],
    }


def normalize_exceedance_result(result: dict[str, Any], threshold_f: float) -> dict[str, Any] | None:
    """Adapt a completed exceedance (analytic_type='exceedance') response."""
    map_data = result.get("map_data")
    stats = result.get("stats_data", {})
    if not isinstance(map_data, dict) or not isinstance(map_data.get("features"), list):
        return None
    values = [
        feature["properties"]["value"]
        for feature in map_data["features"]
        if isinstance(feature.get("properties", {}).get("value"), (int, float))
    ]
    if not values:
        return None
    return {
        "threshold_f": threshold_f,
        "units": stats.get("units", "hour"),
        "n_cells": stats.get("n_cells", len(values)),
        "min_hours": stats.get("min", min(values)),
        "mean_hours": stats.get("mean", sum(values) / len(values)),
        "max_hours": stats.get("max", max(values)),
    }


def cached_payload() -> dict[str, Any]:
    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    features = payload.get("features", [])
    dates = sorted(
        {
            key
            for feature in features
            for key in feature.get("properties", {})
            if len(key) == 10 and key[4] == "-" and key[7] == "-"
        }
    )
    rows = []
    for day in dates:
        values = [
            feature["properties"][day]
            for feature in features
            if isinstance(feature.get("properties", {}).get(day), dict)
            and isinstance(feature["properties"][day].get("max"), (int, float))
        ]
        if not values:
            continue
        average = lambda field: sum(value[field] for value in values) / len(values)
        maximum = average("max")
        rows.append(
            {
                "date": day,
                "mean": average("mean"),
                "min": average("min"),
                "max": maximum,
                "level": classify(maximum),
            }
        )
    return {
        "mode": "cached",
        "status": "completed",
        "location": "Concho County, Texas",
        "source": "Supplied FortyGuard GeoJSON",
        "features": features,
        "rows": rows,
        "thresholds_f": THRESHOLDS,
    }


def validate_request(body: dict[str, Any]) -> tuple[dict[str, Any], str, int]:
    aoi = body.get("polygon_aoi")
    if not isinstance(aoi, dict) or aoi.get("type") != "FeatureCollection":
        raise ValueError("polygon_aoi must be a GeoJSON FeatureCollection")
    if not aoi.get("features"):
        raise ValueError("polygon_aoi must contain at least one feature")
    start_date = body.get("start_date")
    if not isinstance(start_date, str):
        raise ValueError("start_date is required in YYYY-MM-DD format")
    try:
        date.fromisoformat(start_date)
    except ValueError as exc:
        raise ValueError("start_date must use YYYY-MM-DD format") from exc
    granularity = body.get("granularity", 100)
    if granularity not in (60, 80, 100):
        raise ValueError("granularity must be 60, 80, or 100 meters")
    filter_type = body.get("filter_type", 3)
    if filter_type not in (1, 2, 3, 4):
        raise ValueError("filter_type must be 1, 2, 3, or 4")
    return aoi, start_date, filter_type


def validate_exceedance_request(body: dict[str, Any]) -> tuple[dict[str, Any], str, str, float]:
    aoi = body.get("polygon_aoi")
    if not isinstance(aoi, dict) or aoi.get("type") != "FeatureCollection":
        raise ValueError("polygon_aoi must be a GeoJSON FeatureCollection")
    if not aoi.get("features"):
        raise ValueError("polygon_aoi must contain at least one feature")
    start_date = body.get("start_date")
    end_date = body.get("end_date")
    if not isinstance(start_date, str) or not isinstance(end_date, str):
        raise ValueError("start_date and end_date are required in YYYY-MM-DD format")
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        raise ValueError("start_date and end_date must use YYYY-MM-DD format") from exc
    if end < start:
        raise ValueError("end_date must not be before start_date")
    if (end - start).days > 31:
        raise ValueError("exceedance window is capped at ~31 days")
    threshold_f = body.get("threshold_f", DEFAULT_EXCEEDANCE_THRESHOLD_F)
    if not isinstance(threshold_f, (int, float)):
        raise ValueError("threshold_f must be a number")
    return aoi, start_date, end_date, float(threshold_f)


def send_json(handler, status: int, value: dict[str, Any]) -> None:
    raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


def read_json_body(handler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0"))
    return json.loads(handler.rfile.read(length)) if length else {}
