# AGENTS.md — auto_f1

> 工作区基线见上级 `../AGENTS.md`；本文件只放本项目长期稳定约束。

## 名称三态（不可混淆）

| 维度 | 名称 | 出现位置 |
|---|---|---|
| **发行名**（PyPI / Registry） | `auto-f1-mcp` | `pyproject.toml` `name`、`server.json` `name`/`identifier`、PyPI pending publisher |
| **仓库名** | `auto-f1` | GitHub repo、`pyproject.toml` Homepage/Repository/Issues、README clone 指令 |
| **import 包** | `auto_f1` | `auto_f1/` 目录、`from auto_f1.server import mcp` |
| **CLI 入口** | `auto-f1-mcp` | `[project.scripts]` 键，必须与发行名一致，否则 `uvx auto-f1-mcp` 报 "not provided by package" |
| **Registry 全名** | `io.github.Golden0Voyager/auto-f1-mcp` | `server.json` `name`、README `mcp-name` token |

**红线**：

- 仓库名 **不要改** — PyPI trusted publisher 的 OIDC claim 含仓库名字符串，改名即失配
- PyPI 项目名 **不要改回** `auto-f1` — pending publisher 登记的就是 `auto-f1-mcp`
- 发版前必须**三处同步**：`pyproject.toml`、`server.json`、README `mcp-name` token
- `mcp-name` token 随 wheel 元数据发布，Registry 校验靠它 — 必须与 `server.json` 的 `name` 完全一致

## 发版 checklist（每个版本）

```bash
# 1. 改版本号（先做，后面都依赖它）
#    pyproject.toml: version = "X.Y.Z"

# 2. 重新锁定 lockfile
uv lock

# 3. 本地验证（CI 同款）
uv run ruff check auto_f1/ tests/
uv run mypy auto_f1/
uv run pytest tests/ --cov --cov-report=term-missing   # 必须 ≥85%

# 4. 构建 wheel 并做锁无关冒烟（直接跑可执行文件，import 不能证明入口点存在）
uv build
python3 scripts/smoke_wheel_install.py
# 期望：PASS: the published wheel installs lock-free and speaks MCP.

# 5. 提交（版本 bump 连同 lock 与 server.json）
git add pyproject.toml uv.lock server.json
git commit -m "chore(release): bump version to X.Y.Z"
git push origin main

# 6. 打附注 tag 并推送 — 自动触发 release.yml 单条流水线
git tag -a vX.Y.Z -m "vX.Y.Z — 一句话标题\n\n要点 1\n要点 2"
git push origin vX.Y.Z

# 7. 验证发布链路（7 个 job：test/build/smoke/publish-pypi/publish-registry/release/verify）
gh run list --workflow=release.yml --limit 1           # 应 success
curl -s https://pypi.org/pypi/auto-f1-mcp/json | \
  python3 -c 'import json,sys; print(json.load(sys.stdin)["info"]["version"])'

# 8. 冷启动验证 PyPI 可执行入口（必须直接运行命令，不能只 import）
uvx --isolated --refresh auto-f1-mcp
# 期望：Installed ... packages；随后进入 MCP stdio 服务日志
```

**恢复路径**（release.yml 为 tag-only 触发，无 workflow_dispatch）：`gh run rerun <run-id> --failed`
重跑失败 job — PyPI 靠 `skip-existing` 跳过已上传文件，Release 步骤幂等（`view || create`）；
build/smoke 期失败可删 tag 重打（先确认无 tag protection）。完整决策树见规范 §8.4。

**PyPI 首次发布一次性配置**（已完成，仅记录）：

1. https://pypi.org/manage/account/publishing/ → Add pending publisher
2. 项目名 `auto-f1-mcp` · 仓库 `Golden0Voyager/auto-f1` · workflow `pypi-publish.yml` · environment `pypi`
3. 首次成功后 PyPI 自动建项目，pending 记录自动转正式 publisher

## 已知约束（不要重复踩坑）

- `signalrcore`（fastf1 依赖链）**始终精确钉死 msgpack**（1.0.2 钉 `msgpack==1.1.2`，1.0.4+ 钉 `msgpack==1.2.4`）：新 msgpack CVE 必须等 signalrcore 发版才能修，期间在 `ci.yml` 加 `--ignore-vuln` 并注释原因（PYSEC-2026-3625 / CVE-2026-114613 两条 high 已随 signalrcore 1.1.0 + msgpack 1.2.4 升级解除，ignore 已删）
- `datetime.utcnow()` 在 Python 3.12 弃用 — 用 `datetime.now(UTC)`
- `server.json` 的 `description` ≤ 100 字符，Registry 校验 422 拒绝超长
- hatchling 按项目名猜包目录，发行名 ≠ import 包名时必须显式声明 `[tool.hatch.build.targets.wheel] packages = ["auto_f1"]`
- 时间戳一致性：OpenF1 返回 `+00:00`，本地生成 `Z` — 比较/排序前先 normalize 成同一种
- MCP over stdio **无法推送**，实时告警靠客户端轮询（见 `f1_live_snapshot` / `f1_race_control_since` 的 docstring）
- `f1_current_standings` 与 `f1://standings` 各自 `asyncio.gather` 并行，不要回退成串行 await
- `pypa/gh-action-pypi-publish` 钉扎必须用 **release/v1 分支头的 commit SHA**（如 `7245906f...`，注释写 `# release/v1`），不能用 release tag 的 SHA：action 以 `github.action_ref` 作 ghcr 镜像标签，ghcr 上只有 commit-SHA/分支标签，钉 tag 对象 SHA 会在 publish-pypi 期 `docker: not found` 失败（v0.1.5 首发实测）

## 测试

- `tests/test_coverage.py`（mock 全覆盖）— CI 必跑
- `tests/test_real_api.py`（真实 API 冒烟）— CI 也会收集；跑不动时 `uv run python tests/test_real_api.py` 单独执行
- 改客户端代码后跑一次 `uv run python tests/test_real_api.py` 验证 API 契约未漂移

## CI

`.github/workflows/ci.yml` 全套门禁：ruff → mypy（软）→ bandit → pip-audit → pytest+cov（release.yml 经 `workflow_call` 复用同一套）
`.github/workflows/release.yml`：tag `v*` 触发单条流水线 — test → build（版本守卫 + schema 校验 + 一次构建）→ smoke（锁无关装 wheel + MCP 握手）→ publish-pypi（OIDC + `skip-existing`）→ publish-registry（cosign 验签 + mcp-publisher，`needs: publish-pypi`）→ release（GitHub Release，幂等）→ verify（PyPI 字节比对 + 反装握手）

**任何门禁失败都先排查依赖漂移**（`uv lock --upgrade-package <pkg>` 解不动的 CVE 加 ignore 并注释原因），不要绕过。

- **OpenF1 字段陷阱（已实测 2026-12，session 11432/11436）**：`/laps` 的计时段字段是 `duration_sector_1/2/3`（不是 `sector_1/2/3`，三段之和 = `lap_duration`；工具输出经 `SECTOR_FIELDS` 重命名为 `sector_N`）；进站圈**没有** `pit_in_time`/`pit_out_time` 字段，必须用 `/pit` 的 `lap_number` 关联（`drop_in_laps`）+ `is_pit_out_lap`；`/laps` **没有** `deleted` 字段；Sprint 与正赛共用 `session_type="Race"`，需按 `session_name` 区分；`/sessions` 无 `round_number`。写夹具时用真实字段名，否则 mock 全绿而真实数据为空。
- **FastF1 依赖 `fastf1==3.8.3` 无认证支持**：F1 归档已强制 F1TV 认证；升级认证与恢复步骤见 `docs/auto-f1-testing-notes.md`。
- **Sprint 与 Race 同属 `session_type="Race"`**：区分只能靠 `session_name`（`Race` vs `Sprint`）。任何「最近/下一场正赛」查询都要用 `is_grand_prix()` 过滤，否则会拿到冲刺赛。
- **优先用官方端点而非推断**：`/overtakes`（官方超车）、`/pit`（实测停站时长）、`/session_result`（权威成绩）优于从 positions/laps/stints 推断。

## 发布流水线参照

- 发版参照 `/Users/hainingyu/Code/docs/infra/github-actions/release-pipeline-standard.md`（2026-12-15 更新，含 v0.1.15 实战记录、恢复决策树与自检清单）。
- 现状：已接入单条 `release.yml`（tag → test → build → smoke → publish-pypi → publish-registry → release → verify），旧 `pypi-publish.yml` / `publish-mcp.yml` 已删除；本文件原有的发版 checklist 继续有效。
- **PyPI Trusted Publisher**：单一 publisher — Workflow `release.yml` · Environment `pypi`（过渡期已随 v0.1.5 首发成功收口，旧 `pypi-publish.yml` 条目已删）。若需重建，四字段须精确：Owner=`Golden0Voyager` · Repository=`auto-f1` · Workflow=`release.yml` · Environment=`pypi`。
