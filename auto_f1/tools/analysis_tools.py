"""Computed F1 analysis tools — overtakes, tire degradation, sectors, sprint."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import (
    analyse_tire_stints,
    attribute_sprint_grid,
    best_sectors,
    compare_drivers,
    compute_overtakes,
    drop_in_laps,
    gap_evolution,
    identify_weekend_format,
    pace_consistency,
    predict_quali_pace,
    render_pace_chart,
    summarize_official_overtakes,
    summarize_pit_stops,
)
from auto_f1.clients.openf1 import OpenF1Client
from auto_f1.utils import _json


def register(mcp: FastMCP) -> None:
    """Register all computed-analysis tools on the given MCP server instance."""

    @mcp.tool()
    async def f1_overtake_timeline(session_key: int) -> str:
        """Position-change timeline and per-driver gain/loss counts for a session.

        Inferred from position samples; use f1_official_overtakes when exact
        attribution matters.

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
            stints, laps, pit_stops = await asyncio.gather(
                client.get_stints(session_key),
                client.get_laps(session_key),
                client.get_pit_stops(session_key),
            )
        return _json(analyse_tire_stints(stints, drop_in_laps(laps, pit_stops)))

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
            laps_a, laps_b, stints_a, stints_b, pit_stops = await asyncio.gather(
                client.get_laps(session_key, driver_a),
                client.get_laps(session_key, driver_b),
                client.get_stints(session_key, driver_a),
                client.get_stints(session_key, driver_b),
                client.get_pit_stops(session_key),
            )
        clean = drop_in_laps(laps_a + laps_b, pit_stops)
        laps_a = [lap for lap in clean if lap.get("driver_number") == driver_a]
        laps_b = [lap for lap in clean if lap.get("driver_number") == driver_b]
        return _json(compare_drivers(driver_a, laps_a, stints_a, driver_b, laps_b, stints_b))

    @mcp.tool()
    async def f1_quali_pace_prediction(
        year: int, last_n_rounds: int = 5, top_n: int = 10,
        include_sprint_qualifying: bool = False,
    ) -> str:
        """Rank drivers by qualifying pace over recent rounds of a season.

        Uses each round's qualifying session, takes each driver's single best
        clean lap, normalises it to a percentage gap from that session's
        fastest lap, then averages across rounds — a pace ranking, not a grid
        prediction (fuel load, track evolution and weather are ignored).

        Args:
            year: Season year (e.g. 2025).
            last_n_rounds: How many recent rounds to average (1–24, default 5).
            top_n: How many drivers to return (default 10).
            include_sprint_qualifying: Include Sprint Qualifying sessions.
                Sprint qualifying runs a different format and tyre rule, so it
                is excluded by default and marked per-session when included.
        """
        if not 1 <= last_n_rounds <= 24:
            return _json({"error": "last_n_rounds must be between 1 and 24"})

        async with OpenF1Client() as client:
            races = await client.get_sessions(year=year, session_type="Race")
            quali = await client.get_sessions(year=year, session_type="Qualifying")

            # OpenF1 session records carry no round number — only meeting_key.
            # Race weekends are ordered by their race date_start, then matched
            # to qualifying by meeting_key.
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            race_by_meeting: dict[str, Any] = {}
            for s in races:
                meeting = s.get("meeting_key")
                if meeting is None:
                    continue
                # Only completed rounds count: fetching laps for a future
                # session 404s and would fail the whole ranking mid-season.
                if (s.get("date_start") or "").replace("+00:00", "Z") > now:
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

            # Sprint weekends have both "Qualifying" and "Sprint Qualifying";
            # mixing them compares different car states, so regular qualifying
            # is the default and sprint qualifying is opt-in.
            allowed_names = {"Qualifying"}
            if include_sprint_qualifying:
                allowed_names |= {"Sprint Qualifying", "Sprint Shootout"}
            quali_sessions = [
                s for s in quali
                if s.get("meeting_key") in recent_meetings
                and s.get("session_name") in allowed_names
            ]
            quali_sessions.sort(key=lambda s: s.get("date_start") or "")

            fetchable = [s for s in quali_sessions if s.get("session_key") is not None]
            # Fetch laps concurrently: sequential awaits scale linearly with
            # last_n_rounds (up to 24 round-trips) and the client already
            # retries 429s with exponential backoff.
            lap_lists = await asyncio.gather(
                *(client.get_laps(s["session_key"]) for s in fetchable)
            )
            collected: list[dict] = []
            for session, laps in zip(fetchable, lap_lists, strict=True):
                location = session.get("location") or session.get("country_name") or str(session["session_key"])
                name = session.get("session_name")
                label = location if name == "Qualifying" else f"{location} ({name})"
                collected.append({"gp": label, "laps": laps})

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
            laps, pit_stops = await asyncio.gather(
                client.get_laps(session_key),
                client.get_pit_stops(session_key),
            )
        return _json(pace_consistency(drop_in_laps(laps, pit_stops)))

    @mcp.tool()
    async def f1_pace_chart(session_key: int, metric: str = "mean") -> str:
        """Unicode bar chart of per-driver race pace (mean/stdev/best/worst).

        Args:
            session_key: OpenF1 session key.
            metric: Which per-driver statistic to chart (default 'mean').
        """
        async with OpenF1Client() as client:
            laps, pit_stops = await asyncio.gather(
                client.get_laps(session_key),
                client.get_pit_stops(session_key),
            )
        return render_pace_chart(pace_consistency(drop_in_laps(laps, pit_stops)), metric=metric)

    @mcp.tool()
    async def f1_official_overtakes(session_key: int) -> str:
        """Official overtake log: who passed whom, times, head-to-head pairs.

        Authoritative where f1_overtake_timeline infers changes from position
        samples; use this when exact attribution matters.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            overtakes = await client.get_overtakes(session_key)
        return _json(summarize_official_overtakes(overtakes))

    @mcp.tool()
    async def f1_pit_stop_durations(session_key: int) -> str:
        """Measured pit stop durations (pit/stop/lane) per driver.

        Complements f1_pit_analysis, which infers stop laps from stint
        boundaries; this reports the timing the API measured.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            stops = await client.get_pit_stops(session_key)
        return _json(summarize_pit_stops(stops))

    @mcp.tool()
    async def f1_gap_evolution(
        session_key: int, driver_number: int, samples: int = 5
    ) -> str:
        """Evenly sampled gap-to-leader trend for one driver.

        Args:
            session_key: OpenF1 session key.
            driver_number: Driver number.
            samples: Number of points to return (default 5).
        """
        async with OpenF1Client() as client:
            intervals = await client.get_intervals(session_key, driver_number)
        return _json(gap_evolution(intervals, driver_number, samples))

    @mcp.tool()
    async def f1_session_classification(session_key: int) -> str:
        """Authoritative final classification: position, points, gap, dnf/dns/dsq.

        Args:
            session_key: OpenF1 session key.
        """
        async with OpenF1Client() as client:
            result = await client.get_session_result(session_key)
        return _json(result)

    @mcp.tool()
    async def f1_meetings(year: int, country: str = "") -> str:
        """Race weekend metadata for a season (names, circuits, dates).

        Args:
            year: Season year (e.g. 2026).
            country: Optional country filter (e.g. 'Italy').
        """
        async with OpenF1Client() as client:
            if country:
                meetings = await client.get_meetings(year=year, country_name=country)
            else:
                meetings = await client.get_meetings(year=year)
        return _json(meetings)

    @mcp.tool()
    async def f1_weekend_format(meeting_key: int) -> str:
        """Weekend session list and format (sprint vs conventional) for a meeting.

        Sprint weekends run Practice 1 → Sprint Qualifying → Sprint →
        Qualifying → Race; regular weekends run Practice 1–3 → Qualifying →
        Race.

        Args:
            meeting_key: OpenF1 meeting key (see f1_meetings).
        """
        async with OpenF1Client() as client:
            sessions = await client.get_sessions(meeting_key=meeting_key)
        return _json(identify_weekend_format(sessions))

    @mcp.tool()
    async def f1_sprint_grid_effect(meeting_key: int) -> str:
        """Sprint weekend classification and its Grand Prix grid implications.

        Reports the sprint result beside the qualifying result: since 2023,
        qualifying sets the Grand Prix grid and the sprint result stands alone.

        Args:
            meeting_key: OpenF1 meeting key (see f1_meetings).
        """
        async with OpenF1Client() as client:
            sessions = await client.get_sessions(meeting_key=meeting_key)
            sprint = next((s for s in sessions if s.get("session_name") == "Sprint"), None)
            quali = next((s for s in sessions if s.get("session_name") == "Qualifying"), None)
            if not sprint or not quali:
                return _json({"error": "not a sprint weekend", "meeting_key": meeting_key})

            sprint_result, quali_result = await asyncio.gather(
                client.get_session_result(sprint["session_key"]),
                client.get_session_result(quali["session_key"]),
            )
        return _json(attribute_sprint_grid(sprint_result, quali_result))
