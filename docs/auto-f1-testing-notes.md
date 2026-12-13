# auto_f1 MCP Server Testing Notes

Date: 2026-12-13 (updated from 2026-05-28)
Project: `auto_f1/` (repo root)

## Testing Workflow

### 1. Verify Server Loads
```bash
cd /path/to/auto-f1
uv run python -c "from auto_f1.server import mcp; print('OK')"
```

### 2. Test OpenF1 Client Directly
```bash
curl -s "https://api.openf1.org/v1/championship_drivers?session_key=latest" | python3 -m json.tool | head -20
```

### 3. Test Individual Tools

Tools are registered on the FastMCP instance; call them via `call_tool` (returns
a tuple of content blocks — take `.text` for the JSON string):

```python
import asyncio, json
from mcp.server.fastmcp import FastMCP
from auto_f1.tools import openf1_tools

mcp = FastMCP("test")
openf1_tools.register(mcp)

async def test():
    result = await mcp.call_tool("f1_latest_session", {})
    print(json.loads(result[0].text)["session_name"])

asyncio.run(test())
```

### 4. Full Test Suite

Unit tests (mocked, coverage gate 85% — currently 100%):
```bash
uv run pytest tests/test_coverage.py tests/test_analysis.py --cov=auto_f1
```

Real-API integration tests (hits OpenF1/FastF1, ~10–20s):
```bash
uv run pytest tests/test_real_api.py        # via pytest
uv run python tests/test_real_api.py        # standalone
```

### 5. Register to mcporter (for CLI testing)
If not auto-discovered, add manually:
```bash
mcporter config add auto_f1 \
  --command /path/to/auto-f1/.venv/bin/python \
  --arg "-m" --arg "auto_f1.server" \
  --env PYTHONPATH=/path/to/auto-f1 \
  --scope home
```

## Tools Inventory (30 tools, 2 prompts, 1 resource)

| Tool | Data source | Notes |
|:---|:---|:|
| `f1_current_standings` | OpenF1 | Cross-references championship + drivers (see openf1-api-notes.md) |
| `f1_next_race` / `f1_latest_session` / `f1_session_info` | OpenF1 | Session discovery |
| `f1_race_positions` / `f1_driver_laps` / `f1_tire_strategy` | OpenF1 | Raw per-session data |
| `f1_race_control_messages` / `f1_weather` / `f1_drivers` / `f1_team_radio` | OpenF1 | Raw per-session data |
| `f1_car_data` | OpenF1 | ~3.7 Hz telemetry, evenly downsampled (`max_points`) |
| `f1_live_snapshot` / `f1_race_control_since` | OpenF1 | Poll-based live following (stdio cannot push) |
| `f1_race_summary_prompt` | gather_race_data | Single aggregation source shared with reports/analysis |
| `f1_historical_results` / `f1_historical_laps` / `f1_telemetry` | FastF1 | Historical sessions |
| `f1_historical_weather` / `f1_season_schedule` / `f1_session_summary` | FastF1 | Historical sessions |
| `f1_overtake_timeline` / `f1_pit_analysis` / `f1_sector_best` / `f1_driver_compare` | OpenF1 → `auto_f1/analysis.py` | Computed analysis (pure functions) |
| `f1_gather_race_data` / `f1_generate_race_report` / `f1_save_race_report` | gather_race_data | Reports; save sanitizes filename to basename |
| `f1_race_analysis` / `f1_race_report` | gather_race_data | Tools wrapping the two MCP prompts below |
| Prompts: `race_analysis`, `race_report` | gather_race_data | Real `@mcp.prompt()` entries |
| Resource: `f1://schedule/{year}`, `f1://standings` | FastF1 / OpenF1 | URI-addressable data |

## Fixes Applied

### f1_current_standings — Data Association (2026-05)
**Problem**: Returned raw `championship_drivers` data with only `driver_number` + `points`
**Fix**: Cross-reference with `get_drivers("latest")` to add `full_name` and `team_name`
**File**: `auto_f1/tools/openf1_tools.py` (moved from the original `server.py`)

### Deprecated datetime.utcnow (2026-12, PR #9)
Replaced with `datetime.now(UTC)` in `clients/openf1.py` and
`tools/openf1_tools.py`; output format unchanged (`...Z` suffix).

### pip-audit ignores (2026-12, PR #9)
`PYSEC-2026-3625` and `CVE-2026-114613` (msgpack 1.1.2) are ignored in CI:
`signalrcore 1.0.2` (via fastf1) pins `msgpack==1.1.2` exactly, so the fixed
1.2.x cannot resolve without overriding an upstream pin. Revisit when
signalrcore relaxes the pin.
