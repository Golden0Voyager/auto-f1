# Auto F1 🏎️

<!-- mcp-name: io.github.Golden0Voyager/auto-f1-mcp -->

**AI 驱动的 F1 赛事分析与实时情报系统**

[![PyPI version](https://badge.fury.io/py/auto-f1-mcp.svg)](https://badge.fury.io/py/auto-f1-mcp)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-Compatible-orange.svg)](https://modelcontextprotocol.io/)

[English](README.md)

---

## 概述

Auto F1 是一个 MCP (Model Context Protocol) 服务器，为 AI 智能体提供全面的 F1 数据访问能力 —— 从实时比赛遥测到历史分析。它整合了 [OpenF1 API](https://openf1.org) 的实时数据和 [FastF1](https://docs.fastf1.dev/) 的历史遥测数据。

## 架构

```
┌─────────────────────────────────────────────────────┐
│                    auto_f1 MCP Server                │
├──────────────┬──────────────┬───────────────────────┤
│  OpenF1 工具  │  FastF1 工具  │  报告 & 提示词        │
├──────────────┴──────────────┴───────────────────────┤
│                    数据层                            │
├────────────────────┬────────────────────────────────┤
│  OpenF1 API        │  FastF1 库                     │
│  (实时数据)         │  (历史数据)                     │
│  - 圈速            │  - 完整遥测                     │
│  - 位置            │  - 轮胎数据                     │
│  - 轮胎策略        │  - 天气数据                     │
│  - Race Control    │  - 赛程表                      │
│  - 车队电台        │                                │
└────────────────────┴────────────────────────────────┘
```

## MCP 工具

### OpenF1 实时数据工具

| 工具 | 说明 |
|------|------|
| `f1_next_race` | 获取下一场比赛信息 |
| `f1_current_standings` | 当前积分榜（车手 + 车队） |
| `f1_session_info` | 按年份/国家/类型查询赛事 |
| `f1_race_positions` | 比赛最终排名 |
| `f1_driver_laps` | 车手逐圈数据 |
| `f1_tire_strategy` | 全场轮胎策略 |
| `f1_race_control_messages` | Race Control 消息（旗语/安全车/罚时） |
| `f1_weather` | 比赛天气数据 |
| `f1_drivers` | 赛事车手列表 |
| `f1_latest_session` | 数据库中最新赛事 |
| `f1_team_radio` | 车队电台元数据 |
| `f1_car_data` | 车手高频遥测（速度/油门/刹车/档位/DRS），自动降采样 |
| `f1_live_snapshot` | 实时快照 — 当前排名、最新天气、近期 Race Control |
| `f1_race_control_since` | 某时间点之后的 Race Control 消息（实时轮询用） |
| `f1_race_summary_prompt` | AI 分析用结构化数据提示词 |

### FastF1 历史数据工具

| 工具 | 说明 |
|------|------|
| `f1_historical_results` | 历史大奖赛比赛结果 |
| `f1_historical_laps` | 历史赛事车手圈速数据 |
| `f1_telemetry` | 特定圈详细遥测（速度/油门/刹车/档位） |
| `f1_historical_weather` | 历史大奖赛正赛天气数据 |
| `f1_season_schedule` | 赛季完整赛历 |
| `f1_session_summary` | 赛事摘要 — 前十名与赛事信息 |

### 历史归档工具（Jolpica-F1）

Ergast 的免费继任者，覆盖 1950 至今且无需 F1TV 认证；不含计时段与遥测数据。

| 工具 | 说明 |
|------|------|
| `f1_archive_results` | 比赛结果（发车位、状态、用时、积分） |
| `f1_archive_qualifying` | 排位赛结果（Q1/Q2/Q3 成绩） |
| `f1_archive_standings` | 车手或车队赛季/分站积分榜 |
| `f1_archive_laps` | 逐圈用时与位置（自动分页、条数边界） |
| `f1_archive_pitstops` | 停站圈数与时长（自动分页） |
| `f1_archive_sprint` | 冲刺赛结果（2021 起；无冲刺赛时明确标注） |

### 计算分析工具

| 工具 | 说明 |
|------|------|
| `f1_overtake_timeline` | 位置变化时间线与每位车手的升降位数 |
| `f1_pit_analysis` | 每段节奏、轮胎衰减与进站推断 |
| `f1_sector_best` | 每位车手最佳圈/计时段、全场计时段王者、尾速 |
| `f1_driver_compare` | 双车手正面交锋节奏对比 |
| `f1_quali_pace_prediction` | 按相对每场最快排位圈的百分比差距排名车手 |
| `f1_pace_consistency` | 每位车手正赛节奏的均值/标准差/极差 |
| `f1_pace_chart` | 每位车手正赛节奏的 Unicode 柱状图 |
| `f1_driver_weekend_compare` | 单个车手 FP → Q → R 的节奏变化（FastF1） |
| `f1_official_overtakes` | 官方超越记录与两两对决统计 |
| `f1_pit_stop_durations` | 实测停站时长（pit/stop/lane） |
| `f1_gap_evolution` | 单车手与领先者差距的等距采样趋势 |
| `f1_session_classification` | 权威成绩 — 积分、差距、DNF/DNS/DSQ |
| `f1_meetings` | 赛季分站周末元数据 |
| `f1_weekend_format` | 周末赛程与赛制（冲刺/常规） |
| `f1_sprint_grid_effect` | 冲刺成绩及其对正赛发车顺位的影响 |

### 报告工具

| 工具 | 说明 |
|------|------|
| `f1_gather_race_data` | 汇总比赛综合数据 |
| `f1_generate_race_report` | 生成完整 Markdown 比赛报告 |
| `f1_save_race_report` | 生成比赛报告并保存到 `reports/` |

### MCP 资源

| URI | 说明 |
|-----|------|
| `f1://schedule/{year}` | 赛季赛历（所有大奖赛） |
| `f1://standings` | 当前积分榜 |

### MCP 提示词

| 提示词 | 说明 |
|--------|------|
| `race_analysis` | AI 赛事分析结构化提示词 |
| `race_report` | 完整 Markdown 报告提示词 |

## 快速开始

### 前置要求

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) 包管理器

### 安装

从 PyPI 安装（无需 clone，`uvx` 自动拉取最新版）：

```bash
uvx auto-f1-mcp
```

从源码安装：

```bash
git clone https://github.com/Golden0Voyager/auto-f1.git
cd auto-f1
uv sync
uv run auto-f1
```

### 在 Claude Desktop 中使用

添加到 Claude Desktop MCP 配置文件（`claude_desktop_config.json`）：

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

### 在 Claude Code 中使用

```bash
claude mcp add auto_f1 uv run --directory /path/to/auto-f1 auto-f1
```

## 项目结构

```
auto_f1/
├── auto_f1/
│   ├── server.py           # MCP 服务器入口
│   ├── analysis.py         # 纯计算赛事分析函数
│   ├── utils.py            # 共享工具函数
│   ├── clients/
│   │   ├── openf1.py       # OpenF1 API 客户端
│   │   └── fastf1_client.py # FastF1 封装
│   ├── tools/
│   │   ├── openf1_tools.py # 实时数据工具
│   │   ├── fastf1_tools.py # 历史数据工具
│   │   ├── analysis_tools.py # 计算分析工具
│   │   ├── report_tools.py # 报告生成
│   │   ├── resources.py    # MCP 资源
│   │   └── prompts.py      # MCP 工具 + 提示词
│   └── reports/
│       └── generator.py    # 报告生成器
├── tests/
│   ├── test_coverage.py    # Mock 单元测试
│   ├── test_analysis.py    # 计算分析测试
│   └── test_real_api.py    # 真实 API 集成测试
├── pyproject.toml
└── README.md
```

## 测试

```bash
uv run python tests/test_real_api.py
```

## 依赖

| 包 | 用途 |
|----|------|
| [mcp](https://github.com/modelcontextprotocol/python-sdk) | MCP 服务器框架 |
| [httpx](https://github.com/encode/httpx) | 异步 HTTP 客户端 |
| [fastf1](https://docs.fastf1.dev/) | F1 历史遥测数据 |
| [pandas](https://pandas.pydata.org/) | 数据处理 |
| [pydantic](https://docs.pydantic.dev/) | 数据验证 |

## 路线图

- [x] MCP 服务器 — 47 个 F1 数据工具、1 资源 + 1 资源模板、2 提示词
- [x] 模块化架构
- [x] 真实 API 集成测试
- [x] 计算分析 — 超车、轮胎衰减、计时段、双车手对比
- [x] 轮询式赛事实时跟进（MCP stdio 无法推送，如实标注）
- [x] AI 赛后分析报告自动生成 — 报告内置计算段（位置变化、进站、节奏一致性）
- [x] 排位赛预测模型 — `f1_quali_pace_prediction`（跨赛道归一化节奏排名）
- [x] 车手对比可视化 — `f1_pace_chart`、`f1_driver_weekend_compare`

## 文档

- [OpenF1 API 笔记](docs/openf1-api-notes.md) — 端点参考与字段陷阱
- [测试笔记](docs/auto-f1-testing-notes.md) — 47 个工具、测试套件与冒烟检查
- [工具 Cookbook](docs/tool-cookbook.md) — 真实调用与输出样例

## 许可证

MIT © [Haining Yu](https://github.com/Golden0Voyager)
