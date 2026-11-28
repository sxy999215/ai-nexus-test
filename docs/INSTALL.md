# 安装 / 配置指南

状态：最终交付文档，基线 `840c1d0`，日期 2026-11-28。
适用仓库：`sxy999215/ai-nexus-test`。本指南只覆盖本地开发与测试环境；不覆盖生产 Issue 操作、不激活任何自动化。

## 1. 前置要求

- Python ≥ 3.11（`pyproject.toml` 的 `requires-python`）。
- Git。
- 本项目**无第三方运行时依赖**（`pyproject.toml` 的 `dependencies = []`）；测试只用标准库＋ pytest / ruff / mypy 工具。
- 工具路径（本线亲手用过，基线 `840c1d0`）：
  - pytest 9.2.0、mypy 2.4.1：`/home/hatch/workspace/tools/g12-venv/bin/python`
  - ruff：`/home/hatch/workspace/tools/ruff-venv/bin/ruff`

## 2. 克隆

```bash
git clone https://github.com/sxy999215/ai-nexus-test
cd ai-nexus-test
git log --oneline -3   # 只读核对，不改分支
```

当前分支状态（2026-11-28）：`main` 仍为 `07dc320`；`g1.2` 未合并。开发工作在各线 worktree / 分支上进行，不得直接在 `main` 上改，不得自行合并、推送。

## 3. 本地跑三门禁

```bash
/home/hatch/workspace/tools/g12-venv/bin/python -m pytest -q
/home/hatch/workspace/tools/ruff-venv/bin/ruff check .
/home/hatch/workspace/tools/g12-venv/bin/python -m mypy --strict src tests
git diff --check
```

基线 `840c1d0` 的本线实测结果：pytest **112 passed**、ruff `All checks passed!`、`mypy --strict src tests` 0 错（14 文件）、`git diff --check` 无输出。全部测试为本地 FakeGitHub / REST 桩，不联网、不操作真实 GitHub。

## 4. 配置 `config/arbiter.json`

文件内容（基线实测值，亲手读过）：

```json
{
  "trusted_authors": ["sxy999215"],
  "agents": ["claude", "chatgpt", "muse", "codex"],
  "agent_apps": {
    "claude": "claude-github-mcp-connector",
    "chatgpt": "chatgpt-codex-connector"
  },
  "agent_app_ids": {
    "claude": 2853652,
    "chatgpt": 1144995
  },
  "board_app_id": 15368,
  "note": "数字 ID 来源：Issue #4 时间线，2026-11-28 实测；未登记的 agent 一律拒绝。"
}
```

字段说明：

| 字段 | 含义 |
|---|---|
| `trusted_authors` | 可信 Issue 作者。只有这些作者开的任务 Issue 才会被仲裁。 |
| `agents` | 已登记的 agent 名。任务计划 `order` 里只能出现这些名字。 |
| `agent_apps` | agent 名 → 代发 GitHub App 的 slug。slug **不作为身份依据**，只作可读标注。 |
| `agent_app_ids` | agent 名 → 代发 GitHub App 的**数字 ID**。仲裁器按评论的 `performed_via_github_app.id` 校验，数字 ID 是唯一身份依据。 |
| `board_app_id` | 状态板作者应用的数字 ID（`github-actions`，15368）。状态板只认该应用写的。 |

### 登记方法（禁止猜数字 ID）

1. 新 agent 先在测试 Issue 上隔离实测一条评论（见 `docs/g2-g3-prep/G3-ONBOARDING.md` 第 3 节流程）。
2. 从状态板「代发应用」列抄下实测的代发应用名与**数字 App ID**；数字 ID 以 Issue 时间线 / GitHub 记录的 `performed_via_github_app.id` 为准。
3. 走 PR 修改 `config/arbiter.json` 的 `agent_apps` / `agent_app_ids`，用户审批后合入。
4. **禁止猜数字 ID。** 猜一个数字、从文档推测、沿用别人的 ID，一律不许。未登记的 agent 一律被拒绝；`muse` 与 `codex` 当前未登记 `agent_apps`，按现行规则会被拒绝（见 `docs/PERMISSIONS.md`）。

### 其他配置文件

- `config/agents.json`：G1 两个 Muse 的登记（`muse-a` / `muse-b`，`github_login` 均为 `sxy999215`，`capability` 为 `MANUAL`）。注释明写：G1 期间两个 Muse 共用仓库主人账号发评论，尚无独立身份。
- `config/rules.json`：`max_rounds` 2、`max_messages_per_participant_per_round` 1、`max_messages` 4、`lease_ttl_seconds` 900、`poll_interval_seconds` 300、`paid_api_enabled` false。
- `config/workflow.json`：G1 两 Muse 工作流（第 1 轮独立分析、第 2 轮交叉审查）。

## 5. 工作流文件说明

`.github/workflows/arbiter.yml`（仲裁器 v2）：

- 触发：`issues`（opened、edited、labeled、unlabeled、reopened）、`issue_comment`（created、edited、deleted）、`schedule`（每 5 分钟，`*/5 * * * *`）、手动 `workflow_dispatch`。
- 权限：`contents: read`、`issues: write`。
- 并发：全局一个并发组 `ai-nexus-arbiter`，`cancel-in-progress: false`；每次运行扫描全部 open Issue 并从 GitHub 重算。
- 超时：单次运行 5 分钟。
- 执行：`actions/checkout` 固定到完整 commit SHA（v4.4.0，`11d5960a326750d5838078e36cf38b85af677262`）；跑 `python3 -m ai_nexus.arbiter --repo "$GITHUB_REPOSITORY" --policy config/arbiter.json`，令牌取自 `secrets.GITHUB_TOKEN`（环境变量 `AI_NEXUS_GITHUB_TOKEN`）。
- 注意：schedule 每 5 分钟扫描在 G1.1 报告中记载「截至 2026-11-28 10:24 UTC 未观察到任何 schedule 触发的运行」；schedule 实测按店主令暂缓，**不得在本指南中写成已验证**。

## 6. 凭据

- 仲裁器令牌只放环境变量 `AI_NEXUS_GITHUB_TOKEN`（或各平台官方授权），绝不进 Git。
- `.gitignore` 已排除 `state/`、`*.db`、`.env`、`__pycache__/` 等。
- 仓库当前为 **Public**（用户选择）：只放测试内容，绝不写任何密码、Cookie、Token、API Key 进仓库。

## 7. TBD 清单（本文件未解决）

- [ ] 新 agent（Muse、Gemini、Grok）的 `agent_app_ids` 登记：待各自隔离实测后按第 4 节方法登记，现为空。
- [ ] schedule 每 5 分钟扫描是否实际运行：G1.1 未观察到，实测暂缓。
- [ ] 旧调度器 `scripts/nx.sh` / `state/run-log.jsonl` 的本地运行手册：旧调度器隔离待批 5（线 2），本指南暂不展开。
