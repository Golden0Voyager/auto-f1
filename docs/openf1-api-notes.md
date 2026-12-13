# OpenF1 API Notes

Source: https://openf1.org/docs
Base URL: `https://api.openf1.org/v1`

## Key Pitfall: championship_drivers Returns No Names

The `/championship_drivers` endpoint returns only `driver_number` and `points` — **no name, no team**:

```json
{
  "meeting_key": 1285,
  "session_key": 11291,
  "driver_number": 12,
  "position_start": 1,
  "position_current": 1,
  "points_start": 106.0,
  "points_current": 131.0
}
```

**Must cross-reference** with `/drivers?session_key=latest` to get `full_name`, `team_name`, etc.

### Data Association Pattern

```python
async def get_standings_with_names(client):
    # 1. Get championship data (has driver_number + points)
    championship = await client.get_championship_drivers()
    
    # 2. Get driver info (has full_name, team_name)
    drivers = await client.get_drivers("latest")
    
    # 3. Build lookup map
    driver_map = {d["driver_number"]: d for d in drivers}
    
    # 4. Associate
    result = []
    for entry in championship:
        info = driver_map.get(entry["driver_number"], {})
        result.append({
            "position": entry["position_current"],
            "driver_name": info.get("full_name", "Unknown"),
            "team_name": info.get("team_name", "Unknown"),
            "points": entry["points_current"],
        })
    return result
```

## Endpoint Reference

| Endpoint | Returns | Notes |
|:---|:---|:---|
| `/sessions` | Session list | Filter by `year`, `country_name`, `session_type`, `session_key` |
| `/drivers` | Driver list | Requires `session_key`; has `full_name`, `team_name`, `driver_number` |
| `/position` | Position history | Returns ALL position changes; filter latest per driver |
| `/laps` | Lap data | `lap_duration`, `sector_1/2/3`, `i1_speed` |
| `/stints` | Tire strategy | `compound`, `lap_start`, `lap_end`, `tyre_age_at_start` |
| `/race_control` | RC messages | Flags, safety car, VSC, penalties, DRS |
| `/weather` | Weather data | Air/track temp, humidity, wind, rainfall |
| `/team_radio` | Radio metadata | Audio clip URLs (not transcribed) |
| `/championship_drivers` | Driver standings | **No names** — only `driver_number` + `points` |
| `/championship_teams` | Constructor standings | Team names included |

## Session Key Discovery

Use `session_key: "latest"` to get the most recent session. For historical data:
1. Query `/sessions?year=2025&session_type=Race` to get all races
2. Use the `session_key` from the desired race

## Auto-Generated AI Analysis Prompt

`f1_race_summary_prompt` (plus `f1_race_analysis`, the `race_analysis`/`race_report`
prompts, and the report tools) all share one aggregation source:
`auto_f1/reports/generator.py:gather_race_data` — positions, stints, laps,
race control, weather, and drivers in one call. Computed analysis
(overtakes, stint degradation, sector bests, head-to-head) lives in
`auto_f1/analysis.py` as pure functions on raw OpenF1 records.
