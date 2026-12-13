"""Pure computation helpers for F1 race analysis — no I/O, fully unit-testable.

All functions operate on raw OpenF1 records (lists of dicts) as returned by
``OpenF1Client`` and return JSON-safe dicts for MCP tools to serialize.
"""

from __future__ import annotations

from typing import Any


def downsample(rows: list[Any], max_points: int) -> list[Any]:
    """Evenly sample ``rows`` down to at most ``max_points``, keeping the last row.

    ``max_points <= 0`` or ``len(rows) <= max_points`` returns a copy unchanged.
    """
    if max_points <= 0 or len(rows) <= max_points:
        return list(rows)
    if max_points == 1:
        return [rows[-1]]
    last = len(rows) - 1
    indices = {round(i * last / (max_points - 1)) for i in range(max_points)}
    return [rows[i] for i in sorted(indices)]


def compute_overtakes(positions: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive position-change events and per-driver gain/loss counts.

    ``positions`` are raw ``/position`` records (``date``, ``driver_number``,
    ``position``). The first sighting of each driver sets the baseline and is
    not counted as a change.
    """
    ordered = sorted(positions, key=lambda p: p.get("date", "") or "")
    prev: dict[int, int] = {}
    gained: dict[int, int] = {}
    lost: dict[int, int] = {}
    events: list[dict[str, Any]] = []

    for record in ordered:
        drv = record.get("driver_number")
        pos = record.get("position")
        if drv is None or pos is None:
            continue
        if drv in prev and prev[drv] != pos:
            events.append({
                "date": record.get("date"),
                "driver_number": drv,
                "from": prev[drv],
                "to": pos,
            })
            if pos < prev[drv]:
                gained[drv] = gained.get(drv, 0) + 1
            else:
                lost[drv] = lost.get(drv, 0) + 1
        prev[drv] = pos

    per_driver = {
        drv: {"gained": gained.get(drv, 0), "lost": lost.get(drv, 0)}
        for drv in prev
    }
    return {
        "total_position_changes": len(events),
        "per_driver": per_driver,
        "events": events,
    }


def _clean_laps(laps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Laps with a duration, excluding pit-in/pit-out laps (distort pace)."""
    return [
        lap for lap in laps
        if lap.get("lap_duration")
        and not lap.get("is_pit_in_lap")
        and not lap.get("is_pit_out_lap")
    ]


def analyse_tire_stints(
    stints: list[dict[str, Any]], laps: list[dict[str, Any]]
) -> dict[str, Any]:
    """Per-driver stint pace/degradation and inferred pit stops.

    Degradation = mean of last 3 clean laps minus mean of first 3 in the
    stint (``None`` when fewer than 6 clean laps). A pit stop is inferred at
    each stint transition (previous stint's ``lap_end`` → next stint).
    """
    laps_by_driver: dict[Any, list[dict[str, Any]]] = {}
    for lap in _clean_laps(laps):
        laps_by_driver.setdefault(lap.get("driver_number"), []).append(lap)

    stints_by_driver: dict[Any, list[dict[str, Any]]] = {}
    for stint in stints:
        stints_by_driver.setdefault(stint.get("driver_number"), []).append(stint)

    drivers: dict[Any, list[dict[str, Any]]] = {}
    pit_stops: list[dict[str, Any]] = []

    for drv, drv_stints in stints_by_driver.items():
        ordered = sorted(drv_stints, key=lambda s: s.get("lap_start") or 0)
        entries: list[dict[str, Any]] = []
        for i, stint in enumerate(ordered):
            start = stint.get("lap_start")
            end = stint.get("lap_end")
            durations = [
                lap["lap_duration"]
                for lap in laps_by_driver.get(drv, [])
                if start is not None and end is not None
                and start <= (lap.get("lap_number") or 0) <= end
            ]
            avg_lap = round(sum(durations) / len(durations), 3) if durations else None
            degradation = None
            if len(durations) >= 6:
                degradation = round(
                    sum(durations[-3:]) / 3 - sum(durations[:3]) / 3, 3
                )
            entries.append({
                "compound": stint.get("compound"),
                "lap_start": start,
                "lap_end": end,
                "tyre_age_at_start": stint.get("tyre_age_at_start"),
                "laps_completed": len(durations),
                "avg_lap_duration": avg_lap,
                "degradation": degradation,
            })
            if i > 0:
                previous = ordered[i - 1]
                pit_stops.append({
                    "driver_number": drv,
                    "pit_lap": previous.get("lap_end"),
                    "from_compound": previous.get("compound"),
                    "to_compound": stint.get("compound"),
                    "tyre_age_at_start": stint.get("tyre_age_at_start"),
                })
        drivers[drv] = entries

    return {"drivers": drivers, "pit_stops": pit_stops}


def best_sectors(laps: list[dict[str, Any]]) -> dict[str, Any]:
    """Best lap/sector per driver, overall sector winners, and speed traps."""
    per_driver: dict[Any, dict[str, Any]] = {}
    overall: dict[str, dict[str, Any]] = {}

    for lap in laps:
        drv = lap.get("driver_number")
        if drv is None:
            continue
        entry = per_driver.setdefault(drv, {})

        duration = lap.get("lap_duration")
        if duration and ("best_lap" not in entry or duration < entry["best_lap"]):
            entry["best_lap"] = duration
            entry["best_lap_number"] = lap.get("lap_number")

        for sector in ("sector_1", "sector_2", "sector_3"):
            value = lap.get(sector)
            if value and (sector not in entry or value < entry[sector]):
                entry[sector] = value
            if value and (sector not in overall or value < overall[sector]["value"]):
                overall[sector] = {
                    "driver_number": drv,
                    "value": value,
                    "lap_number": lap.get("lap_number"),
                }

        for speed in ("i1_speed", "st_speed"):
            value = lap.get(speed)
            if value and (speed not in entry or value > entry[speed]):
                entry[speed] = value

    return {"per_driver": per_driver, "overall_best_sector": overall}


def _pace_summary(
    laps: list[dict[str, Any]], stints: list[dict[str, Any]]
) -> dict[str, Any]:
    durations = [lap["lap_duration"] for lap in _clean_laps(laps)]
    return {
        "best_lap": min(durations) if durations else None,
        "avg_lap": round(sum(durations) / len(durations), 3) if durations else None,
        "laps_completed": len(durations),
        "compounds_used": sorted(
            {s.get("compound") for s in stints if s.get("compound")}
        ),
        "stints": len(stints),
    }


def compare_drivers(
    driver_a: int,
    laps_a: list[dict[str, Any]],
    stints_a: list[dict[str, Any]],
    driver_b: int,
    laps_b: list[dict[str, Any]],
    stints_b: list[dict[str, Any]],
) -> dict[str, Any]:
    """Head-to-head pace comparison (clean laps only) between two drivers."""
    summary_a = _pace_summary(laps_a, stints_a)
    summary_b = _pace_summary(laps_b, stints_b)
    if summary_a["avg_lap"] is not None and summary_b["avg_lap"] is not None:
        diff: float | None = round(summary_a["avg_lap"] - summary_b["avg_lap"], 3)
    else:
        diff = None
    return {
        "driver_a": driver_a,
        "driver_b": driver_b,
        "a": summary_a,
        "b": summary_b,
        "avg_pace_diff_a_minus_b": diff,
    }
