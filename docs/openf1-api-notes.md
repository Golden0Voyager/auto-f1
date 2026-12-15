# OpenF1 API Notes

Real-world pitfalls from querying the OpenF1 API directly, not from the README.
Verified against the live API in Dec 2025 / Dec 2026.

## Endpoint Reference

| Endpoint | Returns | Used by |
|---|---|---|
| `/meetings` | Grand Prix metadata (name, circuit, country, `meeting_key`) | `f1_meetings` |
| `/sessions` | Session metadata (`session_type`, `circuit_key`, `meeting_key`, `date_start`; **no** `round_number`) | `f1_session_info`, `f1_weekend_format`, `f1_latest_session`, `f1_quali_pace_prediction`, `f1_sprint_grid_effect` |
| `/drivers` | Roster (`driver_number`, `name_acronym`, `first_name`, `full_name`, `team_name`, `headshot_url`) | `f1_drivers`, `f1_current_standings`, `f1_live_snapshot` |
| `/laps` | Per-lap (`lap_number`, `lap_duration`, `duration_sector_1/2/3`, `i1_speed`, `st_speed`, `is_pit_out_lap`) | `f1_driver_laps`, `f1_driver_compare`, `f1_pace_chart`, `f1_pace_consistency`, `f1_pit_analysis`, `f1_quali_pace_prediction`, `f1_sector_best` |
| `/stints` | Tire stints (`compound`, `lap_start`, `lap_end`, `tyre_age_at_start`) | `f1_tire_strategy`, `f1_pit_analysis`, `f1_driver_compare` |
| `/position` | Position history (`position`, `date`) | `f1_race_positions`, `f1_overtake_timeline`, `f1_live_snapshot` |
| `/intervals` | Gap/interval series (`gap_to_leader`, `interval`) | `f1_gap_evolution` |
| `/overtakes` | Official overtake records (driver/position pairs) | `f1_official_overtakes` |
| `/pit` | Pit stops (`pit_duration`, `stop_duration`, `lap_number`, `duration`) | `f1_pit_stop_durations`, plus in-lap exclusion in `f1_pit_analysis` / `f1_driver_compare` / `f1_pace_chart` / `f1_pace_consistency` |
| `/session_result` | Classification with DNF/DSQ + points (`dnf`, `dsq`, `duration`, `points`, `number_of_laps`) | `f1_session_classification`, `f1_sprint_grid_effect` |
| `/starting_grid` | Grid order with qualifying time | (endpoint available in client; no tool wired yet) |
| `/championship_drivers` | Championship standings by session | `f1_current_standings`, resource `f1://standings` |
| `/championship_teams` | Constructors standings by session | `f1_current_standings`, resource `f1://standings` |
| `/car_data` | High-frequency telemetry (speed/throttle/brake/rpm/gear/drs ~3.7Hz) | `f1_car_data` |
| `/race_control` | Messages (SC/VSC, DRX, penalties, flags) | `f1_race_control_messages`, `f1_race_control_since`, `f1_live_snapshot` |
| `/weather` | Per-minute air/track temp, humidity, pressure, wind, rain | `f1_weather`, `f1_live_snapshot` |
| `/team_radio` | Radio audio-clip URLs and metadata (`date`, `recording_url`, `driver_number`) | `f1_team_radio` |

`f1_gather_race_data` / `f1_generate_race_report` / `f1_save_race_report` /
`f1_race_summary_prompt` / `f1_race_analysis` / `f1_race_report` all call
`reports.generator.gather_race_data`, which fetches `/position`, `/stints`,
`/race_control`, `/weather`, `/drivers`, and `/laps` in one pass.

## Field traps

### No `round_number` on sessions
`/sessions` returns `meeting_key` but **not** a sequential round number. Ranking
"last N races" must sort by `date_start` (or `meeting_key`), never `round_number`.

### Pit-in laps have no boolean on `/laps`
OpenF1 marks pit-out laps via `is_pit_out_lap`, but has no `pit_in_time` /
`deleted` field. To drop pit-in laps, join `/laps` against `/pit` on
`(driver_number, lap_number)` at the boundary layer (`drop_in_laps`).

### Sprint vs Race share `session_type`
Sprint sessions return `session_type == "Race"`, so filtering
`session_type == "Race"` includes Sprint races. Identify sprint weekends with
`f1_session_classification` / `f1_weekend_format` before filtering.

### Sector time fields
`/laps` uses `duration_sector_1/2/3` (seconds, summing to `lap_duration`) and
`i1_speed`/`st_speed`. Tool output renames them to `sector_1/2/3` via
`SECTOR_FIELDS` (`auto_f1/analysis.py`).

### Optional filters must be omitted when unset
`/meetings` returns **400 Bad Request** when `country_name=""` is sent. The
client only adds filter params when their values are non-None/non-empty.

### Timestamp format asymmetry
`/laps`, `/position`, `/race_control`, `/weather` use `+00:00` suffix while
`/sessions` uses `Z`. Normalize to `Z` before string comparison
(`f1_race_control_since` does this).

## Rate limits

- Rate-limit 429 is retried with exponential backoff (3 attempts); every other
  HTTP error is raised as-is.
- Prefer `asyncio.gather` over multiple sequential awaits inside one tool.
