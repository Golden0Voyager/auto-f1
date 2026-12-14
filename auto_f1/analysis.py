"""Pure computation helpers for F1 race analysis — no I/O, fully unit-testable.

All functions operate on raw OpenF1 records (lists of dicts) as returned by
``OpenF1Client`` and return JSON-safe dicts for MCP tools to serialize.
"""

from __future__ import annotations

from typing import Any

from auto_f1.clients.openf1 import SPRINT_SESSION_NAMES

# OpenF1 raw field name -> the short key exposed in tool output.
SECTOR_FIELDS = {
    "duration_sector_1": "sector_1",
    "duration_sector_2": "sector_2",
    "duration_sector_3": "sector_3",
}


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


def drop_in_laps(
    laps: list[dict[str, Any]], pit_stops: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Remove pit in-laps, derived from measured ``/pit`` records.

    OpenF1 flags pit-out laps on ``/laps`` but not pit-in laps; the ``/pit``
    endpoint's ``lap_number`` identifies them (verified: every >100s lap
    without ``is_pit_out_lap`` matches its driver's pit lap number). Applied
    at the tool boundary so the pure functions keep their single-list
    contract.
    """
    in_laps = {
        (stop.get("driver_number"), stop.get("lap_number"))
        for stop in pit_stops
        if stop.get("driver_number") is not None and stop.get("lap_number") is not None
    }
    if not in_laps:
        return laps
    return [
        lap for lap in laps
        if (lap.get("driver_number"), lap.get("lap_number")) not in in_laps
    ]


def _clean_laps(laps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Laps with a duration, excluding pit laps — the schema both sources share.

    OpenF1 ``/laps`` marks a pit-out lap with ``is_pit_out_lap=True`` and has
    no in-lap flag (verified live: 36 of 1157 laps). FastF1 rows carry
    ``PitInTime``/``PitOutTime``, which :func:`get_weekend_driver_laps`
    already translates to ``pit_in_time``/``pit_out_time``. All three markers
    are honoured so one filter serves both data sources; a pit-out lap costs
    ~20-40s and would otherwise dominate every mean and min.
    """
    return [
        lap for lap in laps
        if lap.get("lap_duration")
        and not lap.get("is_pit_out_lap")
        and not lap.get("pit_in_time")
        and not lap.get("pit_out_time")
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

        # OpenF1 names sectors ``duration_sector_N``; expose them as
        # ``sector_N`` in the output for readability.
        for raw, key in SECTOR_FIELDS.items():
            value = lap.get(raw)
            if value and (key not in entry or value < entry[key]):
                entry[key] = value
            if value and (key not in overall or value < overall[key]["value"]):
                overall[key] = {
                    "driver_number": drv,
                    "value": value,
                    "lap_number": lap.get("lap_number"),
                }

        for speed in ("i1_speed", "i2_speed", "st_speed"):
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


def predict_quali_pace(
    sessions: list[dict[str, Any]], top_n: int = 10
) -> dict[str, Any]:
    """Rank drivers by qualifying pace over recent sessions.

    ``sessions`` is a list of ``{"gp": str, "laps": [raw lap records]}``.

    Absolute lap times cannot be averaged across different circuits (Monza
    and Monaco are ~20s apart), so each session is normalised first: every
    driver's best clean lap becomes a percentage gap to that session's
    fastest lap. The ranking is the mean of those per-session percentages,
    which is comparable across tracks. Only each session's best clean lap
    per driver counts, so an outlier lap cannot dominate.

    This is a pace ranking, not a grid prediction: it ignores fuel loads,
    tyre compounds, track evolution and weather.
    """
    per_driver: dict[Any, dict[str, Any]] = {}

    for session in sessions:
        gp = session.get("gp", "?")
        bests: dict[Any, float] = {}
        for lap in _clean_laps(session.get("laps") or []):
            drv = lap.get("driver_number")
            duration = lap["lap_duration"]
            if drv is None:
                continue
            if drv not in bests or duration < bests[drv]:
                bests[drv] = duration

        session_best = min(bests.values()) if bests else None
        if not session_best:
            continue

        for drv, best in bests.items():
            entry = per_driver.setdefault(drv, {"best_laps": {}, "pct_gaps": []})
            entry["best_laps"][gp] = best
            entry["pct_gaps"].append(round((best - session_best) / session_best * 100, 3))

    ranked: list[dict[str, Any]] = []
    for drv, entry in per_driver.items():
        gaps = entry["pct_gaps"]
        ranked.append({
            "driver_number": drv,
            "sessions_counted": len(gaps),
            "mean_gap_pct": round(sum(gaps) / len(gaps), 3),
            "spread_pct": round(max(gaps) - min(gaps), 3) if len(gaps) > 1 else None,
            "best_laps": entry["best_laps"],
        })

    ranked.sort(key=lambda r: r["mean_gap_pct"])
    return {
        "ranking": ranked[:top_n],
        "drivers_ranked": len(ranked),
        "sessions": len(sessions),
        "metric": "mean % gap to session-fastest lap (comparable across circuits)",
    }


def compare_driver_weekend(
    driver: int | str,
    sessions: list[dict[str, Any]],
) -> dict[str, Any]:
    """One driver's clean-lap pace across several sessions of a weekend.

    ``sessions`` is a list of ``{"session": "FP1"|"Q"|"R", "laps": [...]}``.
    Per-session best/median clean lap plus a session-to-session delta, which
    is what tells you whether a driver improved or lost pace as the weekend
    progressed.
    """
    per_session: list[dict[str, Any]] = []
    for session in sessions:
        name = session.get("session", "?")
        durations = sorted(
            lap["lap_duration"]
            for lap in _clean_laps(session.get("laps") or [])
            if lap.get("driver_number") == driver
        )
        if not durations:
            entry: dict[str, Any] = {
                "session": name,
                "laps": 0,
                "best_lap": None,
                "median_lap": None,
            }
            # Surface upstream load failures (see fastf1_client weekend loader)
            # so an empty weekend is never mistaken for "no laps driven".
            if session.get("error"):
                entry["error"] = session["error"]
            per_session.append(entry)
            continue
        mid = len(durations) // 2
        median = (
            durations[mid]
            if len(durations) % 2
            else round((durations[mid - 1] + durations[mid]) / 2, 3)
        )
        per_session.append({
            "session": name,
            "laps": len(durations),
            "best_lap": durations[0],
            "median_lap": round(median, 3),
        })

    prev_best: float | None = None
    for entry in per_session:
        best = entry["best_lap"]
        entry["delta_vs_previous_session"] = (
            round(best - prev_best, 3) if best is not None and prev_best is not None else None
        )
        if best is not None:
            prev_best = best

    return {"driver_number": driver, "sessions": per_session}


def pace_consistency(laps: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-driver mean, standard deviation and worst-gap of clean laps.

    Complements :func:`analyse_tire_stints`: stints show degradation within a
    tyre life, this shows who was consistently quick across the race.
    """
    by_driver: dict[Any, list[float]] = {}
    for lap in _clean_laps(laps):
        drv = lap.get("driver_number")
        if drv is not None:
            by_driver.setdefault(drv, []).append(lap["lap_duration"])

    result: dict[Any, dict[str, Any]] = {}
    for drv, values in by_driver.items():
        mean = sum(values) / len(values)
        stdev = (
            (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
            if len(values) > 1
            else 0.0
        )
        result[drv] = {
            "laps": len(values),
            "mean": round(mean, 3),
            "stdev": round(stdev, 3),
            "best": min(values),
            "worst": max(values),
            "worst_gap": round(max(values) - min(values), 3),
        }
    return result


def render_pace_chart(
    per_driver: dict[str, Any], metric: str = "mean", width: int = 40
) -> str:
    """Render a horizontal Unicode bar chart of a per-driver pace metric.

    ``per_driver`` maps driver identifier → stats dict (as returned by
    :func:`pace_consistency`). Shorter is faster, so the fastest driver gets
    a full-width bar. Text output because MCP clients render text, not images.
    """
    # Only time metrics carry seconds; laps/stdev are counts and would render
    # as nonsense like "23.000s lap counts".
    time_metrics = {"mean", "stdev", "best", "worst"}
    unit = "s" if metric in time_metrics else ""
    descending = metric in {"stdev", "laps_completed", "worst_gap"}

    rows: list[tuple[str, float]] = []
    for driver, stats in per_driver.items():
        value = stats.get(metric)
        if isinstance(value, (int, float)):
            rows.append((str(driver), float(value)))

    if not rows:
        return f"No data for metric '{metric}'."

    if descending:
        # Consistency metrics: smaller is better (stdev, worst_gap) or the
        # ordering is simply by value (laps completed).
        rows.sort(key=lambda r: r[1])
        head = rows[0][1]
        lines = [f"{metric} (min = {head:.3f}{unit}, smaller bar = smaller value)"]
        for driver, value in rows:
            spread = rows[-1][1] - head
            filled = width if spread == 0 else max(1, round(width * (1 - (value - head) / spread)))
            lines.append(f"{driver:>4} {value:9.3f}{unit} {'█' * filled} {value - head:+.3f}")
        return "\n".join(lines)

    rows.sort(key=lambda r: r[1])
    fastest = rows[0][1]
    lines = [f"{metric} (fastest = {fastest:.3f}{unit}, shorter bar is faster)"]
    for driver, value in rows:
        gap = value - fastest
        # Scale by the worst gap so the slowest still shows some bar.
        worst_gap = rows[-1][1] - fastest
        filled = width if worst_gap == 0 else max(1, round(width * (1 - gap / worst_gap)))
        bar = "█" * filled
        lines.append(f"{driver:>4} {value:9.3f}{unit} {bar} {gap:+.3f}")
    return "\n".join(lines)


def summarize_official_overtakes(overtakes: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarise OpenF1 ``/overtakes`` records per driver and pair.

    Authoritative where :func:`compute_overtakes` is inferred: the API logs
    who passed whom, so two drivers swapping within one position sample are
    attributed correctly.
    """
    gained: dict[int, int] = {}
    lost: dict[int, int] = {}
    pairs: dict[tuple[int, int], int] = {}
    for record in overtakes:
        overtaker = record.get("overtaking_driver_number")
        overtaken = record.get("overtaken_driver_number")
        if overtaker is None or overtaken is None:
            continue
        gained[overtaker] = gained.get(overtaker, 0) + 1
        lost[overtaken] = lost.get(overtaken, 0) + 1
        pairs[(overtaker, overtaken)] = pairs.get((overtaker, overtaken), 0) + 1

    per_driver = {
        drv: {"overtakes_made": gained.get(drv, 0), "times_overtaken": lost.get(drv, 0)}
        for drv in set(gained) | set(lost)
    }
    return {
        "total_overtakes": len(overtakes),
        "per_driver": per_driver,
        "head_to_head": [
            {"overtaking": a, "overtaken": b, "count": n}
            for (a, b), n in sorted(pairs.items(), key=lambda kv: -kv[1])
        ],
        "events": overtakes,
    }


def summarize_pit_stops(stops: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-driver stop durations and lane-time totals from measured ``/pit`` data."""
    per_driver: dict[int, dict[str, Any]] = {}
    for stop in stops:
        drv = stop.get("driver_number")
        if drv is None:
            continue
        entry = per_driver.setdefault(drv, {"stops": [], "total_pit_duration": 0.0})
        pit_duration = stop.get("pit_duration")
        stop_duration = stop.get("stop_duration")
        lane_duration = stop.get("lane_duration")
        entry["stops"].append({
            "lap_number": stop.get("lap_number"),
            "pit_duration": pit_duration,
            "stop_duration": stop_duration,
            "lane_duration": lane_duration,
        })
        if isinstance(pit_duration, (int, float)):
            entry["total_pit_duration"] = round(entry["total_pit_duration"] + pit_duration, 3)

    for entry in per_driver.values():
        stops_list = entry["stops"]
        durations = [s["pit_duration"] for s in stops_list if isinstance(s["pit_duration"], (int, float))]
        entry["stops_count"] = len(stops_list)
        entry["avg_pit_duration"] = round(sum(durations) / len(durations), 3) if durations else None
    return {"drivers": per_driver}


def gap_evolution(
    intervals: list[dict[str, Any]], driver_number: int, samples: int = 5
) -> dict[str, Any]:
    """Evenly sampled gap-to-leader trend for one driver across a session.

    Intervals are high-frequency (tens of thousands of samples per race), so
    the series is downsampled to ``samples`` points unless that would hide
    the shape of the trend.
    """
    series = [
        {"date": row.get("date"), "gap_to_leader": row.get("gap_to_leader"),
         "interval": row.get("interval")}
        for row in intervals
        if row.get("driver_number") == driver_number
    ]
    if not series:
        return {"driver_number": driver_number, "points": [], "raw_samples": 0}

    points = downsample(series, max(samples, 2))
    # Extrema over the full series, not the sampled points — sampling exists
    # to bound the payload, not to hide the true min/max.
    numeric: list[float] = [
        float(value)
        for row in series
        if isinstance(value := row.get("gap_to_leader"), (int, float))
    ]
    return {
        "driver_number": driver_number,
        "raw_samples": len(series),
        "points": points,
        "min_gap": min(numeric) if numeric else None,
        "max_gap": max(numeric) if numeric else None,
    }


def identify_weekend_format(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    """Describe a weekend's session list and whether it is a sprint format.

    ``sessions`` are raw OpenF1 session records for one meeting. Sprint
    weekends run Practice 1 → Sprint Qualifying → Sprint → Qualifying → Race;
    regular weekends run Practice 1–3 → Qualifying → Race.
    """
    ordered = sorted(sessions, key=lambda s: s.get("date_start") or "")
    names = [s.get("session_name") for s in ordered if s.get("session_name")]
    has_sprint = any(name in SPRINT_SESSION_NAMES for name in names)
    return {
        "meeting_key": ordered[0].get("meeting_key") if ordered else None,
        "format": "sprint" if has_sprint else "conventional",
        "sessions": [
            {
                "session_name": s.get("session_name"),
                "session_type": s.get("session_type"),
                "session_key": s.get("session_key"),
                "date_start": s.get("date_start"),
            }
            for s in ordered
        ],
        "session_count": len(ordered),
    }


def attribute_sprint_grid(
    sprint_result: list[dict[str, Any]], qualifying_result: list[dict[str, Any]]
) -> dict[str, Any]:
    """Sprint-weekend classifications side by side.

    Since the 2023 format, Qualifying sets the Grand Prix grid and Sprint
    Qualifying sets the sprint grid — the sprint result does not set the
    Grand Prix grid. Both classifications are reported so the two effects
    are not confused.
    """
    def _ranked(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ordered = sorted(
            (r for r in rows if r.get("position") is not None),
            key=lambda r: r["position"],
        )
        return [
            {"position": r.get("position"), "driver_number": r.get("driver_number"),
             "points": r.get("points"), "dnf": r.get("dnf")}
            for r in ordered
        ]

    return {
        "sprint_classification": _ranked(sprint_result),
        "qualifying_classification": _ranked(qualifying_result),
        "note": (
            "Since the 2023 format, Qualifying sets the Grand Prix grid and "
            "Sprint Qualifying sets the sprint grid; the sprint result does "
            "not set the Grand Prix grid."
        ),
    }
