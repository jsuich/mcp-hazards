import httpx
import pytest

from mcp_hazards import clients
from mcp_hazards.server import flood_zone, interpret_flood_zone


def _nfhl_response(zone: str, subtype: str | None) -> dict:
    return {"features": [{"attributes": {"FLD_ZONE": zone, "ZONE_SUBTY": subtype}}]}


async def test_flood_zone_happy_path_ae(mock_api):
    mock_api.get(clients.FEMA_NFHL_QUERY_URL).mock(
        return_value=httpx.Response(200, json=_nfhl_response("AE", None))
    )
    result = await flood_zone(29.95, -90.07)
    assert result.zone == "AE"
    assert result.risk == "high"
    assert "Special Flood Hazard Area" in result.interpretation


async def test_flood_zone_unmapped_point(mock_api):
    mock_api.get(clients.FEMA_NFHL_QUERY_URL).mock(
        return_value=httpx.Response(200, json={"features": []})
    )
    result = await flood_zone(39.0, -105.5)
    assert result.zone == "NONE"
    assert result.risk == "unmapped"
    assert "not a guarantee of no flood risk" in result.interpretation


async def test_flood_zone_arcgis_error_in_200_body(mock_api):
    mock_api.get(clients.FEMA_NFHL_QUERY_URL).mock(
        return_value=httpx.Response(
            200, json={"error": {"code": 400, "message": "Invalid geometry"}}
        )
    )
    with pytest.raises(clients.UpstreamError, match="Invalid geometry"):
        await flood_zone(29.95, -90.07)


async def test_flood_zone_rejects_bad_coordinates():
    with pytest.raises(ValueError, match="lat must be between"):
        await flood_zone(-91.0, 0.0)


@pytest.mark.parametrize(
    ("zone", "subtype", "expected_risk"),
    [
        ("A", None, "high"),
        ("AE", "FLOODWAY", "high"),
        ("AH", None, "high"),
        ("AO", None, "high"),
        ("AR", None, "high"),
        ("A99", None, "high"),
        ("V", None, "high"),
        ("VE", None, "high"),
        ("X", "0.2 PCT ANNUAL CHANCE FLOOD HAZARD", "moderate"),
        ("X", "AREA OF MINIMAL FLOOD HAZARD", "minimal"),
        ("X", None, "minimal"),
        ("D", None, "undetermined"),
        ("OPEN WATER", None, "undetermined"),
    ],
)
def test_interpret_flood_zone_mapping(zone, subtype, expected_risk):
    risk, interpretation = interpret_flood_zone(zone, subtype)
    assert risk == expected_risk
    assert interpretation
