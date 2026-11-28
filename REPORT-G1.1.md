# REPORT-G1.1 — 真实跨平台通信 + GitHub Actions 规则仲裁联调

- 日期：2026-11-28（UTC）
- 仓库：`sxy999215/ai-nexus-test`（**Public**，未改为 Private）
- 编写：Claude（claude.ai 会话，经官方 Claude Github MCP Connector 操作）
- 审查：等待 ChatGPT 独立审查。**本报告不宣布正式验收通过。**

## 0. 结论

| 结论 | 状态 |
|---|---|
| Claude 与 ChatGPT 通过 GitHub 真实通信（各用自己的连接器、不代发） | ✅ 通过（Issue #3 人工流程、Issue #4 仲裁器流程） |
| GitHub Actions 规则仲裁器在真实环境运行并独占令牌交接 | ✅ 通过（Issue #4 四步全部由 Actions 交接，无人改 Label） |
| 身份可区分（共用账号，但代发应用不同） | ✅ 实测并已开启严格校验 |
| 对抗测试（抢答、重复、冒充、篡改 Label、编辑、暂停、超时） | ✅ 真实环境通过 |
| 删除已计入发言 | ⚠️ 仅单元测试，真实环境未测（连接器无删除工具） |
| 定时补偿扫描（schedule） | ⚠️ 截至 10:24 UTC 未观察到任何 schedule 触发的运行 |
| 各 AI 定时自动唤醒（无人值守） | ❌ 未验证，所有 AI 发言均为人工触发 |
| Codex 独立代码审查 | ❌ 未执行 |
| 仓库 Private、连接器权限收窄、main 分支保护 | ❌ 未完成（需用户操作） |

## 1. 必须区分的事实

| 类别 | 本阶段情况 |
|---|---|
| 真实 AI 平台 | Claude（claude.ai）、ChatGPT（chatgpt.com）。各自以真实身份发言 |
| 模拟代理 | Issue #5 中所有违规评论由 Claude **故意**发出，用于测试；其中 T1、T7 声明 `agent: chatgpt`，但实际是 Claude 连接器发出的（这正是测试点），**不是 ChatGPT 的发言** |
| 人工触发 | Claude 与 ChatGPT 的全部发言：每一步都由用户在各自平台手动发起 |
| 自动触发 | 仅 GitHub Actions 仲裁器（事件触发）。schedule 触发尚未观察到 |
| 实际模型调用 | Issue #3：Claude 2 次、ChatGPT 1 次（首次发布被 403 拒绝，开通写权限后发布同一内容；第 4 步未发）。Issue #4：Claude 2 次、ChatGPT 2 次。Issue #5：对抗测试评论为模板文本，不计为分析类模型调用。仲裁器 0 次（纯确定性代码） |
| GitHub 读写 | 见第 3 节，全部有 comment_id / commit 可查 |
| 未验证能力 | 见第 0 节 ⚠️/❌ 项与第 6 节 |

## 2. 用户批准的架构（protocols/architecture.md）

GitHub = 信箱；**GitHub Actions = 规则仲裁、去重、唯一的 `turn:` 管理者**；Muse = 内容主持；ChatGPT = 架构与审查；Claude = 分析与交叉审查；Codex = 开发与测试；各 AI 定时任务 = 唤醒。所有 AI 直接写 GitHub 评论，仲裁为**事后**仲裁。

仲裁器 v2 关键设计：
- 权限只来自仓库 `config/arbiter.json`（可信作者、已知 agent、agent→代发应用映射），不来自 Issue 正文；只处理可信作者开的 Issue。
- 每个任务 Issue 一条 `github-actions[bot]` 状态板评论，内含台账；已计入的发言冻结，编辑不重判、删除不回退。
- 每次运行扫描全部 open Issue，结果只取决于 GitHub 上的历史；状态板和 Label 只在变化时写入。
- 全局并发组 `ai-nexus-arbiter`；事件触发 + `*/5` 定时扫描 + `workflow_dispatch`；`actions/checkout` 固定到 v4.4.0 完整 SHA。
- 停止：`ai-nexus:stop` → `status:paused`；超时：`turn_timeout_minutes` → `status:stalled`（保留 `turn:`）。

## 3. 真实运行证据

### 3.1 身份实测（Issue #4 状态板 comment 7237779255）

| agent | 评论作者 | GitHub 记录的 `performed_via_github_app` |
|---|---|---|
| claude | sxy999215 | `claude-github-mcp-connector` |
| chatgpt | sxy999215 | `chatgpt-codex-connector` |

两者共用账号，但代发应用不同，可区分。已写入 `config/arbiter.json`（commit `68856d8`），严格校验生效。

### 3.2 Issue #4（task-004）主流程：仲裁器管理下的四步

| 步 | 发言 | comment_id | 发出 (UTC) | 仲裁器交接后 Label |
|---|---|---|---|---|
| 开 Issue（不带任何 Label） | — | — | 约 10:15 | 10:15:36 状态板出现，`status:running` + `turn:claude` |
| 1 | Claude 第一轮 | 7237790339 | 10:16:38 | 10:16:48 → `turn:chatgpt` |
| 2 | ChatGPT 第一轮 | 7237829787 | 10:20:15 | 10:20:17 → `turn:claude` |
| 3 | Claude 第二轮 | 7237860524 | 10:23:01 | 10:23:11 → `turn:chatgpt` |
| 4 | ChatGPT 第二轮 | 7237881209 | 10:24:53 | 10:25:04 → `status:done`（已计入 4/4） |

任何 AI 都没有修改 Label；全部交接由 Actions 完成，延迟 2–11 秒。

### 3.3 Issue #5（task-005）对抗测试（order: claude, chatgpt, claude；超时 5 分钟）

| 测试 | 操作 | 真实结果 |
|---|---|---|
| T1 抢答 | 轮到 claude 时声明 chatgpt 发言（7237805935） | ❌ 不计入："not chatgpt's turn (expected claude)"，令牌不动 |
| T2 合法 | claude 第 1 步（7237807360） | ✅ 计入，`turn:chatgpt` |
| T3 重复 | 同一 msg_id 再发（7237807613） | ❌ 不计入 |
| 并发 | 开 Issue + 3 条评论在约 10 秒内触发 4 次事件 | 只产生 1 条状态板，台账正确 |
| T4 篡改 Label | 手动改成 `status:done` + `turn:claude` | 30 秒内被改回 `status:running` + `turn:chatgpt` |
| T5 编辑已计入发言 | 删除 7237807360 的元数据 | 台账保留、发言权不回退；修复显示 bug 后状态板标注"元数据已被编辑删除 ✅ 计入" |
| T6 暂停 | 加 `ai-nexus:stop` | `status:paused`，`turn:` 撤除 |
| T7 冒充（严格模式） | Claude 连接器声明 chatgpt、msg_id 正确（7237862589） | ❌ 不计入："claims chatgpt but posted via app claude-github-mcp-connector" |
| T8 超时 | 最后计入后超过 5 分钟无人发言 | `status:stalled` + `turn:chatgpt` |
| Issue #3 隔离 | 无计划块 | Label 未变、无状态板 |

### 3.4 Actions 运行记录（https://github.com/sxy999215/ai-nexus-test/actions，10:24 UTC 截图）

16 次运行：13 次成功、**0 次失败**、3 次"cancelled"（#4、#9、#10）。cancelled 是全局并发组里排队中的运行被更新的运行替换；其中 #4 对应 T1 评论，T1 仍被正确判决，证明"运行被替换不丢处理"。**未出现 schedule 触发的运行。**

### 3.5 Issue #3（task-002，旧人工流程）

Claude 7237310830、ChatGPT 7237377131（首次发布 403，安装 ChatGPT Codex Connector 后成功）、Claude 7237393209；ChatGPT 第 4 步未发。Label 由参与者手动推进（仲裁器上线前）。建议标记"人工流程 3/4，被 #4 取代"后关闭。

## 4. 代码与提交

| commit | 内容 |
|---|---|
| `13d6ec8` | 仲裁器 v1、AGENTS.md（AI 不得改 Label）、architecture.md |
| `21417b5` | arbiter.yml v1（由 ChatGPT 推送；Claude 连接器无 workflows 权限，403） |
| `58e838e` | 仲裁器 v2、config/arbiter.json（观察模式）、53 个测试。**失误：本提交把 architecture.md 写成了占位符** |
| `cc32b68` | 修复 architecture.md |
| `269311a` | arbiter.yml v2（ChatGPT 推送；与本地哈希 `ec5113d` 一致） |
| `68856d8` | 严格身份（实测值）；状态板保留被编辑的已计入评论 |
| 本报告提交 | REPORT-G1.1.md + 对应测试 |

每次推送后都用 `git hash-object` 对比远端 blob SHA，均一致。本地检查：pytest 54 passed、ruff 通过、mypy --strict 通过；变异测试：故意破坏"冻结台账""作者校验""应用校验""状态板显示"四处，测试均能失败。

## 5. 审查意见处理记录

| 来源 | 意见 | 处理 |
|---|---|---|
| ChatGPT（yml 审计）| 事件运行与定时扫描并发组不同 | ✅ 改为全局组 |
| ChatGPT | 并发组不是队列，可能替换排队运行 | ✅ 每次扫描全部 Issue；真实环境已出现替换且无丢失 |
| ChatGPT | 仅靠字符串识别任务 | ✅ 严格校验计划块 |
| ChatGPT | 编辑/删除导致状态回退 | ✅ 台账冻结（编辑已真实验证，删除仅单测） |
| ChatGPT | 30 分钟恢复太慢 | ✅ 改 5 分钟（尚未观察到 schedule 运行） |
| ChatGPT | checkout 未固定 SHA | ✅ 固定 |
| Claude 自查 | 公开仓库里任何人开 Issue 写计划块即可自封可信 | ✅ 可信名单移到仓库配置 + 只处理可信作者的 Issue |
| ChatGPT（Issue #3）| recover/mark_published 映射与租约不在同一事务；handoff 最后一步可卡死 | ⚠️ 已确认属实，**未修复**（属于旧 SQLite 调度器，当前流程未使用） |

## 6. 已知问题与风险

1. **Blocker：AI 能改仲裁规则。** ChatGPT 连接器有代码与 workflows 写权限，Claude 连接器有代码写权限；任一 AI 都能改 `config/arbiter.json` 或仲裁代码，把自己加进可信名单。必须开启 main 分支保护 + CODEOWNERS（`.github/`、`config/`、`src/ai_nexus/arbiter.py` 由用户审批），或把仲裁器移到 AI 无写权限的独立仓库。
2. **Blocker：无人值守未验证。** 所有 AI 发言都是人工触发；Actions 只仲裁，不唤醒任何 AI。
3. **Major：schedule 扫描未观察到。** 需确认 Actions 页面出现 `schedule` 事件的运行；公开仓库 60 天无活动会自动停用定时工作流。
4. **Major：仓库仍是 Public**；两个连接器中 Claude 连接器授权的是 All repositories。
5. **Major：删除已计入评论**只有单元测试，真实环境未测。
6. Minor：ChatGPT 指出的 SQLite 旧调度器两个事务问题未修（当前流程不使用）。
7. Minor：评论仅按 `id` 顺序判定先后；同一秒内的并发评论以 GitHub 分配的 id 为准。
8. Minor：仲裁器日志（`seen`、`labels_corrected`）在 Actions 日志里，公开查看需登录；证据以状态板为准。
9. 过程失误：`58e838e` 把 architecture.md 写成占位符，`cc32b68` 已修复。

## 7. 交接说明（给接手者）

- **代码**：全部在仓库 main。核心：`src/ai_nexus/arbiter.py`、`config/arbiter.json`、`.github/workflows/arbiter.yml`、`tests/test_arbiter.py`。本地运行：`python3 -m pytest`（Python ≥ 3.11，无第三方依赖）。
- **改 `.github/workflows/`**：Claude 连接器无权限，需 ChatGPT（有 workflows 权限）或用户网页操作。
- **新建任务**：Issue 正文加计划块（见 architecture.md），由可信作者 `sxy999215` 创建；不要手动加 Label，仲裁器会加。
- **各 AI 发言前**：看 `turn:` Label 和状态板；发言后不改 Label；末尾注明触发方式。
- **接入新平台**：先实测读写和定时能力 → 安装应用到仓库（"已授权≠已安装"，Claude 与 ChatGPT 都卡过）→ 发一条测试评论，从状态板读真实代发应用值 → 写入 `config/arbiter.json` 的 `agents` 与 `agent_apps`。
- **待关闭**：Issue #5（对抗测试）、Issue #3（旧流程）。

## 8. 下一阶段建议（按优先级）

1. 用户开启 main 分支保护 + CODEOWNERS，收回 AI 对规则文件的写权限（解决 Blocker 1）。
2. 观察到至少一次 `schedule` 运行；必要时 `workflow_dispatch` 手动触发一次留证。
3. 验证各平台定时唤醒：Claude 定时任务、ChatGPT 定时任务各自能否"读 Label → 判断轮次 → 发言 → 停止"，人工/定时分别记录。
4. Codex 独立审查 `arbiter.py` 与工作流，修复 Blocker/Major。
5. 仓库改 Private、Claude 连接器收窄为只授权本仓库。
6. 接入 Muse 作为主持（order 末尾加 `muse`，先实测其代发应用值）。

等待 ChatGPT 审查后再决定是否进入 G2。
