"""MCP server definition: five hazard-data tools over free US government APIs.

Each function decorated with `@mcp.tool()` is exposed as an MCP tool; the
docstring becomes the tool description an LLM sees, and the return-type
annotation becomes the structured output schema.
"""

from __future__ import annotations

from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

from mcp_hazards import clients
from mcp_hazards.models import (
    ActiveAlerts,
    Earthquake,
    EarthquakeSummary,
    FloodZone,
    Forecast,
    ForecastPeriod,
    GeocodeResult,
    WeatherAlert,
)

mcp = FastMCP(
    "mcp-hazards",
    instructions=(
        "US natural-hazard data tools: address geocoding, active weather alerts, "
        "point forecasts, recent earthquakes, and FEMA flood zone lookups. All data "
        "comes from free, keyless US government APIs and covers US locations only. "
        "Informational use only — never rely on it for life-safety decisions."
    ),
)

MAX_RADIUS_KM = 1000.0
MAX_DAYS = 365
MAX_MAGNITUDE = 10.0

_SFHA_ZONES = frozenset({"A", "AE", "AH", "AO", "AR", "A99"})
_SFHA_COASTAL_ZONES = frozenset({"V", "VE"})


def _validate_point(lat: float, lon: float) -> None:
    if not -90.0 <= lat <= 90.0:
        raise ValueError(f"lat must be between -90 and 90 degrees; got {lat}.")
    if not -180.0 <= lon <= 180.0:
        raise ValueError(f"lon must be between -180 and 180 degrees; got {lon}.")


def interpret_flood_zone(zone: str, subtype: str | None) -> tuple[str, str]:
    """Map a FEMA (zone, subtype) pair to a (risk level, plain-English meaning) pair."""
    code = zone.strip().upper()
    sub = (subtype or "").strip().upper()
    if code in _SFHA_COASTAL_ZONES:
        return (
            "high",
            f"Zone {code} is a coastal Special Flood Hazard Area with additional wave "
            "hazard (at least a 1% annual-chance flood). Flood insurance is mandatory "
            "for federally backed mortgages.",
        )
    if code in _SFHA_ZONES:
        return (
            "high",
            f"Zone {code} is a Special Flood Hazard Area — the 1% annual-chance "
            "('100-year') floodplain. Flood insurance is mandatory for federally "
            "backed mortgages.",
        )
    if code == "X" and "0.2" in sub:
        return (
            "moderate",
            "Shaded Zone X: between the 1% and 0.2% annual-chance floodplains "
            "(the '500-year' floodplain). Flood insurance is optional but recommended.",
        )
    if code == "X":
        return (
            "minimal",
            "Zone X (unshaded): outside the 0.2% annual-chance floodplain. "
            "Minimal mapped flood hazard.",
        )
    if code == "D":
        return (
            "undetermined",
            "Zone D: possible but unstudied flood hazard — no analysis has been "
            "performed for this area.",
        )
    return (
        "undetermined",
        f"Zone '{code}' is not a standard residential flood-risk designation; "
        "check the FEMA Flood Map Service Center (msc.fema.gov) for details.",
    )


@mcp.tool()
async def geocode_address(address: str) -> GeocodeResult:
    """Geocode a US street address to latitude/longitude using the US Census Geocoder.

    Accepts a single-line address such as '123 Main St, Augusta, GA 30901'.
    Returns the matched (normalized) address and its coordinates, which can be
    fed to the other hazard tools. US addresses only.
    """
    address = address.strip()
    if not address:
        raise ValueError("address must be a non-empty US street address.")
    data = await clients.census_geocode(address)
    matches = data.get("result", {}).get("addressMatches", [])
    if not matches:
        raise ValueError(
            f"The Census Geocoder found no match for '{address}'. "
            "Include street number, city, and state (or ZIP), and note that "
            "only US addresses are supported."
        )
    best = matches[0]
    coords = best["coordinates"]
    return GeocodeResult(
        matched_address=best["matchedAddress"],
        latitude=coords["y"],
        longitude=coords["x"],
    )


@mcp.tool()
async def weather_alerts(lat: float, lon: float) -> ActiveAlerts:
    """List active National Weather Service alerts (warnings, watches, advisories) for a point.

    Returns each alert's event type, severity, headline, and expiry. Covers US
    locations only. An explicit summary is returned when there are no active alerts.
    """
    _validate_point(lat, lon)
    data = await clients.nws_active_alerts(lat, lon)
    alerts = [
        WeatherAlert(
            event=props.get("event", "Unknown"),
            severity=props.get("severity", "Unknown"),
            headline=props.get("headline"),
            expires=props.get("expires"),
        )
        for feature in data.get("features", [])
        if (props := feature.get("properties")) is not None
    ]
    if not alerts:
        return ActiveAlerts(
            summary=f"No active weather alerts for ({lat}, {lon}).", alerts=[]
        )
    return ActiveAlerts(
        summary=f"{len(alerts)} active weather alert(s) for ({lat}, {lon}).",
        alerts=alerts,
    )


@mcp.tool()
async def point_forecast(lat: float, lon: float) -> Forecast:
    """Get the National Weather Service forecast for a point (next several half-day periods).

    Each period includes its name (e.g. 'Tonight'), temperature, wind, and a
    short conditions summary. Covers the US and its territories only.
    """
    _validate_point(lat, lon)
    data = await clients.nws_forecast(lat, lon)
    raw_periods = data.get("properties", {}).get("periods", [])
    if not raw_periods:
        raise clients.UpstreamError(
            "The National Weather Service returned no forecast periods for this "
            "point; try again shortly or verify the location is inside the US."
        )
    periods = [
        ForecastPeriod(
            name=p.get("name", "Unknown"),
            temperature=f"{p.get('temperature', '?')}°{p.get('temperatureUnit', '')}",
            wind=f"{p.get('windSpeed', 'calm')} {p.get('windDirection') or ''}".strip(),
            short_forecast=p.get("shortForecast", ""),
        )
        for p in raw_periods
    ]
    return Forecast(
        location_note=f"NWS forecast for the grid cell containing ({lat}, {lon}).",
        periods=periods,
    )


@mcp.tool()
async def recent_earthquakes(
    lat: float,
    lon: float,
    radius_km: float = 100,
    days: int = 30,
    min_magnitude: float = 2.5,
) -> EarthquakeSummary:
    """List recent earthquakes near a point from the USGS earthquake catalog.

    Searches within radius_km (max 1000) of the point over the past `days`
    (max 365), filtered to events at or above min_magnitude. Returns magnitude,
    location, origin time, depth, and a USGS detail link per event, newest first.
    """
    _validate_point(lat, lon)
    if not 0 < radius_km <= MAX_RADIUS_KM:
        raise ValueError(f"radius_km must be in (0, {MAX_RADIUS_KM:.0f}]; got {radius_km}.")
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days must be between 1 and {MAX_DAYS}; got {days}.")
    if not 0 <= min_magnitude <= MAX_MAGNITUDE:
        raise ValueError(f"min_magnitude must be between 0 and {MAX_MAGNITUDE:.0f}; got {min_magnitude}.")

    data = await clients.usgs_earthquakes(lat, lon, radius_km, days, min_magnitude)
    quakes: list[Earthquake] = []
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []
        time_ms = props.get("time")
        quakes.append(
            Earthquake(
                magnitude=props.get("mag"),
                place=props.get("place") or "unknown location",
                time_utc=(
                    datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc).strftime(
                        "%Y-%m-%d %H:%M UTC"
                    )
                    if time_ms is not None
                    else "unknown time"
                ),
                depth_km=coordinates[2] if len(coordinates) >= 3 else None,
                detail_url=props.get("url"),
            )
        )
    if not quakes:
        return EarthquakeSummary(
            summary=(
                f"No M{min_magnitude}+ earthquakes within {radius_km:.0f} km of "
                f"({lat}, {lon}) in the past {days} days."
            ),
            earthquakes=[],
        )
    return EarthquakeSummary(
        summary=(
            f"{len(quakes)} M{min_magnitude}+ earthquake(s) within {radius_km:.0f} km "
            f"of ({lat}, {lon}) in the past {days} days."
        ),
        earthquakes=quakes,
    )


@mcp.tool()
async def flood_zone(lat: float, lon: float) -> FloodZone:
    """Look up the FEMA flood zone designation for a point (National Flood Hazard Layer).

    Returns the flood zone code (e.g. AE, VE, X, D), its subtype, and a
    plain-English risk interpretation: A/AE/AH/AO/AR/A99 and V/VE are
    high-risk Special Flood Hazard Areas, shaded X is moderate, unshaded X is
    minimal, and D is undetermined. US locations only.
    """
    _validate_point(lat, lon)
    data = await clients.fema_flood_zone(lat, lon)
    features = data.get("features", [])
    if not features:
        return FloodZone(
            zone="NONE",
            subtype=None,
            risk="unmapped",
            interpretation=(
                "This point is not inside any mapped flood zone in the National "
                "Flood Hazard Layer. The area may not be digitally mapped — absence "
                "of a mapped zone is not a guarantee of no flood risk."
            ),
        )
    attributes = features[0].get("attributes", {})
    zone = attributes.get("FLD_ZONE") or "UNKNOWN"
    subtype = attributes.get("ZONE_SUBTY") or None
    risk, interpretation = interpret_flood_zone(zone, subtype)
    return FloodZone(zone=zone, subtype=subtype, risk=risk, interpretation=interpretation)
