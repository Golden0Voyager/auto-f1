"""Historical archive tools via Jolpica-F1 (Ergast successor, 1950–present).

Use these when OpenF1 (2023+) has no data and FastF1 archive access requires
F1TV authentication. Free, no API key required. No sector times or telemetry.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from auto_f1.clients.jolpica import JolpicaClient
from auto_f1.tools.openf1_tools import _bounded
from auto_f1.utils import _json


def register(mcp: FastMCP) -> None:
    """Register historical archive tools on the given MCP server instance."""

    @mcp.tool()
    async def f1_archive_results(year: int, round: int) -> str:
        """Race results for any Grand Prix from 1950 onward (Jolpica-F1).

        Args:
            year: Season year (e.g. 2019).
            round: Championship round number (e.g. 4).
        """
        async with JolpicaClient() as client:
            return _json(await client.get_results(year, round))

    @mcp.tool()
    async def f1_archive_qualifying(year: int, round: int) -> str:
        """Qualifying results with Q1/Q2/Q3 times (Jolpica-F1).

        Args:
            year: Season year.
            round: Championship round number.
        """
        async with JolpicaClient() as client:
            return _json(await client.get_qualifying(year, round))

    @mcp.tool()
    async def f1_archive_standings(
        year: int, kind: str = "drivers", round: int | None = None
    ) -> str:
        """Driver or constructor championship standings for a season/round.

        Args:
            year: Season year.
            kind: 'drivers' or 'constructors'.
            round: Optional round (default final season standings).
        """
        async with JolpicaClient() as client:
            if kind == "drivers":
                rows = await client.get_driver_standings(year, round)
            elif kind == "constructors":
                rows = await client.get_constructor_standings(year, round)
            else:
                return _json({"error": "kind must be 'drivers' or 'constructors'"})
        return _json(rows)

    @mcp.tool()
    async def f1_archive_laps(
        year: int, round: int, driver_id: str | None = None, limit: int | None = 100
    ) -> str:
        """Per-lap times and positions (Jolpica-F1), with explicit truncation.

        Args:
            year: Season year.
            round: Championship round number.
            driver_id: Optional Ergast driver ID filter (e.g. 'hamilton').
            limit: Maximum lap rows returned (default 100; `None` returns all).
        """
        async with JolpicaClient() as client:
            rows = await client.get_laps(year, round)
        if driver_id:
            rows = [r for r in rows if r.get("driver_id") == driver_id]
        return _json(_bounded(rows, limit, "laps"))

    @mcp.tool()
    async def f1_archive_pitstops(year: int, round: int) -> str:
        """Pit stops with lap and stop duration (Jolpica-F1).

        Args:
            year: Season year.
            round: Championship round number.
        """
        async with JolpicaClient() as client:
            return _json(await client.get_pitstops(year, round))

    @mcp.tool()
    async def f1_archive_sprint(year: int, round: int) -> str:
        """Sprint race results (2021+); returns `available: false` if none.

        Args:
            year: Season year.
            round: Championship round number.
        """
        async with JolpicaClient() as client:
            rows = await client.get_sprint_results(year, round)
        return _json({"available": bool(rows), "results": rows})
