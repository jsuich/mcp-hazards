import httpx
import pytest

from mcp_hazards import clients
from mcp_hazards.server import point_forecast

FORECAST_URL = "https://api.weather.gov/gridpoints/CAE/106,63/forecast"

POINT_METADATA = {"properties": {"forecast": FORECAST_URL}}

FORECAST = {
    "properties": {
        "periods": [
            {
                "name": "Tonight",
                "temperature": 72,
                "temperatureUnit": "F",
                "windSpeed": "5 to 10 mph",
                "windDirection": "SW",
                "shortForecast": "Partly Cloudy",
            },
            {
                "name": "Sunday",
                "temperature": 94,
                "temperatureUnit": "F",
                "windSpeed": "10 mph",
                "windDirection": "W",
                "shortForecast": "Chance Showers And Thunderstorms",
            },
        ]
    }
}


async def test_forecast_happy_path(mock_api):
    mock_api.get(url__startswith=f"{clients.NWS_BASE_URL}/points/").mock(
        return_value=httpx.Response(200, json=POINT_METADATA)
    )
    mock_api.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=FORECAST))

    result = await point_forecast(33.47, -81.96)
    assert len(result.periods) == 2
    tonight = result.periods[0]
    assert tonight.name == "Tonight"
    assert tonight.temperature == "72°F"
    assert tonight.wind == "5 to 10 mph SW"
    assert tonight.short_forecast == "Partly Cloudy"


async def test_forecast_point_without_grid(mock_api):
    mock_api.get(url__startswith=f"{clients.NWS_BASE_URL}/points/").mock(
        return_value=httpx.Response(200, json={"properties": {}})
    )
    with pytest.raises(clients.UpstreamError, match="no forecast grid"):
        await point_forecast(19.0, 72.8)


async def test_forecast_rejects_bad_longitude():
    with pytest.raises(ValueError, match="lon must be between -180 and 180"):
        await point_forecast(33.47, -200.0)


async def test_forecast_upstream_500(mock_api):
    mock_api.get(url__startswith=f"{clients.NWS_BASE_URL}/points/").mock(
        return_value=httpx.Response(500)
    )
    with pytest.raises(clients.UpstreamError, match="HTTP 500"):
        await point_forecast(33.47, -81.96)
