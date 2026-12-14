# Auto F1 🏎️

<!-- mcp-name: io.github.Golden0Voyager/auto-f1-mcp -->

**AI-Powered F1 Analysis & Real-time Intelligence**

[![PyPI version](https://badge.fury.io/py/auto-f1-mcp.svg)](https://badge.fury.io/py/auto-f1-mcp)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-Compatible-orange.svg)](https://modelcontextprotocol.io/)

[中文文档](README.zh-CN.md)

---

## Overview

Auto F1 is a Model Context Protocol (MCP) server that provides AI agents with comprehensive Formula 1 data access — from real-time race telemetry to historical analysis. It combines the [OpenF1 API](https://openf1.org) for live data and [FastF1](https://docs.fastf1.dev/) for historical telemetry.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    auto_f1 MCP Server                │
├──────────────┬──────────────┬───────────────────────┤
│  OpenF1 Tools│  FastF1 Tools│  Reports & Prompts    │
├──────────────┴──────────────┴───────────────────────┤
│                    Data Layer                        │
├────────────────────┬────────────────────────────────┤
│  OpenF1 API        │  FastF1 Library                │
│  (Real-time)       │  (Historical)                  │
│  - Lap times       │  - Full telemetry              │
│  - Positions       │  - Tire data                   │
│  - Tire strategy   │  - Weather                     │
│  - Race Control    │  - Season schedule             │
│  - Team radio      │                                │
└────────────────────┴────────────────────────────────┘
```

## MCP Tools

### OpenF1 Real-time Tools

| Tool | Description |
|------|-------------|
| `f1_next_race` | Get next upcoming race info |
| `f1_current_standings` | Current championship standings (drivers + constructors) |
| `f1_session_info` | Query sessions by year/country/type |
| `f1_race_positions` | Race final positions |
| `f1_driver_laps` | Lap-by-lap data for a driver |
| `f1_tire_strategy` | Tire stints for all drivers |
| `f1_race_control_messages` | Race Control messages (flags, SC, penalties) |
| `f1_weather` | Session weather data |
| `f1_drivers` | Driver list for a session |
| `f1_latest_session` | Most recent session in database |
| `f1_team_radio` | Team radio clip metadata |
| `f1_car_data` | High-frequency car telemetry for a driver (speed, throttle, brake, gear, DRS), downsampled |
| `f1_live_snapshot` | Compact live snapshot — current standings, latest weather, recent race control |
| `f1_race_control_since` | Race-control messages after a timestamp (for live polling) |
| `f1_race_summary_prompt` | Structured data prompt for AI analysis |

### FastF1 Historical Tools

| Tool | Description |
|------|-------------|
| `f1_historical_results` | Race results for any historical GP |
| `f1_historical_laps` | Driver lap data from historical sessions |
| `f1_telemetry` | Detailed telemetry for a specific lap (speed, throttle, brake, gear) |
| `f1_historical_weather` | Weather data for a historical GP race session |
| `f1_season_schedule` | Full season calendar |
| `f1_session_summary` | Session summary — top 10, event info |

### Historical Archive Tools (Jolpica-F1)

Free Ergast successor covering 1950–present without F1TV auth; no sector times or telemetry.

| Tool | Description |
|------|-------------|
| `f1_archive_results` | Race results with grid, status, time, points |
| `f1_archive_qualifying` | Qualifying results with Q1/Q2/Q3 times |
| `f1_archive_standings` | Driver or constructor standings for a season/round |
| `f1_archive_laps` | Per-lap times and positions (paginated, bounded) |
| `f1_archive_pitstops` | Pit stops with lap and stop duration (paginated) |
| `f1_archive_sprint` | Sprint results (2021+); marks unavailable rounds |

### Analysis Tools

| Tool | Description |
|------|-------------|
| `f1_overtake_timeline` | Position-change timeline and per-driver gains/losses |
| `f1_pit_analysis` | Stint pace, tire degradation, and inferred pit stops |
| `f1_sector_best` | Best lap/sector per driver, overall sector winners, speed traps |
| `f1_driver_compare` | Head-to-head pace comparison of two drivers |
| `f1_quali_pace_prediction` | Driver ranking by mean % gap to session-fastest qualifying lap |
| `f1_pace_consistency` | Race pace mean/stdev/worst-gap per driver |
| `f1_pace_chart` | Unicode bar chart of per-driver race pace |
| `f1_driver_weekend_compare` | One driver's pace across FP → Q → R (FastF1) |
| `f1_official_overtakes` | Official overtake log with head-to-head pairs |
| `f1_pit_stop_durations` | Measured pit/stop/lane durations per driver |
| `f1_gap_evolution` | Evenly sampled gap-to-leader trend for one driver |
| `f1_session_classification` | Authoritative result — points, gap, DNF/DNS/DSQ |
| `f1_meetings` | Race weekend metadata for a season |
| `f1_weekend_format` | Weekend session list; sprint vs conventional format |
| `f1_sprint_grid_effect` | Sprint classification and its Grand Prix grid effect |

### Report Tools

| Tool | Description |
|------|-------------|
| `f1_gather_race_data` | Gather comprehensive race data for reports |
| `f1_generate_race_report` | Generate full Markdown race report |
| `f1_save_race_report` | Generate a race report and save it to `reports/` |

### MCP Resources

| URI | Description |
|-----|-------------|
| `f1://schedule/{year}` | Season calendar with all GP events |
| `f1://standings` | Current championship standings |

### MCP Prompts

| Prompt | Description |
|--------|-------------|
| `race_analysis` | Structured prompt for AI race analysis |
| `race_report` | Full Markdown race report as prompt |

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

### Installation

From PyPI (no clone needed — `uvx` fetches the latest release):

```bash
uvx auto-f1-mcp
```

From source:

```bash
git clone https://github.com/Golden0Voyager/auto-f1.git
cd auto-f1
uv sync
uv run auto-f1
```

### Use with Claude Desktop

Add to your Claude Desktop MCP config (`claude_desktop_config.json`):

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

### Use with Claude Code

```bash
claude mcp add auto_f1 uv run --directory /path/to/auto-f1 auto-f1
```

## Project Structure

```
auto_f1/
├── auto_f1/
│   ├── server.py           # MCP server entry point
│   ├── analysis.py         # Pure race-analysis computations
│   ├── utils.py            # Shared utilities
│   ├── clients/
│   │   ├── openf1.py       # OpenF1 API client
│   │   └── fastf1_client.py # FastF1 wrapper
│   ├── tools/
│   │   ├── openf1_tools.py # Real-time data tools
│   │   ├── fastf1_tools.py # Historical data tools
│   │   ├── analysis_tools.py # Computed analysis tools
│   │   ├── report_tools.py # Report generation
│   │   ├── resources.py    # MCP Resources
│   │   └── prompts.py      # MCP tools + Prompts
│   └── reports/
│       └── generator.py    # Report generator
├── tests/
│   ├── test_coverage.py    # Unit tests with mocks
│   └── test_analysis.py    # Analysis computation tests
├── pyproject.toml
└── README.md
```

## Testing

```bash
uv run python tests/test_real_api.py
```

## Dependencies

| Package | Purpose |
|---------|---------|
| [mcp](https://github.com/modelcontextprotocol/python-sdk) | MCP server framework |
| [httpx](https://github.com/encode/httpx) | Async HTTP client |
| [fastf1](https://docs.fastf1.dev/) | F1 historical telemetry |
| [pandas](https://pandas.pydata.org/) | Data processing |
| [pydantic](https://docs.pydantic.dev/) | Data validation |

## Roadmap

- [x] MCP Server — 47 F1 data tools, 1 resource + 1 resource template, 2 prompts
- [x] Modular architecture
- [x] Real API integration tests
- [x] Computed analysis — overtakes, tire degradation, sectors, head-to-head
- [x] Live race following via polling tools (MCP over stdio cannot push)
- [x] AI post-race analysis report auto-generation — report now carries computed sections (position changes, pit stops, pace consistency)
- [x] Qualifying prediction model — `f1_quali_pace_prediction` (cross-circuit normalised pace ranking)
- [x] Driver comparison visualization — `f1_pace_chart`, `f1_driver_weekend_compare`

## Documentation

- [OpenF1 API notes](docs/openf1-api-notes.md) — endpoint reference and field pitfalls
- [Testing notes](docs/auto-f1-testing-notes.md) — 47 tools, test suites, and smoke checks
- [Tool cookbook](docs/tool-cookbook.md) — real tool calls and sample outputs

## Glama Score & Online Testing

[![Golden0Voyager/auto-f1 MCP server](https://glama.ai/mcp/servers/Golden0Voyager/auto-f1/badges/score.svg)](https://glama.ai/mcp/servers/Golden0Voyager/auto-f1)

On the Glama listing page you can browse the 47 tools this server provides, its quality score, and test tool calls online via the [MCP Inspector](https://glama.ai/mcp/inspector) (no credentials required — all data sources are free).

## License

MIT © [Haining Yu](https://github.com/Golden0Voyager)
