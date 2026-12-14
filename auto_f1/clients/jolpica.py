"""Async client for the Jolpica-F1 API (successor to the retired Ergast API).

Docs: https://github.com/jolpica/jolpica-f1
Free, no API key required. Covers historical results, qualifying, standings,
lap times, pit stops, and sprint results from 1950 to the present.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

BASE_URL = "https://api.jolpi.ca/ergast/f1"
TIMEOUT = 30.0
MAX_RETRIES = 3
DEFAULT_PAGE_SIZE = 1000


def _num(value: Any) -> int | float | None:
    if value is None:
        return None
    try:
        f = float(value)
        return int(f) if f.is_integer() else f
    except (ValueError, TypeError):
        return None


class JolpicaClient:
    """Async client for Jolpica-F1's Ergast-compatible REST API."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout: float = TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=timeout, transport=transport)

    async def close(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET with exponential backoff for 429; other errors raise immediately."""
        url = f"/{path.lstrip('/')}"
        resp = await self._client.get(url, params=params or {})
        for attempt in range(MAX_RETRIES - 1):
            if resp.status_code != 429:
                break
            await asyncio.sleep(2**attempt)
            resp = await self._client.get(url, params=params or {})
        resp.raise_for_status()
        mrdata: dict[str, Any] = resp.json()["MRData"]
        if mrdata.get("status") == "error":
            raise ValueError(f"Jolpica API error: {mrdata.get('error') or mrdata}")
        return mrdata

    async def _races(self, path: str) -> list[dict[str, Any]]:
        data = await self._get(path)
        return data.get("RaceTable", {}).get("Races", [])

    async def get_results(self, year: int, round_: int) -> list[dict[str, Any]]:
        races = await self._races(f"{year}/{round_}/results.json")
        if not races:
            return []
        out = []
        for r in races[0].get("Results", []):
            drv = r.get("Driver", {})
            out.append({
                "position": _num(r.get("position")),
                "driver": drv.get("code") or drv.get("driverId"),
                "driver_name": f"{drv.get('givenName', '')} {drv.get('familyName', '')}".strip(),
                "team": r.get("Constructor", {}).get("name"),
                "grid": _num(r.get("grid")),
                "laps": _num(r.get("laps")),
                "status": r.get("status"),
                "time": (r.get("Time") or {}).get("time"),
                "points": _num(r.get("points")),
            })
        return out

    async def get_qualifying(self, year: int, round_: int) -> list[dict[str, Any]]:
        races = await self._races(f"{year}/{round_}/qualifying.json")
        if not races:
            return []
        out = []
        for r in races[0].get("QualifyingResults", []):
            drv = r.get("Driver", {})
            out.append({
                "position": _num(r.get("position")),
                "driver": drv.get("code") or drv.get("driverId"),
                "driver_name": f"{drv.get('givenName', '')} {drv.get('familyName', '')}".strip(),
                "team": r.get("Constructor", {}).get("name"),
                "q1": r.get("Q1"),
                "q2": r.get("Q2"),
                "q3": r.get("Q3"),
            })
        return out

    async def get_driver_standings(self, year: int, round_: int | None = None) -> list[dict[str, Any]]:
        path = f"{year}/driverStandings.json" if round_ is None else f"{year}/{round_}/driverStandings.json"
        data = await self._get(path)
        lists = data.get("StandingsTable", {}).get("StandingsLists", [])
        if not lists:
            return []
        return [
            {
                "position": _num(s.get("position")),
                "code": s.get("Driver", {}).get("code") or s.get("Driver", {}).get("driverId"),
                "team": (s.get("Constructors") or [{}])[0].get("name"),
                "points": _num(s.get("points")),
                "wins": _num(s.get("wins")),
            }
            for s in lists[-1].get("DriverStandings", [])
        ]

    async def get_constructor_standings(self, year: int, round_: int | None = None) -> list[dict[str, Any]]:
        path = f"{year}/constructorStandings.json" if round_ is None else f"{year}/{round_}/constructorStandings.json"
        data = await self._get(path)
        lists = data.get("StandingsTable", {}).get("StandingsLists", [])
        if not lists:
            return []
        return [
            {
                "position": _num(s.get("position")),
                "constructor": s.get("Constructor", {}).get("name"),
                "points": _num(s.get("points")),
                "wins": _num(s.get("wins")),
            }
            for s in lists[-1].get("ConstructorStandings", [])
        ]

    async def get_laps(
        self, year: int, round_: int, page_size: int = DEFAULT_PAGE_SIZE
    ) -> list[dict[str, Any]]:
        """Fetch all per-driver lap timings, following Ergast-style pagination."""
        timings: list[dict[str, Any]] = []
        offset = 0
        while True:
            data = await self._get(
                f"{year}/{round_}/laps.json",
                {"limit": page_size, "offset": offset},
            )
            total = int(data.get("total", 0))
            races = data.get("RaceTable", {}).get("Races", [])
            page_items = [
                {
                    "lap": _num(lap.get("number")),
                    "driver_id": t.get("driverId"),
                    "position": _num(t.get("position")),
                    "time": t.get("time"),
                    "status": t.get("status"),
                }
                for lap in (races[0].get("Laps", []) if races else [])
                for t in lap.get("Timings", [])
            ]
            timings.extend(page_items)
            if not page_items or offset + len(page_items) >= total:
                break
            offset += len(page_items)
        return timings

    async def get_pitstops(
        self, year: int, round_: int, page_size: int = DEFAULT_PAGE_SIZE
    ) -> list[dict[str, Any]]:
        """Fetch all pit stops (a single round can exceed the default 30-row page)."""
        stops: list[dict[str, Any]] = []
        offset = 0
        while True:
            data = await self._get(
                f"{year}/{round_}/pitstops.json",
                {"limit": page_size, "offset": offset},
            )
            total = int(data.get("total", 0))
            races = data.get("RaceTable", {}).get("Races", [])
            page_items = [
                {
                    "driver_id": p.get("driverId"),
                    "lap": _num(p.get("lap")),
                    "stop": _num(p.get("stop")),
                    "time": p.get("time"),
                    "duration": _num(p.get("duration")),
                }
                for p in (races[0].get("PitStops", []) if races else [])
            ]
            stops.extend(page_items)
            if not page_items or offset + len(page_items) >= total:
                break
            offset += len(page_items)
        return stops

    async def get_sprint_results(self, year: int, round_: int) -> list[dict[str, Any]]:
        races = await self._races(f"{year}/{round_}/sprint.json")
        if not races:
            return []
        out = []
        for r in races[0].get("SprintResults", []):
            drv = r.get("Driver", {})
            out.append({
                "position": _num(r.get("position")),
                "driver": drv.get("code") or drv.get("driverId"),
                "driver_name": f"{drv.get('givenName', '')} {drv.get('familyName', '')}".strip(),
                "team": r.get("Constructor", {}).get("name"),
                "grid": _num(r.get("grid")),
                "laps": _num(r.get("laps")),
                "status": r.get("status"),
                "time": (r.get("Time") or {}).get("time"),
                "points": _num(r.get("points")),
            })
        return out
