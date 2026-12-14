"""Computed F1 analysis tools — overtakes, tire degradation, sectors, compare."""

from __future__ import annotations

import asyncio
from typing import Any

from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import (
    analyse_tire_stints,
    best_sectors,
    compare_drivers,
    compute_overtakes,
    pace_consistency,
    predict_quali_pace,
    render_pace_chart,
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

    @mcp.tool()
    async def f1_quali_pace_prediction(
        year: int, last_n_rounds: int = 5, top_n: int = 10
    ) -> str:
        """Rank drivers by qualifying pace over recent rounds of a season.

        Uses each round's qualifying session, takes each driver's single best
        clean lap, then averages across rounds — a pace ranking, not a grid
        prediction (fuel load, track evolution and weather are ignored).

        Args:
            year: Season year (e.g. 2025).
            last_n_rounds: How many recent rounds to average (default 5).
            top_n: How many drivers to return (default 10).
        """
        async with OpenF1Client() as client:
            races = await client.get_sessions(year=year, session_type="Race")
            quali = await client.get_sessions(year=year, session_type="Qualifying")

            # OpenF1 session records carry no round number — only meeting_key.
            # Race weekends are ordered by their race date_start, then matched
            # to qualifying by meeting_key.
            race_by_meeting: dict[str, Any] = {}
            for s in races:
                meeting = s.get("meeting_key")
                if meeting is None:
                    continue
                current = race_by_meeting.get(meeting)
                if current is None or (s.get("date_start") or "") > (current.get("date_start") or ""):
                    race_by_meeting[meeting] = s

            recent_meetings = [
                m for m, _ in sorted(
                    race_by_meeting.items(),
                    key=lambda kv: kv[1].get("date_start") or "",
                )[-last_n_rounds:]
            ]

            # Sprint weekends have both "Qualifying" (Friday) and
            # "Sprint Qualifying"/"Sprint Shootout"; mixing them compares
            # different car states, so only regular qualifying counts.
            quali_sessions = [
                s for s in quali
                if s.get("meeting_key") in recent_meetings
                and s.get("session_name") == "Qualifying"
            ]
            quali_sessions.sort(key=lambda s: s.get("date_start") or "")

            collected: list[dict] = []
            for session in quali_sessions:
                session_key = session.get("session_key")
                if session_key is None:
                    continue
                laps = await client.get_laps(session_key)
                collected.append({
                    "gp": session.get("location") or session.get("country_name") or str(session_key),
                    "laps": laps,
                })

        return _json(predict_quali_pace(collected, top_n=top_n))

    @mcp.tool()
    async def f1_pace_consistency(session_key: int) -> str:
        """Per-driver race pace consistency: mean, stdev, worst-gap of clean laps.

        Complements f1_pit_analysis (degradation within a stint) by showing who
        was consistently quick across the whole race.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            laps = await client.get_laps(session_key)
        return _json(pace_consistency(laps))

    @mcp.tool()
    async def f1_pace_chart(session_key: int, metric: str = "mean") -> str:
        """Unicode bar chart of per-driver race pace (mean/stdev/best/worst).

        Args:
            session_key: OpenF1 session key.
            metric: Which per-driver statistic to chart (default 'mean').
        """
        async with OpenF1Client() as client:
            laps = await client.get_laps(session_key)
        return render_pace_chart(pace_consistency(laps), metric=metric)
