"""Computed F1 analysis tools — overtakes, tire degradation, sectors, compare."""

from __future__ import annotations

import asyncio

from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import (
    analyse_tire_stints,
    best_sectors,
    compare_drivers,
    compute_overtakes,
)
from auto_f1.clients.openf1 import OpenF1Client
from auto_f1.utils import _json


def register(mcp: FastMCP) -> None:
    """Register all computed-analysis tools on the given MCP server instance."""

    @mcp.tool()
    async def f1_overtake_timeline(session_key: int) -> str:
        """Position-change timeline and per-driver gain/loss counts for a session.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            positions = await client.get_positions(session_key)
        return _json(compute_overtakes(positions))

    @mcp.tool()
    async def f1_pit_analysis(session_key: int) -> str:
        """Tire stint pace, degradation over stint life, and inferred pit stops.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            stints, laps = await asyncio.gather(
                client.get_stints(session_key),
                client.get_laps(session_key),
            )
        return _json(analyse_tire_stints(stints, laps))

    @mcp.tool()
    async def f1_sector_best(session_key: int) -> str:
        """Best lap/sector per driver, overall sector winners, speed traps.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            laps = await client.get_laps(session_key)
        return _json(best_sectors(laps))

    @mcp.tool()
    async def f1_driver_compare(session_key: int, driver_a: int, driver_b: int) -> str:
        """Head-to-head pace comparison of two drivers in one session.

        Args:
            session_key: OpenF1 session key.
            driver_a: First driver number (e.g. 1 for Verstappen).
            driver_b: Second driver number (e.g. 44 for Hamilton).
        """
        async with OpenF1Client() as client:
            laps_a, laps_b, stints_a, stints_b = await asyncio.gather(
                client.get_laps(session_key, driver_a),
                client.get_laps(session_key, driver_b),
                client.get_stints(session_key, driver_a),
                client.get_stints(session_key, driver_b),
            )
        return _json(compare_drivers(driver_a, laps_a, stints_a, driver_b, laps_b, stints_b))
