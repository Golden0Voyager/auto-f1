"""Tests for the Roadmap features: pace prediction, weekend compare, charts, report insights."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import fastf1
import pandas as pd
import pytest
from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import (
    compare_driver_weekend,
    pace_consistency,
    predict_quali_pace,
    render_pace_chart,
)


def _lap(driver, duration, lap=1, **extra):
    return {"driver_number": driver, "lap_number": lap, "lap_duration": duration, **extra}


# ─────────────────────── predict_quali_pace ───────────────────────


def test_predict_quali_pace_normalises_across_circuits():
    """Monaco (75s) and Monza (90s) must not be averaged as absolute times."""
    sessions = [
        {"gp": "Slow", "laps": [_lap(1, 75.0), _lap(44, 76.5)]},
        {"gp": "Fast", "laps": [_lap(1, 90.0), _lap(44, 90.0)]},
    ]
    result = predict_quali_pace(sessions)
    assert result["sessions"] == 2 and result["drivers_ranked"] == 2
    # #1: 0% and 0% → 0. #44: (1.5/75)*100 = 2.0% and 0% → 1.0%.
    assert result["ranking"][0]["driver_number"] == 1
    assert result["ranking"][0]["mean_gap_pct"] == 0.0
    assert result["ranking"][1]["mean_gap_pct"] == 1.0
    assert result["ranking"][1]["best_laps"] == {"Slow": 76.5, "Fast": 90.0}
    assert "comparable across circuits" in result["metric"]


def test_predict_quali_pace_excludes_pit_laps_and_handles_single_session():
    sessions = [{"gp": "A", "laps": [
        _lap(1, 200.0, is_pit_in_lap=True),
        _lap(1, 90.0),
        _lap(2, 91.0),
    ]}]
    result = predict_quali_pace(sessions, top_n=1)
    assert result["ranking"][0]["driver_number"] == 1
    assert result["ranking"][0]["spread_pct"] is None  # only one session
    assert result["ranking"][0]["mean_gap_pct"] == 0.0
    assert len(result["ranking"]) == 1


def test_predict_quali_pace_skips_session_without_clean_laps():
    result = predict_quali_pace([
        {"gp": "A", "laps": []},
        {"gp": "B", "laps": [_lap(1, 90.0)]},
    ])
    assert result["sessions"] == 2  # call counted, but A contributed nothing
    assert result["ranking"][0]["best_laps"] == {"B": 90.0}


def test_predict_quali_pace_empty():
    result = predict_quali_pace([])
    assert result["ranking"] == [] and result["drivers_ranked"] == 0


def test_predict_quali_pace_ignores_laps_without_driver():
    result = predict_quali_pace([{"gp": "A", "laps": [{"lap_duration": 90.0}]}])
    assert result["ranking"] == []


# ─────────────────────── compare_driver_weekend ───────────────────────


def test_compare_driver_weekend_deltas_across_sessions():
    sessions = [
        {"session": "FP1", "laps": [_lap(1, 92.0), _lap(1, 95.0), _lap(1, 96.0)]},
        {"session": "Q", "laps": [_lap(1, 90.0), _lap(1, 91.0)]},
        {"session": "R", "laps": [_lap(1, 93.0), _lap(1, 94.0)]},
    ]
    result = compare_driver_weekend(1, sessions)
    fp1, quali, race = result["sessions"]
    assert fp1 == {"session": "FP1", "laps": 3, "best_lap": 92.0, "median_lap": 95.0,
                   "delta_vs_previous_session": None}
    assert quali["best_lap"] == 90.0
    assert quali["delta_vs_previous_session"] == -2.0
    assert quali["median_lap"] == 90.5  # even count → averaged middle
    assert race["delta_vs_previous_session"] == 3.0
    assert result["driver_number"] == 1


def test_compare_driver_weekend_no_laps_for_driver():
    result = compare_driver_weekend(1, [{"session": "FP1", "laps": [_lap(2, 90.0)]}])
    entry = result["sessions"][0]
    assert entry["laps"] == 0 and entry["best_lap"] is None
    assert entry["median_lap"] is None and entry["delta_vs_previous_session"] is None


# ─────────────────────── pace_consistency ───────────────────────


def test_pace_consistency_stats():
    laps = [_lap(1, 90.0), _lap(1, 92.0), _lap(1, 94.0), _lap(2, 91.0)]
    result = pace_consistency(laps)
    assert result[1]["laps"] == 3
    assert result[1]["mean"] == 92.0
    assert result[1]["best"] == 90.0 and result[1]["worst"] == 94.0
    assert result[1]["worst_gap"] == 4.0
    assert result[1]["stdev"] > 0
    assert result[2]["laps"] == 1 and result[2]["stdev"] == 0.0


def test_pace_consistency_skips_pit_laps_and_missing_driver():
    result = pace_consistency([
        _lap(1, 200.0, is_pit_out_lap=True),
        _lap(1, 90.0),
        {"lap_number": 1, "lap_duration": 80.0},
    ])
    assert list(result) == [1]
    assert result[1]["laps"] == 1


# ─────────────────────── render_pace_chart ───────────────────────


def test_render_pace_chart_bars_and_gaps():
    chart = render_pace_chart({"VER": {"mean": 90.0}, "HAM": {"mean": 91.0}, "LEC": {"mean": 92.0}})
    lines = chart.splitlines()
    assert "VER" in lines[1] and "HAM" in lines[2] and "LEC" in lines[3]
    assert lines[1].count("█") > lines[3].count("█")
    assert "+1.000" in lines[2] and "+2.000" in lines[3]


def test_render_pace_chart_all_equal_and_missing_metric():
    equal = render_pace_chart({"A": {"mean": 90.0}, "B": {"mean": 90.0}})
    assert equal.count("█") > 0
    assert render_pace_chart({}) == "No data for metric 'mean'."
    assert "No data" in render_pace_chart({"A": {"stdev": 1.0}}, metric="mean")


# ─────────────────────── MCP tool wrappers ───────────────────────


def _tool_fn(module_name, name):
    from auto_f1.tools import analysis_tools, fastf1_tools

    module = {"analysis": analysis_tools, "fastf1": fastf1_tools}[module_name]
    mcp = FastMCP("test")
    module.register(mcp)
    for tool in mcp._tool_manager._tools.values():
        if tool.name == name:
            return tool.fn
    raise KeyError(name)


def _patched_client(mock_client):
    patcher = patch("auto_f1.tools.analysis_tools.OpenF1Client")
    cls = patcher.start()
    cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    cls.return_value.__aexit__ = AsyncMock(return_value=False)
    return patcher


@pytest.mark.asyncio
async def test_f1_quali_pace_prediction_tool():
    fn = _tool_fn("analysis", "f1_quali_pace_prediction")
    client = AsyncMock()
    client.get_sessions = AsyncMock(side_effect=lambda **filters: (
        [
            {"meeting_key": 1, "date_start": "2025-03-01T00:00:00+00:00"},
            {"meeting_key": 2, "date_start": "2025-04-01T00:00:00+00:00"},
            {"meeting_key": 3, "date_start": "2025-05-01T00:00:00+00:00"},
        ]
        if filters.get("session_type") == "Race"
        else [
            # Older weekend: outside the last 2, must be ignored.
            {"meeting_key": 1, "session_key": 11, "location": "Monza",
             "session_name": "Qualifying", "date_start": "2025-02-28T00:00:00+00:00"},
            {"meeting_key": 2, "session_key": 22, "country_name": "Spa",
             "session_name": "Qualifying", "date_start": "2025-03-31T00:00:00+00:00"},
            # Most recent weekend: sprint format, regular qualifying must be
            # counted while the sprint session is ignored.
            {"meeting_key": 3, "session_key": 33, "location": "Sakhir",
             "session_name": "Qualifying", "date_start": "2025-04-30T00:00:00+00:00"},
            {"meeting_key": 3, "session_key": 34, "location": "Sakhir",
             "session_name": "Sprint Qualifying", "date_start": "2025-05-02T00:00:00+00:00"},
        ]
    ))
    client.get_laps = AsyncMock(return_value=[_lap(1, 90.0), _lap(44, 91.0)])
    patcher = _patched_client(client)
    try:
        result = json.loads(await fn(2025, last_n_rounds=2, top_n=1))
    finally:
        patcher.stop()
    assert result["sessions"] == 2 and len(result["ranking"]) == 1
    # Only the two most recent race weekends, regular qualifying only.
    assert result["ranking"][0]["best_laps"] == {"Spa": 90.0, "Sakhir": 90.0}
    assert client.get_laps.await_count == 2  # sprint qualifying not fetched


@pytest.mark.asyncio
async def test_f1_quali_pace_prediction_skips_sessions_without_key():
    fn = _tool_fn("analysis", "f1_quali_pace_prediction")
    client = AsyncMock()
    client.get_sessions = AsyncMock(side_effect=lambda **filters: (
        [{"meeting_key": 1, "date_start": "2025-03-01T00:00:00+00:00"}, {"meeting_key": None}]
        if filters.get("session_type") == "Race"
        else [{"meeting_key": 1, "session_key": None, "session_name": "Qualifying"}]
    ))
    client.get_laps = AsyncMock(return_value=[])
    patcher = _patched_client(client)
    try:
        result = json.loads(await fn(2025))
    finally:
        patcher.stop()
    assert result["ranking"] == []


@pytest.mark.asyncio
async def test_f1_pace_consistency_tool():
    fn = _tool_fn("analysis", "f1_pace_consistency")
    patcher = _patched_client(AsyncMock(get_laps=AsyncMock(return_value=[_lap(1, 90.0)])))
    try:
        result = json.loads(await fn(123))
    finally:
        patcher.stop()
    assert result["1"]["laps"] == 1


@pytest.mark.asyncio
async def test_f1_pace_chart_tool():
    fn = _tool_fn("analysis", "f1_pace_chart")
    patcher = _patched_client(AsyncMock(get_laps=AsyncMock(return_value=[_lap(1, 90.0)])))
    try:
        result = await fn(123)
    finally:
        patcher.stop()
    assert "1" in result and "90.000" in result


@pytest.mark.asyncio
async def test_f1_driver_weekend_compare_tool():
    fn = _tool_fn("fastf1", "f1_driver_weekend_compare")
    sessions = [{"session": "Q", "laps": [_lap("VER", 90.0)]}]
    with patch("auto_f1.tools.fastf1_tools.fastf1_client") as client:
        client.get_weekend_driver_laps.return_value = sessions
        result = json.loads(await fn(2024, "Monza", "VER"))
    assert result["driver_number"] == "VER"
    assert result["sessions"][0]["best_lap"] == 90.0
    assert result["sessions"][0]["laps"] == 1


# ─────────────────────── FastF1 weekend collector ───────────────────────


def test_get_weekend_driver_laps_surfaces_load_failure_and_skips_empty():
    """A failed upstream load must be reported, never silently dropped."""
    from auto_f1.clients import fastf1_client

    good = MagicMock()
    good.laps.pick_driver.return_value = pd.DataFrame([
        {"DriverNumber": "1", "LapNumber": 1, "LapTime": pd.Timedelta(seconds=90.0),
         "Compound": "SOFT", "PitInTime": None, "PitOutTime": pd.NaT},
    ])
    unloaded = MagicMock()
    type(unloaded).laps = property(
        lambda _self: (_ for _ in ()).throw(
            fastf1.exceptions.DataNotLoadedError("not loaded")
        )
    )
    empty = MagicMock()
    empty.laps.pick_driver.return_value = pd.DataFrame()

    def fake_get_session(_year, _gp, name):
        if name == "FP1":
            raise KeyError("not available")
        if name == "FP2":
            return unloaded
        return empty if name == "FP3" else good

    with patch.object(fastf1_client.fastf1, "get_session", side_effect=fake_get_session):
        collected = fastf1_client.get_weekend_driver_laps(
            2024, "Monza", "VER", session_names=("FP1", "FP2", "FP3", "Q")
        )
    assert [c["session"] for c in collected] == ["FP1", "FP2", "Q"]
    assert "KeyError" in collected[0]["error"]
    assert collected[1]["error"] == "lap data unavailable upstream"
    assert collected[1]["laps"] == []
    lap = collected[2]["laps"][0]
    assert lap["lap_duration"] == 90.0 and lap["is_pit_in_lap"] is False


def test_get_weekend_driver_laps_handles_missing_laptime():
    from auto_f1.clients import fastf1_client

    session = MagicMock()
    session.laps.pick_driver.return_value = pd.DataFrame([
        {"DriverNumber": "1", "LapNumber": 1, "LapTime": pd.NaT,
         "Compound": "MEDIUM", "PitInTime": pd.Timedelta(seconds=1), "PitOutTime": pd.NaT},
    ])
    with patch.object(fastf1_client.fastf1, "get_session", return_value=session):
        collected = fastf1_client.get_weekend_driver_laps(
            2024, "Monza", "VER", session_names=("Q",)
        )
    lap = collected[0]["laps"][0]
    assert lap["lap_duration"] is None
    assert lap["is_pit_in_lap"] is True and lap["is_pit_out_lap"] is False


def test_compare_driver_weekend_propagates_session_error():
    result = compare_driver_weekend(
        "VER", [{"session": "Q", "laps": [], "error": "lap data unavailable upstream"}]
    )
    entry = result["sessions"][0]
    assert entry["laps"] == 0 and entry["error"] == "lap data unavailable upstream"
