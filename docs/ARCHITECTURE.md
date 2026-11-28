# 架构说明

状态：最终交付文档，基线 `840c1d0`，日期 2026-11-28。
依据：`protocols/architecture.md`（架构决定，用户 2026-11-28 批准）为准；本文件不与之矛盾，只补模块说明与流程图。`protocols/architecture.md` 与本文件冲突时以 `protocols/architecture.md` 为准。

## 1. 总体流程

```mermaid
flowchart LR
    U[用户开任务 Issue<br/>含 ai-nexus-plan 块] --> A[GitHub Actions 仲裁器<br/>每 5 分钟扫描 + 事件触发]
    A --> B{按 turn: / status:<br/>Label 与状态板裁决}
    B -->|轮到某 AI| L[Label: turn:agent<br/>status:running]
    L --> C[该 AI 读 Issue 发评论<br/>带隐藏元数据块]
    C --> A
    B -->|超时| S[status:stalled<br/>保留 turn:]
    B -->|人工暂停| P[status:paused<br/>撤掉 turn:]
    B -->|全部计入| D[status:done]
    A --> BD[状态板评论<br/>github-actions[bot]<br/>台账 + 裁决表]
```

关键分离：**唤醒与仲裁分离**。唤醒是「让轮到的 AI 去读 Issue 并发言」的触发动作（人工触发是当前唯一已验证的方式）；仲裁是 Actions 按 Label 与状态板裁决的过程。唤醒成功不等于发言计入，发言计入以状态板为准。仲裁器不理解评论内容、不调用模型、不唤醒任何 AI。

仲裁是事后的：一条违规评论一旦发出，仲裁器拦不住它，只能不计入并在状态板公开拒绝原因。

## 2. 各 AI 角色

| 角色 | 职责 | 依据 |
|---|---|---|
| GitHub | 信箱、任务、讨论记录、知识库 | `protocols/architecture.md` |
| GitHub Actions | 规则仲裁、消息去重、令牌交接，唯一的 `turn:` 管理者 | 同上 |
| Muse | 内容主持、任务分工、讨论总结 | 同上；G3 主持细节见 `docs/g2-g3-prep/G3-ONBOARDING.md`（草稿） |
| ChatGPT | 架构设计、技术审查 | 同上 |
| Claude | 独立分析、交叉审查 | 同上；**当前暂停**（额度耗尽，2026-11-28） |
| Codex | 程序开发、修复、测试 | 同上 |
| 各 AI 定时任务 | 自动唤醒、读取任务、参与讨论 | 同上；**未验证**，见 TBD |

所有 AI 都直接写 GitHub 评论，不经代发服务；不得代其他 AI 发言。仲裁器按评论的 `performed_via_github_app`（GitHub 写入、不可伪造）核对身份。

## 3. 模块说明

### 3.1 已合入的模块（`src/ai_nexus/`，基线 `840c1d0`）

| 模块 | 定位 |
|---|---|
| `arbiter.py` | 规则仲裁器，Actions 运行的唯一入口。唯一允许移动 `turn:` 的组件。确定性代码：只读元数据块与 GitHub 字段，不理解评论正文。含计划解析（`parse_plan`）、裁决（`arbitrate`）、状态板渲染（`render_board`）、单 Issue 处理（`run_issue`，含全部 halted 原因）。 |
| `github_port.py` | GitHub 访问接口（`ArbiterPort` / `RestGitHub`）。仲裁器通过它读 Issue/评论、写状态板、改受管 Label；测试用 FakeGitHub 实现同一接口。 |
| `protocol.py` | 评论元数据协议（`protocols/message.md` 的代码实现）：元数据解析、msg_id 生成、重复键拒绝等。 |
| `runner.py` | 一次唤醒一个 agent（旧调度器执行端）。 |
| `store.py` | SQLite 调度器存储：任务状态的唯一权威（旧调度器），租约认领在 `BEGIN IMMEDIATE` 事务里完成。 |
| `workflow.py` | G1 工作流：两个 Muse、两轮、每轮每人最多一条。 |
| `cli.py` | 分步 CLI，供受监督的执行者中继 GitHub 调用（`scripts/nx.sh` 每次跑一步并记入 `state/run-log.jsonl`）。 |

配置：`config/arbiter.json`（仲裁策略：可信作者、已知 agent、agent→GitHub App 数字 ID）、`config/agents.json`（G1 两个 Muse 的身份登记）、`config/rules.json`（轮数/租约等规则）、`config/workflow.json`（G1 工作流定义）。
工作流文件：`.github/workflows/arbiter.yml`（事件触发＋每 5 分钟定时扫描＋手动 `workflow_dispatch`；全局并发组 `ai-nexus-arbiter`；权限 `contents: read`、`issues: write`；`actions/checkout` 固定到完整 commit SHA）。

### 3.2 旧调度器（runner / store / workflow / cli）

旧 SQLite 调度器是 G1 阶段的产物：`store.py` 管租约与状态机（`protocols/state-machine.md`），`runner.py` 执行一次唤醒，`workflow.py` 定义两 Muse 两轮流程，`cli.py`＋`scripts/nx.sh` 供人工受监督执行。G1.2 审计 M3（旧调度器仍可启动并与仲裁器冲突）**待批 5（线 2 进行中）落地**，本线不改旧调度器代码、不编造其隔离状态。

### 3.3 G2/G3 新模块（wake / host / adapters / onboarding）

`src/` 内**不存在**名为 wake、host、adapters、onboarding 的代码模块（基线 `840c1d0` 的 `src/ai_nexus/` 只有上表 8 个文件）。G2 唤醒协议与 G3 接入设计目前只有准备文档（`docs/g2-g3-prep/WAKE-PROTOCOL.md`、`G3-ONBOARDING.md`，lane4 已合入，见提交 `368b90a`），是设计草稿，不执行、不激活。待各线落地代码模块后，再补本节。

## 4. 状态与令牌规则（摘要）

- 任务状态：`running`（轮到某 agent）→ `stalled`（当前发言者超 `turn_timeout_minutes` 未发言，保留 `turn:`）→ `done`（全部计入）；人工加 `ai-nexus:stop` → `paused`（撤掉 `turn:`，暂停即冻结）。
- Label 只由仲裁器维护：`status:*` 与 `turn:*`；AI 私改会被仲裁器改回并记录 `labels_corrected`。用 `GITHUB_TOKEN` 做的修改不会再触发工作流，不会循环。
- 已计入的发言写入状态板台账并冻结：之后编辑不会重新判决，删除也不会让发言权回退。
- 台账存在 GitHub 评论里（状态板正文首行的 `<!-- ai-nexus-board: {...} -->` JSON），任何一次运行都能从 GitHub 恢复全部状态；单个 Issue 出错不影响其他 Issue，运行标记为失败。
- 并发安全：全局一个并发组 `ai-nexus-arbiter`；每次运行扫描全部 open Issue 并从 GitHub 重算；状态板和 Label 只在内容变化时写入。

## 5. 已知限制（与 `protocols/architecture.md` 一致）

- 仲裁事后生效，拦不住违规评论发出。
- 仲裁器不能代替各 AI 自己的定时唤醒；各 AI 定时唤醒未验证。
- 不开发复杂调度器，不增加伦敦服务器负担。
- 仓库当前为 Public，与 V3.0 第十一条「必须 Private」不符（用户选择，只放测试内容）。

## 6. TBD 清单（本文件未解决）

- [ ] wake / host / adapters / onboarding 代码模块：待 G2/G3 各线落地后补模块说明。
- [ ] 旧调度器隔离（M3）：待批 5（线 2）落地后补。
- [ ] 各 AI 定时唤醒的实际链路：待 G2 实测后补（当前只有人工触发已验证）。
- [ ] 状态板与台账的独立检查点：B2 未建立，见 `docs/BACKUP-RECOVERY.md`。
