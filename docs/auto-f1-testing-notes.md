# Auto F1 Testing Notes

How to run and verify the MCP server — from mock unit tests to live API checks
and end-to-end `uvx` smoke tests.

## Test Suite

| Suite | File | Command | What it checks |
|---|---|---|---|
| Unit + integration | `tests/test_analysis.py` | `uv run pytest tests/test_analysis.py -q` | Pure analysis functions + tool wrappers |
| Coverage | `tests/test_coverage.py` | `uv run pytest tests/test_coverage.py -q --cov=auto_f1` | OpenF1/FastF1 clients, report formatting, resources, server |
| Archive (mocked HTTP) | `tests/test_jolpica.py` | `uv run pytest tests/test_jolpica.py -q` | Jolpica-F1 client parsing, pagination, tool wrappers |
| Live API | `tests/test_real_api.py` | `uv run python tests/test_real_api.py` | Real OpenF1 + FastF1 endpoints, MCP wiring |
| Full CI gate | all | `uv run pytest tests/ -q --cov=auto_f1 --cov-report=term-missing` | 185 tests, coverage ≥ 85% |

> Note: `tests/test_real_api.py` calls live endpoints and will fail if OpenF1 or
> FastF1 is unreachable. FastF1 caches downloaded sessions in `~/.cache/fastf1`
> (override with `FASTF1_CACHE`).

### FastF1 archive access (Dec 2026)

Since ~2026-10-15, Formula 1 requires an **F1TV Access/Pro/Premium account**
for live-timing archive requests (`livetiming.formula1.com/static/*` returns
**401**; the public mirror `livetiming-mirror.fastf1.dev` returns **404** and
does not rehost data). This is a platform/auth change, not an `auto_f1`
regression — uncached FastF1 calls raise `DataNotLoadedError` (or return
per-session `error: "lap data unavailable upstream"` from
`f1_driver_weekend_compare`).

**Recovery path** (not yet adopted): upgrade `fastf1` to **≥ 3.9.0** (auth
support added in v3.9.0; 3.10.0 is latest) and authenticate with F1TV
credentials (`fastf1.AuthManager` / `F1_USERNAME` + `F1_PASSWORD`). Until then,
only previously cached FastF1 sessions (in `~/.cache/fastf1`) are readable.

## Running the Server

```bash
uv run auto-f1-mcp        # stdio MCP server (also: uv run python -m auto_f1.server)
uvx --isolated auto-f1-mcp # install and run from PyPI
```

### Installed Claude Desktop Config

```json
{
  "mcpServers": {
    "auto_f1": {
      "command": "uvx",
      "args": ["auto-f1-mcp"]
    }
  }
}
```

## Manual Tool Checks (in a REPL)

```python
import asyncio
from mcp.server.fastmcp import FastMCP
from auto_f1.server import mcp

async def main():
    tools = {t.name: t for t in await mcp.list_tools()}
    print("Tool count:", len(tools))  # 47

asyncio.run(main())
```

## Verification Checklist

1. **Unit + coverage**: `uv run ruff check auto_f1/ tests/` → `uv run mypy auto_f1/` → `uv run pytest tests/ -q --cov=auto_f1`
2. **Real API suite**: `uv run python tests/test_real_api.py` (prints `🎉 ALL TESTS PASSED`)
3. **Wheel entry point**: `uv build` then run the built console script, not just `import`:
   ```bash
   uvx --isolated --from ./dist/auto_f1_mcp-*.whl auto-f1-mcp \
     <<< '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}'
   ```
4. **Cold-start from PyPI** (post-publish):
   ```bash
   uvx --isolated --refresh auto-f1-mcp
   ```

> Why step 3 matters: `v0.1.2` imported fine but `uvx auto-f1-mcp` failed with
> "executable not provided" because `[project.scripts]` was `auto-f1` instead of
> `auto-f1-mcp`. Import tests cannot catch a missing entry point.

## Tool Inventory (47)

| Group | Tools |
|---|---|
| Race overview (6) | `f1_next_race`, `f1_meetings`, `f1_session_info`, `f1_latest_session`, `f1_weekend_format`, `f1_race_positions` |
| Drivers & pace (7) | `f1_drivers`, `f1_driver_laps`, `f1_tire_strategy`, `f1_sector_best`, `f1_pace_consistency`, `f1_pace_chart`, `f1_driver_compare` |
| Pit stops & overtakes (5) | `f1_pit_analysis`, `f1_pit_stop_durations`, `f1_overtake_timeline`, `f1_official_overtakes`, `f1_gap_evolution` |
| Telemetry & race control (4) | `f1_car_data`, `f1_weather`, `f1_team_radio`, `f1_race_control_messages` |
| Live polling (2) | `f1_live_snapshot`, `f1_race_control_since` |
| Sprint (3) | `f1_session_classification`, `f1_sprint_grid_effect`, `f1_quali_pace_prediction` |
| Weekend compare (1) | `f1_driver_weekend_compare` |
| Reports (4) | `f1_gather_race_data`, `f1_generate_race_report`, `f1_save_race_report`, `f1_race_summary_prompt` |
| LLM prompts (2) | `f1_race_analysis`, `f1_race_report` |
| Standings (1) | `f1_current_standings` |
| FastF1 history (6) | `f1_season_schedule`, `f1_historical_results`, `f1_historical_laps`, `f1_telemetry`, `f1_historical_weather`, `f1_session_summary` |
| Historical archive — Jolpica (6) | `f1_archive_results`, `f1_archive_qualifying`, `f1_archive_standings`, `f1_archive_laps`, `f1_archive_pitstops`, `f1_archive_sprint` |

Plus 1 resource (`f1://standings`), 1 resource template (`f1://schedule/{year}`), and 2 prompts (`race_analysis`, `race_report`).

## Real Output Samples

See [tool-cookbook.md](tool-cookbook.md) for example calls and trimmed real API outputs.
