import httpx
import pytest

from mcp_hazards import clients
from mcp_hazards.server import recent_earthquakes

QUAKES = {
    "features": [
        {
            "properties": {
                "mag": 4.2,
                "place": "5 km SSW of Anza, CA",
                "time": 1751500800000,
                "url": "https://earthquake.usgs.gov/earthquakes/eventpage/ci12345",
            },
            "geometry": {"coordinates": [-116.7, 33.5, 11.2]},
        }
    ]
}


async def test_earthquakes_happy_path(mock_api):
    mock_api.get(clients.USGS_QUERY_URL).mock(return_value=httpx.Response(200, json=QUAKES))
    result = await recent_earthquakes(33.5, -116.7, radius_km=100, days=30, min_magnitude=2.5)
    assert "1 M2.5+ earthquake(s)" in result.summary
    quake = result.earthquakes[0]
    assert quake.magnitude == pytest.approx(4.2)
    assert quake.place == "5 km SSW of Anza, CA"
    assert quake.time_utc == "2025-07-03 00:00 UTC"
    assert quake.depth_km == pytest.approx(11.2)


async def test_earthquakes_empty_is_explicit(mock_api):
    mock_api.get(clients.USGS_QUERY_URL).mock(
        return_value=httpx.Response(200, json={"features": []})
    )
    result = await recent_earthquakes(44.0, -70.0)
    assert result.earthquakes == []
    assert "No M2.5+ earthquakes" in result.summary


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"radius_km": 0}, "radius_km"),
        ({"radius_km": 5000}, "radius_km"),
        ({"days": 0}, "days"),
        ({"days": 5000}, "days"),
        ({"min_magnitude": -3}, "min_magnitude"),
        ({"min_magnitude": 12}, "min_magnitude"),
    ],
)
async def test_earthquakes_rejects_out_of_bound_params(kwargs, match):
    with pytest.raises(ValueError, match=match):
        await recent_earthquakes(33.5, -116.7, **kwargs)


async def test_earthquakes_upstream_500(mock_api):
    mock_api.get(clients.USGS_QUERY_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(clients.UpstreamError, match="HTTP 500"):
        await recent_earthquakes(33.5, -116.7)
