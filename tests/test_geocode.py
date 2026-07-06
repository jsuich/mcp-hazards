import httpx
import pytest

from mcp_hazards import clients
from mcp_hazards.server import geocode_address

CENSUS_MATCH = {
    "result": {
        "addressMatches": [
            {
                "matchedAddress": "123 MAIN ST, AUGUSTA, GA, 30901",
                "coordinates": {"x": -81.9622, "y": 33.4735},
            }
        ]
    }
}

CENSUS_NO_MATCH = {"result": {"addressMatches": []}}


async def test_geocode_happy_path(mock_api):
    mock_api.get(clients.CENSUS_GEOCODER_URL).mock(
        return_value=httpx.Response(200, json=CENSUS_MATCH)
    )
    result = await geocode_address("123 Main St, Augusta, GA 30901")
    assert result.matched_address == "123 MAIN ST, AUGUSTA, GA, 30901"
    assert result.latitude == pytest.approx(33.4735)
    assert result.longitude == pytest.approx(-81.9622)


async def test_geocode_no_match_is_actionable(mock_api):
    mock_api.get(clients.CENSUS_GEOCODER_URL).mock(
        return_value=httpx.Response(200, json=CENSUS_NO_MATCH)
    )
    with pytest.raises(ValueError, match="no match"):
        await geocode_address("1 Nowhere Blvd")


async def test_geocode_rejects_empty_address():
    with pytest.raises(ValueError, match="non-empty"):
        await geocode_address("   ")


async def test_geocode_upstream_500(mock_api):
    mock_api.get(clients.CENSUS_GEOCODER_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(clients.UpstreamError, match="HTTP 500"):
        await geocode_address("123 Main St, Augusta, GA 30901")
