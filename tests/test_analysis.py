"""Tests for auto_f1.analysis pure functions and analysis_tools wrappers."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from mcp.server.fastmcp import FastMCP

from auto_f1.analysis import (
    analyse_tire_stints,
    best_sectors,
    compare_drivers,
    compute_overtakes,
    downsample,
    drop_in_laps,
    render_pace_chart,
)


def _laps(driver, durations, start=1):
    return [
        {"driver_number": driver, "lap_number": start + i, "lap_duration": d}
        for i, d in enumerate(durations)
    ]


# ─────────────────────── downsample ───────────────────────


def test_downsample_unchanged_within_limit_and_nonpositive():
    assert downsample([1, 2, 3], 5) == [1, 2, 3]
    assert downsample([1, 2], 0) == [1, 2]


def test_downsample_single_keeps_last():
    assert downsample([1, 2, 3], 1) == [3]


def test_downsample_evenly_spread_includes_endpoints():
    out = downsample(list(range(101)), 11)
    assert len(out) == 11 and out[0] == 0 and out[-1] == 100


# ─────────────────────── compute_overtakes ───────────────────────


def test_compute_overtakes_gain_loss_and_baseline():
    positions = [
        {"driver_number": 1, "position": 3, "date": "t1"},
        {"driver_number": 1, "position": 1, "date": "t2"},
        {"driver_number": 1, "position": 2, "date": "t3"},
        {"driver_number": 2, "position": 2, "date": "t1"},
    ]
    result = compute_overtakes(positions)
    assert result["total_position_changes"] == 2
    assert result["per_driver"][1] == {"gained": 1, "lost": 1}
    assert result["per_driver"][2] == {"gained": 0, "lost": 0}
    assert result["events"][0]["from"] == 3 and result["events"][0]["to"] == 1


def test_compute_overtakes_empty_and_missing_fields():
    assert compute_overtakes([])["total_position_changes"] == 0
    result = compute_overtakes([
        {"driver_number": None, "position": 1, "date": "t1"},
        {"position": 2, "date": "t2"},
        {"driver_number": 1, "date": "t3"},
    ])
    assert result["per_driver"] == {}


# ─────────────────────── analyse_tire_stints ───────────────────────


def test_analyse_tire_stints_degradation_and_pit_stop():
    stints = [
        {"driver_number": 1, "compound": "Soft", "lap_start": 1, "lap_end": 10, "tyre_age_at_start": 0},
        {"driver_number": 1, "compound": "Medium", "lap_start": 11, "lap_end": 20, "tyre_age_at_start": 4},
    ]
    laps = (
        _laps(1, [90, 90, 90, 91, 91, 93, 92, 92, 92, 92], start=1)
        + [{"driver_number": 1, "lap_number": 11, "lap_duration": 130, "is_pit_out_lap": True}]
        + _laps(1, [92, 92], start=12)
    )
    result = analyse_tire_stints(stints, laps)
    first = result["drivers"][1][0]
    assert first["avg_lap_duration"] == round((90 * 3 + 91 * 2 + 93 + 92 * 4) / 10, 3)
    assert first["degradation"] == round(sum([92, 92, 92]) / 3 - sum([90, 90, 90]) / 3, 3)
    # Pit-in lap 11 excluded from the second stint's clean laps.
    assert result["drivers"][1][1]["laps_completed"] == 2
    assert result["drivers"][1][1]["degradation"] is None
    assert result["pit_stops"] == [{
        "driver_number": 1,
        "pit_lap": 10,
        "from_compound": "Soft",
        "to_compound": "Medium",
        "tyre_age_at_start": 4,
    }]


def test_analyse_tire_stints_no_laps():
    result = analyse_tire_stints(
        [{"driver_number": 1, "compound": "Soft", "lap_start": 1, "lap_end": 5, "tyre_age_at_start": 0}],
        [],
    )
    assert result["drivers"][1][0]["avg_lap_duration"] is None
    assert result["pit_stops"] == []


# ─────────────────────── best_sectors ───────────────────────


def test_best_sectors_overall_and_per_driver():
    laps = [
        {"driver_number": 1, "lap_number": 3, "lap_duration": 90.0, "duration_sector_1": 30.0, "duration_sector_2": 35.0, "i1_speed": 310, "st_speed": 320},
        {"driver_number": 1, "lap_number": 4, "lap_duration": 95.0, "duration_sector_1": 31.0, "i1_speed": 300},
        {"driver_number": 44, "lap_number": 4, "lap_duration": 91.0, "duration_sector_1": 29.0, "duration_sector_2": None, "i1_speed": 305},
        {"driver_number": None, "lap_number": 5, "lap_duration": 80.0, "duration_sector_1": 1.0},
    ]
    result = best_sectors(laps)
    assert result["overall_best_sector"]["sector_1"]["driver_number"] == 44
    assert result["per_driver"][1]["best_lap"] == 90.0
    assert result["per_driver"][1]["best_lap_number"] == 3
    assert result["per_driver"][1]["st_speed"] == 320
    assert result["per_driver"][44]["sector_1"] == 29.0
    assert None not in result["per_driver"]


# ─────────────────────── compare_drivers ───────────────────────


def test_compare_drivers_pace_diff():
    result = compare_drivers(
        1, _laps(1, [90.0, 92.0]), [{"compound": "Soft"}],
        44, _laps(44, [91.0]), [{"compound": "Medium"}],
    )
    assert result["a"]["best_lap"] == 90.0
    assert result["a"]["compounds_used"] == ["Soft"]
    assert result["avg_pace_diff_a_minus_b"] == 0.0


def test_compare_drivers_empty_laps_diff_none():
    result = compare_drivers(1, [], [], 44, [], [])
    assert result["avg_pace_diff_a_minus_b"] is None
    assert result["a"]["avg_lap"] is None and result["b"]["best_lap"] is None


# ─────────────────────── MCP tool wrappers ───────────────────────


def _tool_fn(name):
    from auto_f1.tools import analysis_tools

    mcp = FastMCP("test")
    analysis_tools.register(mcp)
    for tool in mcp._tool_manager._tools.values():
        if tool.name == name:
            return tool.fn
    raise KeyError(name)


def _mock_client(**methods):
    client = AsyncMock()
    for method_name, return_value in methods.items():
        setattr(client, method_name, AsyncMock(return_value=return_value))
    return client


def _patched_client(mock_client):
    patcher = patch("auto_f1.tools.analysis_tools.OpenF1Client")
    cls = patcher.start()
    cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    cls.return_value.__aexit__ = AsyncMock(return_value=False)
    return patcher


@pytest.mark.asyncio
async def test_f1_overtake_timeline_tool():
    fn = _tool_fn("f1_overtake_timeline")
    mock_client = _mock_client(get_positions=[
        {"driver_number": 1, "position": 2, "date": "t1"},
        {"driver_number": 1, "position": 1, "date": "t2"},
    ])
    patcher = _patched_client(mock_client)
    try:
        parsed = json.loads(await fn(123))
    finally:
        patcher.stop()
    assert parsed["per_driver"]["1"]["gained"] == 1


@pytest.mark.asyncio
async def test_f1_pit_analysis_tool():
    fn = _tool_fn("f1_pit_analysis")
    mock_client = _mock_client(
        get_stints=[{"driver_number": 1, "compound": "Soft", "lap_start": 1, "lap_end": 2, "tyre_age_at_start": 0}],
        get_laps=_laps(1, [90.0, 91.0]),
    )
    patcher = _patched_client(mock_client)
    try:
        parsed = json.loads(await fn(123))
    finally:
        patcher.stop()
    assert parsed["drivers"]["1"][0]["laps_completed"] == 2


@pytest.mark.asyncio
async def test_f1_sector_best_tool():
    fn = _tool_fn("f1_sector_best")
    mock_client = _mock_client(get_laps=[
        {"driver_number": 1, "lap_number": 1, "lap_duration": 90.0, "duration_sector_1": 30.0}
    ])
    patcher = _patched_client(mock_client)
    try:
        parsed = json.loads(await fn(123))
    finally:
        patcher.stop()
    assert parsed["per_driver"]["1"]["best_lap"] == 90.0


@pytest.mark.asyncio
async def test_f1_driver_compare_tool():
    fn = _tool_fn("f1_driver_compare")
    mock_client = AsyncMock()

    async def fake_laps(_session_key, driver_number=None):
        return _laps(driver_number, [90.0]) if driver_number == 1 else _laps(driver_number, [92.0])

    async def fake_stints(_session_key, driver_number=None):
        return [{"compound": "Soft"}]

    mock_client.get_laps = AsyncMock(side_effect=fake_laps)
    mock_client.get_stints = AsyncMock(side_effect=fake_stints)
    patcher = _patched_client(mock_client)
    try:
        parsed = json.loads(await fn(123, 1, 44))
    finally:
        patcher.stop()
    assert parsed["avg_pace_diff_a_minus_b"] == -2.0


# ─────────────────────── drop_in_laps ───────────────────────


def test_drop_in_laps_removes_matching_driver_lap_pairs():
    laps = [
        {"driver_number": 1, "lap_number": 10, "lap_duration": 117.0},
        {"driver_number": 1, "lap_number": 11, "lap_duration": 90.0},
        {"driver_number": 2, "lap_number": 10, "lap_duration": 91.0},
    ]
    pit_stops = [{"driver_number": 1, "lap_number": 10}]
    out = drop_in_laps(laps, pit_stops)
    assert [lap["driver_number"] for lap in out] == [1, 2]
    assert all(lap["lap_duration"] == 90.0 for lap in out[1:]) or len(out) == 2


def test_drop_in_laps_only_same_driver_lap_is_dropped():
    laps = [
        {"driver_number": 1, "lap_number": 10, "lap_duration": 117.0},
        {"driver_number": 2, "lap_number": 10, "lap_duration": 91.0},
    ]
    out = drop_in_laps(laps, [{"driver_number": 1, "lap_number": 10}])
    assert len(out) == 1 and out[0]["driver_number"] == 2


def test_drop_in_laps_no_stops_and_incomplete_stops_pass_through():
    laps = [{"driver_number": 1, "lap_number": 5, "lap_duration": 90.0}]
    assert drop_in_laps(laps, []) is laps
    assert drop_in_laps(laps, [{"driver_number": None, "lap_number": 5}]) is laps
    assert drop_in_laps(laps, [{"driver_number": 1, "lap_number": None}]) is laps


def test_render_pace_chart_descending_metrics():
    rows = {1: {"stdev": 0.5}, 2: {"stdev": 0.9}}
    chart = render_pace_chart(rows, metric="stdev")
    assert "min = 0.500" in chart and "smaller bar = smaller value" in chart
    laps_rows = {1: {"stdev": 0.5, "laps_completed": 50}, 2: {"stdev": 0.5, "laps_completed": 40}}
    assert "min = 40.000" in render_pace_chart(laps_rows, metric="laps_completed")
    assert "s lap counts" not in render_pace_chart(laps_rows, metric="laps_completed")
