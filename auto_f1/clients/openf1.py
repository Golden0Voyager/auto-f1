"""OpenF1 API client — real-time and historical F1 data.

Docs: https://openf1.org/docs
Base URL: https://api.openf1.org/v1
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx

BASE_URL = "https://api.openf1.org/v1"
SPRINT_SESSION_NAMES = ("Sprint", "Sprint Qualifying", "Sprint Shootout")
TIMEOUT = 15.0
MAX_RETRIES = 3
RETRY_DELAY = 1.0  # 秒


def is_grand_prix(session: dict) -> bool:
    """True for a Grand Prix race, false for a Sprint.

    OpenF1 types sprints as ``session_type="Race"`` as well; only
    ``session_name`` distinguishes them ("Race" vs "Sprint").
    """
    return (
        session.get("session_type") == "Race"
        and session.get("session_name") == "Race"
    )



class OpenF1Client:
    """Async client for the OpenF1 API."""

    def __init__(self, base_url: str = BASE_URL, timeout: float = TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def close(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    # ── Core endpoints ──────────────────────────────────────────────

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> list[dict]:
        """GET request with retry logic for rate limiting."""
        for attempt in range(MAX_RETRIES):
            resp = await self._client.get(path, params=params or {})

            # 速率限制：指数退避重试；最后一次 429 落到 raise_for_status 抛出
            if resp.status_code == 429 and attempt < MAX_RETRIES - 1:
                retry_after = float(resp.headers.get("Retry-After", RETRY_DELAY))
                await asyncio.sleep(retry_after * (2 ** attempt))
                continue

            resp.raise_for_status()
            return resp.json()

        raise RuntimeError("unreachable")  # pragma: no cover

    # Sessions

    async def get_sessions(self, **filters) -> list[dict]:
        """Get session info (practice, qualifying, race, sprint).

        Filters: year, country_name, session_type, session_key, etc.
        """
        return await self._get("/sessions", filters)

    async def get_current_session(self) -> dict | None:
        """Get the most recent / ongoing session."""
        sessions = await self._get("/sessions", {"session_key": "latest"})
        return sessions[0] if sessions else None

    # Drivers

    async def get_drivers(self, session_key: int | str) -> list[dict]:
        """Get driver list for a session."""
        return await self._get("/drivers", {"session_key": session_key})

    # Positions

    async def get_positions(self, session_key: int | str, driver_number: int | None = None) -> list[dict]:
        """Get position data (historical position changes)."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/position", params)

    # Laps

    async def get_laps(self, session_key: int | str, driver_number: int | None = None) -> list[dict]:
        """Get lap data for a session.

        Returns: lap_number, lap_duration, duration_sector_1/2/3,
        is_pit_out_lap, i1_speed, etc.
        """
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/laps", params)

    # Car data (telemetry)

    async def get_car_data(
        self,
        session_key: int | str,
        driver_number: int,
        speed_min: int | None = None,
    ) -> list[dict]:
        """Get high-frequency car telemetry (~3.7 Hz).

        Returns: speed, throttle, brake, rpm, n_gear, drs, date.
        """
        params: dict[str, Any] = {
            "session_key": session_key,
            "driver_number": driver_number,
        }
        if speed_min is not None:
            params[f"speed>={speed_min}"] = ""
        return await self._get("/car_data", params)

    # Stints (tire strategy)

    async def get_stints(self, session_key: int | str, driver_number: int | None = None) -> list[dict]:
        """Get stint data (tire compound, tire age, lap start/end)."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/stints", params)

    # Team radio

    async def get_team_radio(self, session_key: int | str, driver_number: int | None = None) -> list[dict]:
        """Get team radio audio clip metadata."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/team_radio", params)

    # Race control messages

    async def get_race_control(self, session_key: int | str) -> list[dict]:
        """Get Race Control messages (flags, safety car, VSC, penalties)."""
        return await self._get("/race_control", {"session_key": session_key})

    # Weather

    async def get_weather(self, session_key: int | str) -> list[dict]:
        """Get weather data for a session."""
        return await self._get("/weather", {"session_key": session_key})

    # Meetings

    async def get_meetings(self, year: int | None = None, **filters: Any) -> list[dict]:
        """Get race weekend metadata (name, circuit, country, image).

        Empty filter values are dropped: OpenF1 rejects ``country_name=`` with
        a 400 ("No valid operator found"), so forwarding a caller's blank
        default would break the unfiltered query.
        """
        params = {k: v for k, v in filters.items() if v not in (None, "")}
        if year is not None:
            params["year"] = year
        return await self._get("/meetings", params)

    # Overtakes — official steward/sensor-logged position changes

    async def get_overtakes(
        self, session_key: int | str, driver_number: int | None = None
    ) -> list[dict]:
        """Get official overtake records (overtaking/overtaken driver, position).

        More reliable than inferring position changes: two drivers can swap in
        the same sample window, which a position delta cannot attribute.
        """
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["overtaking_driver_number"] = driver_number
        return await self._get("/overtakes", params)

    # Pit stops — measured durations, not inferred lap numbers

    async def get_pit_stops(
        self, session_key: int | str, driver_number: int | None = None
    ) -> list[dict]:
        """Get pit stop records with lane/pit/stop durations in seconds."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/pit", params)

    # Intervals — live gap to leader and to the car ahead

    async def get_intervals(
        self, session_key: int | str, driver_number: int | None = None
    ) -> list[dict]:
        """Get gap-to-leader and interval (gap to car ahead) samples."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        return await self._get("/intervals", params)

    # Session results — authoritative classification

    async def get_session_result(self, session_key: int | str) -> list[dict]:
        """Get final classification: position, points, gap, dnf/dns/dsq flags."""
        return await self._get("/session_result", {"session_key": session_key})

    # Championship standings

    async def get_championship_drivers(self, session_key: int | str = "latest") -> list[dict]:
        """Get driver championship standings."""
        return await self._get("/championship_drivers", {"session_key": session_key})

    async def get_championship_teams(self, session_key: int | str = "latest") -> list[dict]:
        """Get constructor championship standings."""
        return await self._get("/championship_teams", {"session_key": session_key})

    # ── Convenience helpers ─────────────────────────────────────────

    async def get_latest_race_session(self) -> dict | None:
        """Find the most recent Grand Prix race of the current/last season.

        Sprints are typed ``session_type="Race"`` too, so they must be filtered
        by ``session_name`` or a sprint weekend's race gets shadowed.
        """
        year = datetime.now(UTC).year
        for candidate_year in (year, year - 1):
            sessions = await self.get_sessions(year=candidate_year, session_type="Race")
            races = [s for s in sessions if is_grand_prix(s)]
            if races:
                races.sort(key=lambda s: s.get("date_start", ""), reverse=True)
                return races[0]
        return None

    async def get_next_race(self) -> dict | None:
        """Get next upcoming race session (checks current year, then the next)."""
        # OpenF1 returns timestamps like "...+00:00"; normalize to "...Z" so
        # comparisons against our "Z"-suffixed `now` stay lexicographic.
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        year = datetime.now(UTC).year
        for candidate_year in (year, year + 1):
            sessions = await self.get_sessions(year=candidate_year, session_type="Race")
            # Sprints share session_type="Race"; only the Grand Prix counts as
            # "the next race".
            races = [s for s in sessions if is_grand_prix(s)]
            for s in sorted(races, key=lambda x: x.get("date_start", "").replace("+00:00", "Z")):
                date_start = (s.get("date_start") or "").replace("+00:00", "Z")
                if date_start > now:
                    return s
        return None
