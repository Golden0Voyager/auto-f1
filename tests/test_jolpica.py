"""Tests for the Jolpica-F1 (Ergast successor) archive client and tools."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from auto_f1.clients.jolpica import JolpicaClient
from auto_f1.tools import jolpica_tools


def _mrdata(**extra: Any) -> dict[str, Any]:
    return {"MRData": {"xmlns": "", "series": "f1", "limit": "1000", "offset": "0", "total": "1", **extra}}


def _race(**extra: Any) -> dict[str, Any]:
    return {
        "season": "2019", "round": "4", "raceName": "Azerbaijan Grand Prix",
        "Circuit": {"circuitId": "baku", "circuitName": "Baku City Circuit", "Location": {"locality": "Baku", "country": "Azerbaijan"}},
        **extra,
    }


def _client(handler: httpx.MockTransport | Any) -> JolpicaClient:
    return JolpicaClient(transport=handler)


# ─────────────────────── Client: results / qualifying / standings ───────────────────────


@pytest.mark.asyncio
async def test_results_returns_compact_records():
    payload = _mrdata(RaceTable={"season": "2019", "round": "4", "Races": [_race(
        Results=[{
            "position": "1", "positionText": "1", "points": "25", "Driver": {"permanentNumber": "44", "code": "HAM", "givenName": "Lewis", "familyName": "Hamilton"},
            "Constructor": {"constructorId": "mercedes", "name": "Mercedes"}, "grid": "1", "laps": "51",
            "status": "Finished", "Time": {"time": "1:37:38.212"},
        }]
    )]})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as c:
        rows = await c.get_results(2019, 4)
    assert rows[0]["driver"] == "HAM" and rows[0]["team"] == "Mercedes"
    assert rows[0]["position"] == 1 and rows[0]["points"] == 25.0
    assert rows[0]["time"] == "1:37:38.212" and rows[0]["laps"] == 51


@pytest.mark.asyncio
async def test_qualifying_returns_session_times():
    payload = _mrdata(RaceTable={"season": "2019", "round": "4", "Races": [_race(
        QualifyingResults=[{
            "position": "1", "Driver": {"code": "BOT", "givenName": "Valtteri", "familyName": "Bottas"},
            "Constructor": {"name": "Mercedes"}, "Q1": "1:42.2", "Q2": "1:41.0", "Q3": "1:40.5",
        }]
    )]})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as c:
        rows = await c.get_qualifying(2019, 4)
    assert rows[0]["q3"] == "1:40.5" and rows[0]["q1"] == "1:42.2"


@pytest.mark.asyncio
async def test_driver_and_constructor_standings():
    drivers_payload = _mrdata(StandingsTable={"StandingsLists": [{
        "season": "2019", "round": "21",
        "DriverStandings": [{"position": "1", "points": "413", "wins": "11", "Driver": {"code": "HAM"}, "Constructors": [{"name": "Mercedes"}]}],
    }]})
    teams_payload = _mrdata(StandingsTable={"StandingsLists": [{
        "season": "2019", "round": "21",
        "ConstructorStandings": [{"position": "1", "points": "739", "wins": "15", "Constructor": {"name": "Mercedes"}}],
    }]})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=teams_payload if "constructorStandings" in req.url.path else drivers_payload))) as c:
        d = await c.get_driver_standings(2019)
        t = await c.get_constructor_standings(2019)
    assert d[0] == {"position": 1, "code": "HAM", "team": "Mercedes", "points": 413.0, "wins": 11}
    assert t[0] == {"position": 1, "constructor": "Mercedes", "points": 739.0, "wins": 15}


@pytest.mark.asyncio
async def test_laps_flattens_timings_and_paginates():
    page1 = _mrdata(total="2", RaceTable={"season": "2024", "round": "1", "Races": [_race(
        season="2024", round="1", Laps=[{"number": "1", "Timings": [{"driverId": "ver", "position": "1", "time": "1:35.0"}]}]
    )]})
    page2 = _mrdata(total="2", offset="1", RaceTable={"season": "2024", "round": "1", "Races": [_race(
        season="2024", round="1", Laps=[{"number": "2", "Timings": [{"driverId": "ham", "position": "2", "time": "1:36.0", "status": "+1.2s"}]}]
    )]})
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.query.decode())
        return httpx.Response(200, json=page2 if "offset=1" in req.url.query.decode() else page1)

    async with _client(httpx.MockTransport(handler)) as c:
        rows = await c.get_laps(2024, 1, page_size=1)
    assert [r["lap"] for r in rows] == [1, 2]
    assert rows[1] == {"lap": 2, "driver_id": "ham", "position": 2, "time": "1:36.0", "status": "+1.2s"}
    assert any("offset=1" in q for q in calls)


@pytest.mark.asyncio
async def test_pitstops_and_sprint_results():
    payload = _mrdata(RaceTable={"season": "2023", "round": "3", "Races": [_race(
        PitStops=[{"driverId": "alo", "lap": "18", "stop": "1", "time": "15:02:11", "duration": "2.3"}],
        SprintResults=[{"position": "1", "Driver": {"code": "PER"}, "status": "Finished", "Time": {"time": "29:50.0"}, "laps": "24"}],
    )]})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as c:
        stops = await c.get_pitstops(2023, 3)
        sprints = await c.get_sprint_results(2023, 3)
    assert stops[0] == {"driver_id": "alo", "lap": 18, "stop": 1, "time": "15:02:11", "duration": 2.3}
    assert sprints[0]["driver"] == "PER" and sprints[0]["position"] == 1


@pytest.mark.asyncio
async def test_empty_races_returns_empty_list():
    payload = _mrdata(total="0", RaceTable={"season": "2023", "round": "1", "Races": []})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as c:
        assert await c.get_sprint_results(2023, 1) == []


@pytest.mark.asyncio
async def test_api_error_status_is_not_treated_as_data():
    payload = {"MRData": {"status": "error", "error": "Invalid season"}}
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as c:
        with pytest.raises(ValueError, match="Invalid season"):
            await c.get_results(9999, 1)


# ─────────────────────── MCP tool wrappers ───────────────────────


def _tool(name):
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("t")
    jolpica_tools.register(mcp)
    return {t.name: t.fn for t in mcp._tool_manager._tools.values()}[name]


def _patched(handler):
    from unittest.mock import patch
    return patch.object(jolpica_tools, "JolpicaClient", lambda *a, **k: _client(handler))


@pytest.mark.asyncio
async def test_standings_tool_rejects_unknown_kind():
    out = json.loads(await _tool("f1_archive_standings")(2019, kind="teams"))
    assert "error" in out


@pytest.mark.asyncio
async def test_laps_tool_bounds_and_filters_driver():
    laps = [{"number": str(i), "Timings": [{"driverId": "ham", "position": "1", "time": f"1:{i}.0"}, {"driverId": "ver", "position": "2", "time": f"1:{i}.1"}]} for i in range(1, 5)]
    payload = _mrdata(RaceTable={"season": "2024", "round": "1", "Races": [_race(season="2024", round="1", Laps=laps)]})
    with _patched(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))):
        d = json.loads(await _tool("f1_archive_laps")(2024, 1, driver_id="ham", limit=2))
    assert len(d["laps"]) == 2 and d["total"] == 4 and d["truncated"] is True
    assert all(r["driver_id"] == "ham" for r in d["laps"])


@pytest.mark.asyncio
async def test_sprint_tool_marks_unavailable_rounds():
    payload = _mrdata(total="0", RaceTable={"season": "2023", "round": "1", "Races": []})
    with _patched(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))):
        d = json.loads(await _tool("f1_archive_sprint")(2023, 1))
    assert d["available"] is False


@pytest.mark.asyncio
async def test_empty_races_for_results_qualifying_standings_pitstops():
    empty = _mrdata(total="0", RaceTable={"Races": []}, StandingsTable={"StandingsLists": []})
    async with _client(httpx.MockTransport(lambda req: httpx.Response(200, json=empty))) as c:
        assert await c.get_results(2020, 1) == []
        assert await c.get_qualifying(2020, 1) == []
        assert await c.get_driver_standings(2020) == []
        assert await c.get_constructor_standings(2020) == []
        assert await c.get_pitstops(2020, 1) == []
        assert await c.get_sprint_results(2020, 1) == []


@pytest.mark.asyncio
async def test_archive_tool_passthroughs():
    res = _mrdata(RaceTable={"Races": [_race(Results=[{"position": "1", "Driver": {"code": "HAM"}, "points": "25"}])]})
    qual = _mrdata(RaceTable={"Races": [_race(QualifyingResults=[{"position": "1", "Driver": {"code": "BOT"}, "Q3": "1:40.0"}])]})
    st = _mrdata(StandingsTable={"StandingsLists": [{"DriverStandings": [{"position": "1", "points": "25"}], "ConstructorStandings": [{"position": "1", "points": "25"}]}]})
    stops = _mrdata(RaceTable={"Races": [_race(PitStops=[{"driverId": "ham", "lap": "10", "duration": "2.1"}])]})
    def h(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if "qualifying" in p:
            return httpx.Response(200, json=qual)
        if "driverStandings" in p or "constructorStandings" in p:
            return httpx.Response(200, json=st)
        if "pitstops" in p:
            return httpx.Response(200, json=stops)
        return httpx.Response(200, json=res)
    with _patched(httpx.MockTransport(h)):
        assert len(json.loads(await _tool("f1_archive_results")(2019, 4))) == 1
        assert len(json.loads(await _tool("f1_archive_qualifying")(2019, 4))) == 1
        assert len(json.loads(await _tool("f1_archive_standings")(2019, kind="drivers"))) == 1
        assert len(json.loads(await _tool("f1_archive_standings")(2019, kind="constructors"))) == 1
        assert len(json.loads(await _tool("f1_archive_pitstops")(2019, 4))) == 1


@pytest.mark.asyncio
async def test_laps_tool_empty_and_unfiltered():
    payload = _mrdata(RaceTable={"Races": [_race(Laps=[{"number": "1", "Timings": [{"driverId": "ham", "time": "1:30.0"}]}])]})
    with _patched(httpx.MockTransport(lambda req: httpx.Response(200, json=payload))):
        d = json.loads(await _tool("f1_archive_laps")(2024, 1))
        e = json.loads(await _tool("f1_archive_laps")(2024, 1, driver_id="nobody"))
    assert d["total"] == 1 and d["truncated"] is False
    assert e["total"] == 0 and e["laps"] == []


@pytest.mark.asyncio
async def test_429_is_retried_then_succeeds(monkeypatch):
    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr("auto_f1.clients.jolpica.asyncio.sleep", _no_sleep)
    calls = {"n": 0}
    good = _mrdata(RaceTable={"Races": []})
    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 2:
            return httpx.Response(429, json={})
        return httpx.Response(200, json=good)
    async with _client(httpx.MockTransport(handler)) as c:
        assert await c.get_results(2020, 1) == []
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_num_tolerates_garbage_and_missing():
    from auto_f1.clients.jolpica import _num
    assert _num("12") == 12 and _num("2.5") == 2.5
    assert _num(None) is None and _num("abc") is None and _num({}) is None


@pytest.mark.asyncio
async def test_http_error_propagates():
    async with _client(httpx.MockTransport(lambda req: httpx.Response(500))) as c:
        with pytest.raises(httpx.HTTPStatusError):
            await c.get_results(2020, 1)


@pytest.mark.asyncio
async def test_pitstops_paginates_beyond_default_30():
    def make_page(count, offset):
        return _mrdata(total="35", offset=str(offset), RaceTable={"Races": [_race(
            PitStops=[{"driverId": "ham", "lap": str(i), "duration": "2.0"} for i in range(count)]
        )]})
    def h(req: httpx.Request) -> httpx.Response:
        q = req.url.query.decode()
        return httpx.Response(200, json=make_page(30, 0) if "offset=30" not in q else make_page(5, 30))
    async with _client(httpx.MockTransport(h)) as c:
        stops = await c.get_pitstops(2024, 1, page_size=30)
    assert len(stops) == 35
