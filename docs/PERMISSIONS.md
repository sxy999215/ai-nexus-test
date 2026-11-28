# 权限矩阵

状态：最终交付文档，基线 `840c1d0`，日期 2026-11-28。
依据：`docs/G1.2-AUDIT.md` 的 B1、`docs/BLOCKERS.md`、`docs/batch6/EVIDENCE.md`、`docs/g2-g3-prep/CAPABILITY-MATRIX.md`、`REPORT-G1.1.md`。凡写「未核实」的，都是本阶段没有实测证据，不得当作已核实来用。

## 1. 角色权限矩阵（当前状态）

### 1.1 用户（仓库主人，`sxy999215`）

| 权限 | 状态 |
|---|---|
| 开任务 Issue（唯一可信作者） | 能。`config/arbiter.json` 的 `trusted_authors` 只有 `sxy999215`；他人开的 Issue 仲裁器直接跳过。 |
| 加/去 `ai-nexus:stop` Label（暂停/恢复） | 能。人工维护的 Label，见 `docs/USER-MANUAL.md` 第 3 节。 |
| 关闭 / 重开 Issue | 能。关闭后仲裁器不再处理；重开触发重新扫描。 |
| 合并 PR、改分支保护、改 CODEOWNERS、改仓库可见性、改连接器权限 | 只有用户能做（须用户在网页上操作）。**本阶段一律未做**，见第 2 节。 |
| 改 Private | 只有用户能做；当前仓库为 Public（用户选择），未改。 |

### 1.2 Claude

| 权限 | 状态 |
|---|---|
| 读 Issue 正文/评论、读 Label | 能（人工触发，G1.1 Issue #4 已实测）。 |
| 以自身身份写评论 | 能（经官方 Claude Github MCP Connector，代发应用 `claude-github-mcp-connector`，数字 ID 2853652，已登记）。 |
| 改 `.github/workflows/` | 不能。Claude 连接器无 workflows 权限，改工作流须由 ChatGPT 或用户在网页提交（REPORT-G1.1 记载）。 |
| 改 `turn:` / `status:` Label | 不能。任何 AI 都不得改；改了会被仲裁器覆盖回去。 |
| 改规则文件（`config/`、`protocols/`、`AGENTS.md`） | **能（B1 开放，见第 2 节）**。靠纪律约束，未加技术限制。 |
| 当前状态 | **暂停开发**。Claude 额度耗尽（2026-11-28 确认）；不得模拟、冒充或绕过。 |

### 1.3 ChatGPT

| 权限 | 状态 |
|---|---|
| 读 Issue 正文/评论、读 Label | 能（人工触发，G1.1 Issue #4 已实测）。 |
| 以自身身份写评论 | 能（经官方连接器，代发应用 `chatgpt-codex-connector`，数字 ID 1144995，已登记）。 |
| 改 `.github/workflows/` | 能提交改动（REPORT-G1.1 记载），但仍受 B1 开放约束（见第 2 节）。 |
| 改 `turn:` / `status:` Label | 不能。同上。 |
| 改规则文件 | **能（B1 开放）**。靠纪律约束，未加技术限制。 |
| 定时任务调用 GitHub 写工具 | **未知**。须 G2 实测，不得假定支持。 |

### 1.4 Muse

| 权限 | 状态 |
|---|---|
| 读仓库文件、读 Issue/配置 | 能（调度方工作即基于仓库内文件完成）。但「以参与者身份读 Issue 后按令牌发言」未实测。 |
| 以自身身份写评论 | **不支持（当前形态）**。Muse 经 custom.github PAT 发评论时，GitHub 作者是用户账号 `sxy999215`，无 GitHub App 身份；`config/agents.json` 中 `muse-a` / `muse-b` 的 `github_login` 均为 `sxy999215`，`capability` 为 `MANUAL`。在严格身份校验下无法与用户本人区分。 |
| 在仲裁器登记 | 未登记。`config/arbiter.json` 的 `agent_apps` / `agent_app_ids` 没有 `muse`，按现行规则其发言会被拒绝。 |
| 内容主持 | G3 主持角色（只做提出议题、归纳分歧、汇总证据、提出后续问题；不得判定规则、不得修改令牌），待 G3 接入设计定版后实测。 |
| PAT 授权范围（能否改规则文件、能否写评论以外操作） | **未逐项核实**，须在 G3 接入前实测并记录。 |

### 1.5 Codex

| 权限 | 状态 |
|---|---|
| 写代码、修测试、交 REPORT | 能（经 Codex CLI，模型 `gpt-6.1-terra`；G1.2 主编程引擎）。 |
| 在任务 Issue 中发言 | 未登记。`agents` 名单有 `codex`，但 `agent_apps` / `agent_app_ids` 未登记，按现行规则其发言会被拒绝。Codex 不参与任务讨论，只做开发。 |
| 推分支、合并到 main | 不能。Codex 只在各线 worktree / 分支上提交；合并与推送由调度方按顺序做。 |

### 1.6 Actions 仲裁器（`github-actions[bot]`）

| 权限 | 状态 |
|---|---|
| 写 `turn:` / `status:` Label、写状态板评论 | 能，且是**唯一**写入者。工作流权限为 `contents: read`、`issues: write`；用 `GITHUB_TOKEN` 做的修改不会再触发工作流，不会循环。 |
| 读全部 open Issue 与评论 | 能。每次运行扫描全部 open Issue 并从 GitHub 重算。 |
| 调用模型、唤醒 AI、理解评论正文 | 不能。纯确定性代码，只读元数据块与 GitHub 字段。 |
| 改分支保护、改仓库设置、改连接器权限 | 不能。工作流权限不含此类操作。 |

### 1.7 GitHub App（代发身份）

| 应用 | 数字 ID | 登记位置 | 状态 |
|---|---|---|---|
| `claude-github-mcp-connector` | 2853652 | `config/arbiter.json` 的 `agent_app_ids` | 已实测（Issue #4 时间线，2026-11-28） |
| `chatgpt-codex-connector` | 1144995 | 同上 | 已实测（同上） |
| `github-actions`（状态板） | 15368 | `config/arbiter.json` 的 `board_app_id` | 已实测（同上） |

身份校验只认数字 ID，不认 slug。未登记的 agent 一律拒绝。

## 2. B1 开放的如实说明

- **B1（审计原项）：规则可被有写权限的 AI 改写。状态：OPEN（店主决定暂不处理）。**
- 事实：有写权限的 AI 连接器目前仍有改规则文件（`config/`、`protocols/`、`AGENTS.md`、工作流文件）的权限；分支保护未开、CODEOWNERS 未设、仓库为 Public、连接器权限未收窄。约束只靠纪律（`AGENTS.md` 与任务书红线），没有技术强制。
- **实际权限未核实。** 本阶段没有逐项核实各连接器的真实授权范围（Muse 的 PAT 授权范围、Claude/ChatGPT 连接器的完整权限清单均未逐项核实），不可宣称 B1 已关闭，也不可宣称「已确认某某改不了」。
- 影响：仲裁器的权威来自仓库里的 `config/arbiter.json`；若规则文件本身可被改写，仲裁的可信根就有缺口。这是 G1.2 审计的 Blocker 之一，按店主决定暂不处理，留待后续阶段。

## 3. 最小权限设计方案（只写方案，不落地任何改动）

以下为设计方案，**本阶段不执行、不落地**；任何一项落地都须用户在网页上操作并另行批准。

1. **分支保护（`main`）**：网页操作：仓库 Settings → Branches → Add branch protection rule → 分支名 `main` → 勾选 Require a pull request before merging、Require approvals（至少 1 人）、Require status checks to pass、Restrict who can push to matching branches（只留用户）。目标：任何 AI 都不能直接推 `main`，改动必须走 PR。
2. **CODEOWNERS**：新建 `.github/CODEOWNERS`，将 `config/`、`.github/workflows/`、`protocols/`、`AGENTS.md` 的 owner 写为用户；配合分支保护要求 owner 审批。目标：规则文件改动必须经用户审批。
3. **仓库可见性改 Private**：网页操作：仓库 Settings → General → Danger Zone → Change visibility → Private。注意：改 Private 前须确认公开链接、外部引用与 G1.1 报告中公开仓库的前提是否受影响；本项按店主令暂缓，**本阶段不做**。
4. **连接器权限收窄**：逐个平台在官方连接器授权页只勾选必需权限（如仅 Issue 读写），去掉 workflows、settings、admin 类权限；去掉后须重测「该平台还能不能正常发言」，并把实测结果记入能力矩阵。
5. **令牌最小化**：仲裁器只用 `secrets.GITHUB_TOKEN`（工作流默认权限 `contents: read`、`issues: write` 已是最小）；人工操作用的 PAT 改用细粒度令牌，只给目标仓库的 Issues 读写，不给 repo 全权；令牌只放环境变量或官方授权，绝不进 Git。
6. **审计留痕**：每次权限变更记录变更人、时间、变更前后清单；定期（建议每月）复核一次各连接器的实际授权范围，与本矩阵逐项对账。

## 4. TBD 清单（本文件未解决）

- [ ] 各平台连接器的实际授权范围逐项核实（Muse PAT、Claude 连接器、ChatGPT 连接器）。
- [ ] B1 关闭方案落地：分支保护、CODEOWNERS、Private、权限收窄——全部待用户批准后在网页操作，本阶段只写方案。
- [ ] Gemini / Grok 的权限格：待各自隔离实测后填。
- [ ] Muse 独立 GitHub 身份的解决路径：未知，是 G3 接入的第一阻塞。
