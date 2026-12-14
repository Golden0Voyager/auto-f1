# Auto F1 Tool Cookbook

Representative MCP tool calls with trimmed real responses, captured against
live OpenF1 (Abu Dhabi 2026 Race, `session_key = 11436`, `meeting_key = 1302`,
58 laps) and FastF1 (2019 Monaco).

## 1. Next race

```json
{"name": "f1_next_race", "arguments": {}}
```
```json
{
  "session_key": 92713105,
  "session_name": "Race",
  "date_start": "2027-03-14T15:00:00+00:00",
  "country_name": "Bahrain",
  "location": "Bahrain",
  "year": 2027
}
```
Note: since the 2026 season ended on 2026-12-06, the next race is Bahrain 2027.
This tool now skips Sprint sessions that share `session_type = "Race"`.

## 2. Grand Prix metadata

```json
{"name": "f1_meetings", "arguments": {"year": 2026}}
```
Returns 27 meetings, each with `meeting_key`, `meeting_name`, `location`,
`country_name`, `circuit_short_name`, `country_code`, and optional circuit image.

## 3. Weekend format detection

```json
{"name": "f1_weekend_format", "arguments": {"meeting_key": 1302}}
```
```json
{
  "meeting_key": 1302,
  "format": "conventional",
  "sessions": [
    {"session_name": "Practice 1", "session_type": "Practice", "session_key": 11429, "date_start": "2026-12-04T09:30:00+00:00"},
    {"session_name": "Practice 2", "session_type": "Practice", "session_key": 11430, "date_start": "2026-12-04T13:00:00+00:00"},
    {"session_name": "Practice 3", "session_type": "Practice", "session_key": 11431, "date_start": "2026-12-05T10:30:00+00:00"},
    {"session_name": "Qualifying", "session_type": "Qualifying", "session_key": 11432, "date_start": "2026-12-05T14:00:00+00:00"},
    {"session_name": "Race", "session_type": "Race", "session_key": 11436, "date_start": "2026-12-06T13:00:00+00:00"}
  ],
  "session_count": 5
}
```

Shanghai 2026 (`meeting_key = 1280`) returns `"format": "sprint"` with the full
`Practice 1 → Sprint Qualifying → Sprint → Qualifying → Race` sequence.

## 4. Driver roster

```json
{"name": "f1_drivers", "arguments": {"session_key": 11436}}
```
Returns 21 entries: `driver_number`, `name_acronym`, `first_name`, `full_name`,
`team_name`, `team_colour`, `headshot_url`.

## 5. Tire strategy and pit stops

```json
{"name": "f1_pit_analysis", "arguments": {"session_key": 11436}}
```
```json
{
  "drivers": {
    "1": [
      {"compound": "SOFT", "lap_start": 1, "lap_end": 31, "tyre_age_at_start": 3,
       "laps_completed": 30, "avg_lap_duration": 90.906, "degradation": -7.782},
      {"compound": "MEDIUM", "lap_start": 32, "lap_end": 58, "tyre_age_at_start": 0,
       "laps_completed": 26, "avg_lap_duration": 89.869, "degradation": 1.68}
    ]
  }
}
```
Pit-in and pit-out laps are dropped using `/pit` records and
`is_pit_out_lap`, so lap counts and averages reflect only clean laps.

## 6. Sector bests

```json
{"name": "f1_sector_best", "arguments": {"session_key": 11436}}
```
```json
{
  "per_driver": {
    "6":  {"best_lap": 88.109, "best_lap_number": 40, "sector_1": 17.984, "sector_2": 36.989, "sector_3": 32.916, "i1_speed": 289, "i2_speed": 324, "st_speed": 322},
    "12": {"best_lap": 88.226, "best_lap_number": 46, "sector_1": 17.91,  "sector_2": 36.7,   "sector_3": 33.255, "i1_speed": 297, "i2_speed": 325, "st_speed": 322}
  },
  "overall_best_sector": {"sector_1": {"driver_number": 6, "value": 17.984, "lap_number": 40}}
}
```

## 7. Gap evolution

```json
{"name": "f1_gap_evolution", "arguments": {"session_key": 11436, "driver_number": 1}}
```
```json
{
  "driver_number": 1,
  "raw_samples": 1024,
  "points": [{"date": "2026-12-06T13:03:36.343000+00:00", "gap_to_leader": 1.301, "interval": 0.36},
             {"date": "2026-12-06T13:20:00.478000+00:00", "gap_to_leader": 9.004, "interval": 0.598}],
  "min_gap": 0.0,
  "max_gap": 12.5
}
```

## 8. Head-to-head comparison

```json
{"name": "f1_driver_compare", "arguments": {"session_key": 11436, "driver_a": 1, "driver_b": 63}}
```
```json
{
  "driver_a": 1, "driver_b": 63,
  "a": {"best_lap": 87.949, "avg_lap": 90.425, "laps_completed": 56, "compounds_used": ["MEDIUM", "SOFT"], "stints": 2},
  "b": {"best_lap": 87.85,  "avg_lap": 90.062, "laps_completed": 54, "compounds_used": ["MEDIUM", "SOFT"], "stints": 3},
  "avg_pace_diff_a_minus_b": 0.363
}
```

## 9. Pace chart (rendered in chat)

```json
{"name": "f1_pace_chart", "arguments": {"session_key": 11436, "metric": "stdev"}}
```
```text
stdev (min = 3.136s, smaller bar = smaller value)
  12     3.136s ████████████████████████████████████████ +0.000
  63     3.200s ██████████████████████████████████████ +0.064
   3     3.213s ██████████████████████████████████████ +0.077
  16     3.258s ████████████████████████████████████    +0.122
  18     3.288s ████████████████████████████████████    +0.152
  81     3.299s ████████████████████████████████████    +0.163
   1     3.348s ███████████████████████████████████     +0.212
  14     3.407s █████████████████████████████████        +0.271
   5     3.421s █████████████████████████████████        +0.285
```

## 10. FastF1 historical results

```json
{"name": "f1_historical_results", "arguments": {"year": 2019, "gp": "Monaco"}}
```
Returns the classification list: `DriverNumber`, `Abbreviation`, `DriverId`,
`TeamName`, `Position`, `ClassifiedPosition`, `GridPosition`, `Time`,
`Status`, `Points`. FastF1 caches session data locally on first fetch.

## 11. Live race polling

```json
{"name": "f1_live_snapshot", "arguments": {"session_key": 11436}}
```
Returns `session_key`, `standings` (position/driver), `latest_weather`, and the
last 10 race-control messages. For incremental updates, pass the last message
`date` into `f1_race_control_since`.

## 12. Race report

```json
{"name": "f1_gather_race_data", "arguments": {"session_key": 11436}}
```
Aggregates positions, stints, race control, weather, best laps, overtakes, and
computed insights into one JSON blob ready for `f1_generate_race_report`.

## 13. Pre-OpenF1 history (1950+)

```json
{"name": "f1_archive_results", "arguments": {"year": 2019, "round": 4}}
```
Returns 20 compact results (`position`, `driver`, `team`, `grid`, `laps`,
`status`, `time`, `points`). `f1_archive_qualifying` returns Q1/Q2/Q3 times,
and `f1_archive_laps(year, round, driver_id="max_verstappen")` returns all 57
laps paginated from Jolpica-F1.
## Parameter Bounds

- `f1_quali_pace_prediction`: `last_n_rounds` is constrained to **1–24** (a full
  F1 calendar); values outside this range return an explicit error without
  making API requests.
