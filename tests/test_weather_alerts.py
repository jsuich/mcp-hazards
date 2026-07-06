import httpx
import pytest

from mcp_hazards import clients
from mcp_hazards.server import weather_alerts

ALERTS_ACTIVE = {
    "features": [
        {
            "properties": {
                "event": "Severe Thunderstorm Warning",
                "severity": "Severe",
                "headline": "Severe Thunderstorm Warning issued until 6:15PM EDT",
                "expires": "2026-07-05T18:15:00-04:00",
            }
        },
        {
            "properties": {
                "event": "Flood Watch",
                "severity": "Moderate",
                "headline": "Flood Watch in effect through this evening",
                "expires": "2026-07-05T23:00:00-04:00",
            }
        },
    ]
}


async def test_alerts_happy_path(mock_api):
    mock_api.get(f"{clients.NWS_BASE_URL}/alerts/active").mock(
        return_value=httpx.Response(200, json=ALERTS_ACTIVE)
    )
    result = await weather_alerts(33.47, -81.96)
    assert "2 active weather alert(s)" in result.summary
    assert result.alerts[0].event == "Severe Thunderstorm Warning"
    assert result.alerts[0].severity == "Severe"
    assert result.alerts[1].event == "Flood Watch"


async def test_alerts_empty_is_explicit(mock_api):
    mock_api.get(f"{clients.NWS_BASE_URL}/alerts/active").mock(
        return_value=httpx.Response(200, json={"features": []})
    )
    result = await weather_alerts(33.47, -81.96)
    assert result.alerts == []
    assert "No active weather alerts" in result.summary


async def test_alerts_rejects_bad_latitude():
    with pytest.raises(ValueError, match="lat must be between -90 and 90"):
        await weather_alerts(123.0, -81.96)


async def test_alerts_upstream_500(mock_api):
    mock_api.get(f"{clients.NWS_BASE_URL}/alerts/active").mock(
        return_value=httpx.Response(500)
    )
    with pytest.raises(clients.UpstreamError, match="HTTP 500"):
        await weather_alerts(33.47, -81.96)
