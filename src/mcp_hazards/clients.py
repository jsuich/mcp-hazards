"""Thin async HTTP clients for the upstream US government APIs.

Every request goes through a shared client factory (15s timeout, explicit
User-Agent — required by the NWS API) and a single fetch helper that converts
transport and HTTP failures into `UpstreamError` with a concise, actionable
message safe to surface as a tool error.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from mcp_hazards import __version__

USER_AGENT = f"mcp-hazards/{__version__} (jsuich@gmail.com)"
TIMEOUT_SECONDS = 15.0

CENSUS_GEOCODER_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
NWS_BASE_URL = "https://api.weather.gov"
USGS_QUERY_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
FEMA_NFHL_QUERY_URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"


class UpstreamError(RuntimeError):
    """An upstream API call failed; the message is safe to show the caller."""


def make_client() -> httpx.AsyncClient:
    """Build an httpx client with the timeout and headers all APIs expect."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(TIMEOUT_SECONDS),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    )


async def _get_json(service: str, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """GET `url` and return parsed JSON, raising UpstreamError on any failure."""
    try:
        async with make_client() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException as exc:
        raise UpstreamError(
            f"{service} did not respond within {TIMEOUT_SECONDS:.0f}s; try again shortly."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise UpstreamError(
            f"{service} returned HTTP {exc.response.status_code}; the service may be "
            "temporarily unavailable."
        ) from exc
    except httpx.HTTPError as exc:
        raise UpstreamError(f"Could not reach {service}: {type(exc).__name__}.") from exc
    except ValueError as exc:
        raise UpstreamError(f"{service} returned a response that is not valid JSON.") from exc


async def census_geocode(address: str) -> dict[str, Any]:
    """Geocode a one-line US address via the Census Geocoder."""
    return await _get_json(
        "US Census Geocoder",
        CENSUS_GEOCODER_URL,
        {"address": address, "benchmark": "Public_AR_Current", "format": "json"},
    )


async def nws_active_alerts(lat: float, lon: float) -> dict[str, Any]:
    """Fetch active NWS alerts covering a point."""
    return await _get_json(
        "National Weather Service alerts API",
        f"{NWS_BASE_URL}/alerts/active",
        {"point": f"{lat:.4f},{lon:.4f}"},
    )


async def nws_forecast(lat: float, lon: float) -> dict[str, Any]:
    """Fetch the NWS forecast for a point (two-step: point metadata, then forecast)."""
    point = await _get_json(
        "National Weather Service points API",
        f"{NWS_BASE_URL}/points/{lat:.4f},{lon:.4f}",
    )
    forecast_url = point.get("properties", {}).get("forecast")
    if not forecast_url:
        raise UpstreamError(
            "The National Weather Service has no forecast grid for this point; "
            "NWS forecasts only cover the United States and its territories."
        )
    return await _get_json("National Weather Service forecast API", forecast_url)


async def usgs_earthquakes(
    lat: float, lon: float, radius_km: float, days: int, min_magnitude: float
) -> dict[str, Any]:
    """Query the USGS FDSN event service for earthquakes near a point."""
    starttime = datetime.now(timezone.utc) - timedelta(days=days)
    return await _get_json(
        "USGS earthquake API",
        USGS_QUERY_URL,
        {
            "format": "geojson",
            "latitude": lat,
            "longitude": lon,
            "maxradiuskm": radius_km,
            "starttime": starttime.strftime("%Y-%m-%dT%H:%M:%S"),
            "minmagnitude": min_magnitude,
            "orderby": "time",
        },
    )


async def fema_flood_zone(lat: float, lon: float) -> dict[str, Any]:
    """Query the FEMA National Flood Hazard Layer for the zone containing a point."""
    data = await _get_json(
        "FEMA National Flood Hazard Layer",
        FEMA_NFHL_QUERY_URL,
        {
            "geometry": f"{lon},{lat}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "FLD_ZONE,ZONE_SUBTY",
            "returnGeometry": "false",
            "f": "json",
        },
    )
    # ArcGIS reports application errors inside an HTTP 200 body.
    if "error" in data:
        detail = data["error"].get("message", "unknown error")
        raise UpstreamError(f"FEMA National Flood Hazard Layer query failed: {detail}.")
    return data
