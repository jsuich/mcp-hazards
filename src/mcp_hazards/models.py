"""Pydantic response models — the schemas returned by every tool.

FastMCP derives each tool's structured output schema from these models, so
MCP clients get typed, validated results rather than free-form text.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class GeocodeResult(BaseModel):
    """A geocoded US address."""

    matched_address: str = Field(description="Normalized address the Census Geocoder matched")
    latitude: float = Field(description="Latitude in decimal degrees (WGS 84)")
    longitude: float = Field(description="Longitude in decimal degrees (WGS 84)")


class WeatherAlert(BaseModel):
    """A single active National Weather Service alert."""

    event: str = Field(description="Alert type, e.g. 'Tornado Warning'")
    severity: str = Field(description="NWS severity: Extreme, Severe, Moderate, Minor, or Unknown")
    headline: str | None = Field(default=None, description="Human-readable alert headline")
    expires: str | None = Field(default=None, description="ISO 8601 time the alert expires")


class ActiveAlerts(BaseModel):
    """Active NWS alerts for a point."""

    summary: str = Field(description="One-line summary, including the no-alerts case")
    alerts: list[WeatherAlert] = Field(default_factory=list)


class ForecastPeriod(BaseModel):
    """One NWS forecast period (roughly a half-day)."""

    name: str = Field(description="Period name, e.g. 'Tonight' or 'Sunday'")
    temperature: str = Field(description="Temperature with unit, e.g. '72°F'")
    wind: str = Field(description="Wind speed and direction, e.g. '5 to 10 mph SW'")
    short_forecast: str = Field(description="Brief conditions, e.g. 'Partly Cloudy'")


class Forecast(BaseModel):
    """NWS forecast for a point."""

    location_note: str = Field(description="What area/point the forecast covers")
    periods: list[ForecastPeriod] = Field(default_factory=list)


class Earthquake(BaseModel):
    """A single USGS-recorded earthquake."""

    magnitude: float | None = Field(default=None, description="Magnitude (usually Mw)")
    place: str = Field(description="USGS place description, e.g. '5 km SSW of Anza, CA'")
    time_utc: str = Field(description="Origin time, UTC")
    depth_km: float | None = Field(default=None, description="Hypocenter depth in kilometers")
    detail_url: str | None = Field(default=None, description="USGS event page")


class EarthquakeSummary(BaseModel):
    """Recent earthquakes near a point."""

    summary: str = Field(description="One-line summary, including the no-events case")
    earthquakes: list[Earthquake] = Field(default_factory=list)


class FloodZone(BaseModel):
    """FEMA National Flood Hazard Layer designation for a point."""

    zone: str = Field(description="FEMA flood zone code, e.g. 'AE', 'X', 'VE', or 'NONE'")
    subtype: str | None = Field(default=None, description="Zone subtype, e.g. '0.2 PCT ANNUAL CHANCE FLOOD HAZARD'")
    risk: str = Field(description="Plain-English risk level: high, moderate, minimal, undetermined, or unmapped")
    interpretation: str = Field(description="What this designation means in practice")
