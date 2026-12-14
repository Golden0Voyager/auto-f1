"""OpenF1 API MCP tools — real-time and recent F1 data."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import downsample
from auto_f1.clients.openf1 import OpenF1Client
from auto_f1.reports.generator import gather_race_data
from auto_f1.utils import _json


def _bounded(items: list[dict], limit: int | None, key: str) -> dict:
    """Return a bounded slice with explicit truncation metadata.

    ``limit=None`` returns every item; negative limits are rejected.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must be >= 0 or None")
    total = len(items)
    sliced = items if limit is None else items[:limit]
    return {
        key: sliced,
        "total": total,
        "limit": limit,
        "truncated": limit is not None and total > limit,
    }


def register(mcp: FastMCP) -> None:
    """Register all OpenF1 tools on the given MCP server instance."""

    @mcp.tool()
    async def f1_next_race() -> str:
        """Get information about the next F1 Grand Prix.

        Returns: event name, circuit, country, date, session times.
        """
        async with OpenF1Client() as client:
            race = await client.get_next_race()
            if not race:
                return "No upcoming race found."
            return _json(race)

    @mcp.tool()
    async def f1_current_standings() -> str:
        """Get current F1 World Championship standings (drivers + constructors).

        Returns both driver and team championship tables with full names and team info.
        """
        async with OpenF1Client() as client:
            championship_drivers, championship_teams, drivers_info = await asyncio.gather(
                client.get_championship_drivers(),
                client.get_championship_teams(),
                client.get_drivers("latest"),
            )

            driver_map = {d["driver_number"]: d for d in drivers_info}

            drivers_with_info = []
            for entry in championship_drivers[:20]:
                driver_num = entry.get("driver_number")
                driver_info = driver_map.get(driver_num, {})
                drivers_with_info.append({
                    "position": entry.get("position_current"),
                    "driver_number": driver_num,
                    "driver_name": driver_info.get("full_name", "Unknown"),
                    "team_name": driver_info.get("team_name", "Unknown"),
                    "points": entry.get("points_current", 0),
                    "points_start": entry.get("points_start", 0),
                })

            drivers_with_info.sort(key=lambda x: x["points"], reverse=True)

            for i, d in enumerate(drivers_with_info, 1):
                d["position"] = i

            return _json({
                "drivers": drivers_with_info,
                "constructors": championship_teams[:10],
                "updated": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            })

    @mcp.tool()
    async def f1_session_info(year: int, country: str = "", session_type: str = "") -> str:
        """Get F1 session info for a given year.

        Args:
            year: Season year (e.g. 2025).
            country: Filter by country name (e.g. 'Monaco', 'Italy').
            session_type: Filter by type: 'Practice', 'Qualifying', 'Race', 'Sprint'.
        """
        async with OpenF1Client() as client:
            filters: dict[str, Any] = {"year": year}
            if country:
                filters["country_name"] = country
            if session_type:
                filters["session_type"] = session_type
            sessions = await client.get_sessions(**filters)
            return _json(sessions[:30])

    @mcp.tool()
    async def f1_race_positions(session_key: int) -> str:
        """Get race positions for a session.

        Args:
            session_key: The OpenF1 session key. Use f1_session_info to find it.
        """
        async with OpenF1Client() as client:
            positions = await client.get_positions(session_key)
            latest: dict[int, dict] = {}
            for p in positions:
                drv = p.get("driver_number")
                latest[drv] = p
            return _json(list(latest.values()))

    @mcp.tool()
    async def f1_driver_laps(
        session_key: int, driver_number: int, limit: int | None = 50
    ) -> str:
        """Get lap-by-lap data for a specific driver in a session.

        Response reports `total` and `truncated` so partial results are never
        mistaken for complete ones. Pass `limit=None` for the full session.

        Args:
            session_key: OpenF1 session key.
            driver_number: F1 driver number (e.g. 1 for Verstappen, 44 for Hamilton).
            limit: Maximum laps returned (default 50; `None` returns all).
        """
        async with OpenF1Client() as client:
            laps = await client.get_laps(session_key, driver_number)
        return _json(_bounded(laps, limit, "laps"))

    @mcp.tool()
    async def f1_tire_strategy(session_key: int) -> str:
        """Get tire strategy (stints) for all drivers in a race.

        Shows which compound each driver used, tire age, and stint laps.
        """
        async with OpenF1Client() as client:
            stints = await client.get_stints(session_key)
            return _json(stints)

    @mcp.tool()
    async def f1_race_control_messages(session_key: int) -> str:
        """Get Race Control messages for a session.

        Includes: safety car, VSC, red flags, yellow flags, penalties, DRS status.
        """
        async with OpenF1Client() as client:
            messages = await client.get_race_control(session_key)
            return _json(messages)

    @mcp.tool()
    async def f1_weather(session_key: int, limit: int | None = 10) -> str:
        """Get weather data for an F1 session.

        Returns air temperature, track temperature, humidity, wind, rainfall,
        plus `total` and `truncated` (`limit=None` returns all samples).

        Args:
            session_key: OpenF1 session key.
            limit: Maximum samples returned (default 10; `None` returns all).
        """
        async with OpenF1Client() as client:
            weather = await client.get_weather(session_key)
        return _json(_bounded(weather, limit, "samples"))

    @mcp.tool()
    async def f1_drivers(session_key: int) -> str:
        """Get the list of drivers for a session.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            drivers = await client.get_drivers(session_key)
            return _json(drivers)

    @mcp.tool()
    async def f1_latest_session() -> str:
        """Get the most recent F1 session (whatever is latest in the database).

        Useful for checking what data is currently available.
        """
        async with OpenF1Client() as client:
            session = await client.get_current_session()
            if not session:
                return "No session found."
            return _json(session)

    @mcp.tool()
    async def f1_team_radio(
        session_key: int, driver_number: int | None = None, limit: int | None = 20
    ) -> str:
        """Get team radio clips metadata for a session.

        Args:
            session_key: OpenF1 session key.
            driver_number: Optional filter by driver number.
            limit: Maximum clips returned (default 20; `None` returns all).
        """
        async with OpenF1Client() as client:
            radio = await client.get_team_radio(session_key, driver_number)
        return _json(_bounded(radio, limit, "clips"))

    @mcp.tool()
    async def f1_car_data(
        session_key: int, driver_number: int, speed_min: int | None = None, max_points: int = 200
    ) -> str:
        """High-frequency car telemetry (speed, throttle, brake, gear) for a driver.

        Points are evenly downsampled to `max_points` to bound response size.

        Args:
            session_key: OpenF1 session key.
            driver_number: Driver number.
            speed_min: Optional minimum speed filter (km/h).
            max_points: Maximum points returned after downsampling (default 200).
        """
        async with OpenF1Client() as client:
            data = await client.get_car_data(session_key, driver_number, speed_min)
        return _json(downsample(data, max_points))

    @mcp.tool()
    async def f1_race_summary_prompt(session_key: int) -> str:
        """Generate a structured data prompt for AI race analysis.

        Gathers key race data via reports.generator.gather_race_data (the single
        aggregation source shared with race reports/analysis) and attaches the
        analysis instruction.
        """
        data = await gather_race_data(session_key)
        result = {
            **data,
            "analysis_prompt": (
                "Based on the above F1 race data, provide a comprehensive "
                "race analysis in Chinese. Cover: "
                "1) Race winner and podium analysis, "
                "2) Key overtakes and position changes, "
                "3) Tire strategy effectiveness, "
                "4) Safety car / flag impact, "
                "5) Standout performances (driver of the day), "
                "6) Championship implications."
            ),
        }
        return _json(result)

    @mcp.tool()
    async def f1_live_snapshot(session_key: int) -> str:
        """Compact live snapshot: current standings, latest weather, recent race control.

        Poll repeatedly during a session to follow the race. MCP over stdio
        cannot push, so there is no server-initiated notification — the client
        re-calls this (or f1_race_control_since) to get fresh state.

        Args:
            session_key: OpenF1 session key (use f1_latest_session to find it).
        """
        async with OpenF1Client() as client:
            positions, race_control, weather, drivers = await asyncio.gather(
                client.get_positions(session_key),
                client.get_race_control(session_key),
                client.get_weather(session_key),
                client.get_drivers(session_key),
            )

        driver_map = {d["driver_number"]: d.get("name_acronym", "") for d in drivers}
        latest: dict[int, dict] = {}
        for p in positions:
            latest[p["driver_number"]] = p
        standings = [
            {
                "position": p.get("position"),
                "driver_number": p.get("driver_number"),
                "driver": driver_map.get(p.get("driver_number"), ""),
            }
            for p in sorted(latest.values(), key=lambda x: x.get("position", 99))
        ]
        return _json({
            "session_key": session_key,
            "standings": standings,
            "latest_weather": weather[-1] if weather else None,
            "recent_race_control": race_control[-10:],
        })

    @mcp.tool()
    async def f1_race_control_since(session_key: int, since: str) -> str:
        """Race-control messages strictly after an ISO timestamp (polling support).

        Call repeatedly, passing the last message's `date` as `since`, to fetch
        only events that occurred during a live session.

        Args:
            session_key: OpenF1 session key.
            since: ISO 8601 timestamp, e.g. "2025-03-16T05:00:00Z".
        """
        async with OpenF1Client() as client:
            messages = await client.get_race_control(session_key)
        # OpenF1 returns "...+00:00" timestamps; accept either suffix so the
        # comparison against a caller-supplied "Z" or "+00:00" ISO string works.
        since_norm = since.replace("+00:00", "Z")
        return _json([
            m for m in messages
            if (m.get("date") or "").replace("+00:00", "Z") > since_norm
        ])
