"""FastF1 wrapper — historical telemetry and session analysis.

Docs: https://docs.fastf1.dev/
Requires: pip install fastf1
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import fastf1
import pandas as pd

# Cache directory for FastF1 data
_CACHE_DIR = Path(os.getenv("FASTF1_CACHE", Path.home() / ".cache" / "fastf1"))


def setup_cache(dir: Path | str = _CACHE_DIR) -> None:
    """Enable FastF1 cache for faster repeated queries."""
    cache_path = Path(dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(cache_path))


def get_session(
    year: int, gp: str | int, session_name: str = "R", *, laps_only: bool = False
) -> Any:
    """Load an F1 session.

    Args:
        year: Season year (e.g. 2025)
        gp: Grand Prix name or round number (e.g. "Monaco" or 7)
        session_name: 'FP1', 'FP2', 'FP3', 'Q', 'S', 'SQ', 'R'
        laps_only: Only load lap timing data (skip telemetry, weather, and
            race-control messages) for lap-only consumers.
    """
    setup_cache()
    session = fastf1.get_session(year, gp, session_name)
    if laps_only:
        session.load(laps=True, telemetry=False, weather=False, messages=False)
    else:
        session.load()
    return session


def get_race_results(year: int, gp: str | int) -> pd.DataFrame:
    """Get race results as DataFrame.

    Returns: Position, Driver, Team, Points, Laps, Time, Status, etc.
    """
    session = get_session(year, gp, "R")
    return session.results


def get_laps(year: int, gp: str | int, session_name: str = "R") -> pd.DataFrame:
    """Get all lap data for a session.

    Returns: LapTime, Sector1/2/3, SpeedI1/I2/FL/St, Compound, TyreLife, etc.
    """
    session = get_session(year, gp, session_name, laps_only=True)
    return session.laps


def get_driver_laps(year: int, gp: str | int, driver: str, session_name: str = "R") -> pd.DataFrame:
    """Get laps for a specific driver (3-letter code, e.g. 'VER')."""
    session = get_session(year, gp, session_name, laps_only=True)
    return session.laps.pick_driver(driver)


def get_telemetry(year: int, gp: str | int, driver: str, lap: int = 0) -> pd.DataFrame:
    """Get detailed telemetry for a specific lap.

    Returns: Time, RPM, Speed, nGear, Throttle, Brake, DRS, X, Y, Z, Distance.
    lap=0 means fastest lap.
    """
    session = get_session(year, gp, "R")
    driver_laps = session.laps.pick_driver(driver)
    fastest = driver_laps.pick_fastest() if lap == 0 else driver_laps[driver_laps["LapNumber"] == lap].iloc[0]
    return fastest.get_telemetry()


def get_weather_data(year: int, gp: str | int) -> pd.DataFrame:
    """Get weather data for a race session."""
    session = get_session(year, gp, "R")
    return session.weather_data


def get_schedule(year: int) -> pd.DataFrame:
    """Get the race calendar for a given season."""
    return fastf1.get_event_schedule(year)




def summarize_session(year: int, gp: str | int, session_name: str = "R") -> dict:
    """Generate a summary dict of a session for LLM consumption."""
    session = get_session(year, gp, session_name)
    results = session.results

    summary: dict[str, Any] = {
        "event": str(session.event["EventName"]),
        "year": year,
        "session": session_name,
        "circuit": str(session.event["Circuit"]),
        "country": str(session.event["Country"]),
        "total_laps": int(session.total_laps) if hasattr(session, "total_laps") else None,
        "top_10": [],
    }

    for _, row in results.head(10).iterrows():
        summary["top_10"].append({
            "position": int(row["Position"]) if pd.notna(row["Position"]) else None,
            "driver": str(row["Abbreviation"]),
            "driver_name": str(row["FullName"]),
            "team": str(row["TeamName"]),
            "points": float(row["Points"]) if pd.notna(row["Points"]) else 0,
            "status": str(row["Status"]),
        })

    return summary


def get_weekend_driver_laps(
    year: int, gp: str | int, driver: str, session_names: tuple[str, ...] = ("FP1", "FP2", "FP3", "Q", "R")
) -> list[dict[str, Any]]:
    """Collect one driver's laps across several sessions of a single weekend.

    FastF1 loads each session separately and its cache makes repeats cheap, so
    a weekend view costs several cached loads rather than a single request.
    Sessions that FastF1 cannot serve for this event (e.g. no sprint weekend
    has 'SQ') are skipped rather than failing the whole call.
    """
    setup_cache()
    collected: list[dict[str, Any]] = []
    for name in session_names:
        try:
            # Laps only: a full load() also pulls telemetry, weather and
            # messages, which is much slower and fails independently (e.g.
            # timing data unavailable), leaving ``session.laps`` unloaded.
            session = fastf1.get_session(year, gp, name)
            # load() returns None and signals failure only by leaving
            # ``session.laps`` unavailable, so the property access below is
            # the real check.
            session.load(laps=True, telemetry=False, weather=False, messages=False)
            laps = session.laps.pick_driver(driver)
        except fastf1.exceptions.DataNotLoadedError:
            # The upstream timing feed refused this session. Surface it in the
            # result rather than silently returning an empty weekend.
            collected.append({"session": name, "laps": [], "error": "lap data unavailable upstream"})
            continue
        except Exception as exc:  # noqa: BLE001 - missing sessions raise several types
            collected.append({"session": name, "laps": [], "error": f"{type(exc).__name__}: {exc}"})
            continue
        if laps is None or len(laps) == 0:
            continue
        collected.append({
            "session": name,
            "laps": [
                {
                    "driver_number": row.get("DriverNumber"),
                    "lap_number": row.get("LapNumber"),
                    "lap_duration": (
                        row["LapTime"].total_seconds()
                        if pd.notna(row.get("LapTime"))
                        else None
                    ),
                    "compound": row.get("Compound"),
                    # Emitted with the same keys OpenF1 uses so that
                    # analysis._clean_laps, which is shared by both data
                    # sources, sees (and drops) these laps.
                    "pit_in_time": (
                        row["PitInTime"].isoformat()
                        if pd.notna(row.get("PitInTime"))
                        else None
                    ),
                    "pit_out_time": (
                        row["PitOutTime"].isoformat()
                        if pd.notna(row.get("PitOutTime"))
                        else None
                    ),
                }
                for _, row in laps.iterrows()
            ],
        })
    return collected
