"""Live smoke test against the real government APIs.

Not part of the pytest suite — run manually to verify the upstream endpoints
still behave as the clients expect:

    .venv/bin/python scripts/live_smoke.py
"""

from __future__ import annotations

import asyncio
import sys
import traceback
from typing import Awaitable, Callable

from mcp_hazards.server import (
    flood_zone,
    geocode_address,
    point_forecast,
    recent_earthquakes,
    weather_alerts,
)

AUGUSTA = (33.4735, -81.9748)
NEW_ORLEANS = (29.9511, -90.0715)
SAN_JOSE = (37.3387, -121.8853)


async def smoke() -> int:
    checks: list[tuple[str, Callable[[], Awaitable[object]]]] = [
        ("geocode_address", lambda: geocode_address("1600 Pennsylvania Ave NW, Washington, DC 20500")),
        ("weather_alerts", lambda: weather_alerts(*AUGUSTA)),
        ("point_forecast", lambda: point_forecast(*AUGUSTA)),
        ("recent_earthquakes", lambda: recent_earthquakes(*SAN_JOSE, radius_km=200, days=30, min_magnitude=2.5)),
        ("flood_zone", lambda: flood_zone(*NEW_ORLEANS)),
    ]
    failures = 0
    for name, call in checks:
        try:
            result = await call()
            print(f"PASS {name}: {result!r}"[:400])
        except Exception:
            failures += 1
            print(f"FAIL {name}:")
            traceback.print_exc()
        print("-" * 72)
    return failures


if __name__ == "__main__":
    sys.exit(asyncio.run(smoke()))
