# G2/G3 能力矩阵草稿（准备稿，不执行、不激活）

状态：设计草稿，仅供 G2/G3 准备阶段评审。**本次不执行、不激活、不启动任何生产自动化。**
日期：2026-11-28。分支：lane4，基线 03c38a3。
适用仓库：sxy999215/ai-nexus-test。

## 0. 读法与证据等级

每格只填四种状态之一，不得把未知写成已知：

- 「已实测」——有可复核的观测记录（状态板、Actions 运行、测试 Issue、配置文件中的实测值）。
- 「文档支持」——有公开文档或平台说明支持，但本项目尚未实测。
- 「未知」——无证据，需在 G2/G3 实测后才能填。
- 「不支持」——有证据表明该平台不提供该能力。

证据来源只认三类：仓库内文件、状态板/Actions 记录、平台公开文档。**AI 自述不是证据。**

## 1. 能力矩阵

### 1.1 读 Issue（正文与评论）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测 | G1.1 报告：Issue #4 四条评论均由 Claude/ChatGPT 人工触发读 Issue 后发出；RUNBOOK.md 第 2 节模板要求读 Issue 正文/上一轮发言 |
| ChatGPT | 已实测 | 同上，Issue #4 时间线 |
| Muse | 已实测 | 调度方 Muse 可读仓库与 Issue（本工作即基于仓库内文件完成）；但「Muse 以参与者身份读 Issue」尚未在任务 Issue 中实测 |
| Gemini | 未知 | 仓库内无任何 Gemini 接入记录；无公开实测 |
| Grok | 未知 | 仓库内无任何 Grok 接入记录；无公开实测 |

### 1.2 读 Label（turn:/status:）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测 | G1.1 人工流程：按 `turn:` Label 决定是否发言（RUNBOOK.md 第 2.2 节） |
| ChatGPT | 已实测 | 同上 |
| Muse | 未知 | Muse 能读仓库文件与配置，但「在任务中读 Label 后按令牌发言」未实测 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

### 1.3 独立写评论（以自身身份）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测 | Issue #4 时间线；代发应用 `claude-github-mcp-connector`，数字 ID 2853652（见 2.1 节） |
| ChatGPT | 已实测 | Issue #4 时间线；代发应用 `chatgpt-codex-connector`，数字 ID 1144995（见 2.1 节） |
| Muse | 不支持（当前形态） | 见 2.2 节：Muse 经 custom.github PAT 发评论时作者是用户账号 sxy999215，无 GitHub App 身份；`config/agents.json` 中 muse-a/muse-b 的 `github_login` 均为 sxy999215，`capability` 为 MANUAL |
| Gemini | 未知 | 无证据；须先实测官方连接器能否写评论 |
| Grok | 未知 | 无证据；须先实测官方连接器能否写评论 |

### 1.4 稳定身份（可区分、可校验）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测 | 数字 App ID 2853652，`config/arbiter.json` 的 `agent_app_ids` 已登记；仲裁器按 `performed_via_github_app.id` 校验 |
| ChatGPT | 已实测 | 数字 App ID 1144995，同上 |
| Muse | 不支持（当前形态） | PAT 发评论无 App 身份，作者与用户账号相同；严格身份校验下无法区分 Muse 与用户本人。`config/arbiter.json` 中 muse 未登记 `agent_apps`，按现行规则会被拒绝 |
| Gemini | 未知 | 须实测代发应用并登记数字 ID 后才能判定 |
| Grok | 未知 | 同上 |

### 1.5 定时唤醒

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 未知 | 仓库内无 Claude 定时唤醒实测；RUNBOOK.md 第 8 节：「所有 AI 发言目前都是人工触发；Actions 不会唤醒任何 AI」 |
| ChatGPT | 未知 | **必须实测，不能假定支持。**ChatGPT 定时任务能否调用 GitHub 写工具未知；RUNBOOK.md 第 2.2 节模板只写了「触发方式：定时任务」字样，未证明该路径跑通过 |
| Muse | 未知 | Muse 自有调度（cron）能否在指定时间唤醒 Muse 并让其以参与者身份发言，未实测；调度方 cron 目前只用于运维类任务，未用于 AI Nexus 任务唤醒 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

### 1.6 后台运行（无人值守持续参与）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 未知 | 无人值守能力尚未验证（G1.2-PLAN.md 第 6 条明确：不能从 Actions 仲裁推断无人值守能力） |
| ChatGPT | 未知 | 同上 |
| Muse | 未知 | 同上 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

### 1.7 频率限制

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测（外部阻塞） | **Claude 额度耗尽属于外部阻塞**，2026-11-28 已确认，Claude 暂停开发；不得模拟为真实 Claude，不得绕过额度 |
| ChatGPT | 未知 | ChatGPT 平台侧的调用频率/额度上限未在本项目实测；须在 G2 实测中记录触发阈值与恢复方式 |
| Codex | 未知（单次调用成功，未触发额度） | 2026-11-28 G2 ①线实测：默认 CLI、gpt-6.1-terra，单次最小调用约 10.4 秒返回 `OK`（见 docs/G2-CODEX-ADAPTER.md）；额度触发阈值与恢复方式未测，不得把单次成功写成无上限 |
| Muse | 未知 | Muse 的调用额度与限流行为未在本项目记录；须实测 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

### 1.8 授权范围（能改什么、不能改什么）

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 已实测（受限） | RUNBOOK.md 第 0 节：Claude 连接器无 workflows 权限，改 `.github/workflows/` 须由 ChatGPT 或用户网页提交；B1 仍开放——AI 连接器仍有改规则文件的权限，靠纪律约束，未加分支保护 |
| ChatGPT | 已实测（受限） | 同上；ChatGPT 可提交 workflows 改动，但仍受 B1 开放约束 |
| Muse | 未知 | Muse 经 PAT 的授权范围（能否改规则文件、能否写评论以外操作）未逐项核实；须在 G3 接入前实测并记录 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

**共性红线（所有平台）：** 不改分支保护、CODEOWNERS、仓库可见性、连接器权限；不碰凭据；不改 Private；不做 schedule 实测（店主令暂缓）。

### 1.9 费用

| 平台 | 状态 | 证据来源 |
|---|---|---|
| Claude | 未知（计费口径） | 额度耗尽已确认，但单次任务唤醒的费用未计量；G2 实测须记录每次唤醒的 token/费用 |
| ChatGPT | 未知 | 无计量记录 |
| Muse | 未知 | 无计量记录 |
| Gemini | 未知 | 无证据 |
| Grok | 未知 | 无证据 |

## 2. 已核实的事实（直接采用，不得改写）

### 2.1 GitHub App 数字 ID（2026-11-28 实测，Issue #4 时间线）

| Agent | 数字 ID | 登记位置 |
|---|---|---|
| claude | 2853652 | `config/arbiter.json` 的 `agent_app_ids` |
| chatgpt | 1144995 | 同上 |
| github-actions（状态板） | 15368 | `config/arbiter.json` 的 `board_app_id` |

核对方法：本稿撰写时亲手读过 `config/arbiter.json`，三值与 `docs/BLOCKERS.md` 登记一致。slug（如 `claude-github-mcp-connector`）不作为身份依据，只认数字 ID。

### 2.2 Muse 的身份缺陷（当前形态，不支持正式参与）

- Muse 经 custom.github PAT 发评论时，GitHub 作者是用户账号 sxy999215，无 GitHub App 身份。
- `config/agents.json` 中 muse-a / muse-b 的 `github_login` 均为 sxy999215，`capability` 为 MANUAL，注释明写「G1 期间两个 Muse 共用仓库主人账号发评论，尚无独立身份；capability 待 G3/G4 逐个验证」。
- 结论：在严格身份校验下，Muse 当前形态**无法与用户本人区分**，不能正式参与。G2/G3 须实测并如实记录，不得把「能发评论」写成「身份已解决」。

### 2.3 Claude 额度耗尽（外部阻塞）

Claude 额度耗尽，暂停开发。G2/G3 准备期间**不得用任何方式模拟 Claude、冒充 Claude、或绕过额度限制**。能力矩阵中 Claude 的「定时唤醒」「后台运行」等格子在额度恢复并实测前保持「未知」，不得因 G1.1 的人工参与记录而填成「已实测」。

### 2.4 ChatGPT 定时写工具（未知，必须实测）

ChatGPT 定时任务能否调用 GitHub 写工具**未知**。RUNBOOK.md 模板中的「触发方式：定时任务」只是一行标注文字，不构成该路径跑通过的证据。G2 须在测试 Issue 上实测一次完整的定时触发写评论流程，并以状态板裁决为准。

## 3. 准入规则（按手册 3.1）

- 缺定时能力：可人工参与（PARTIAL），不拦正式参与，但须在任务记录中标注触发方式为人工。
- 缺独立读写：不能正式参与，只能做隔离观察。
- 身份不能区分：不能正式参与，只能做隔离观察。
- 任一格为「未知」：不得在准入结论中假定为支持；先实测，再填格，再准入。
- 禁止绕过额度、平台限制或使用未授权凭据来「补齐」能力格。

## 4. 未知 / 待实测清单（本稿未解决，G2/G3 实测时逐项关闭）

1. ChatGPT 定时任务能否调用 GitHub 写工具（写评论、读 Label）。
2. Claude 额度恢复后，定时唤醒是否可用、频率限制与恢复方式。
3. Muse 自有调度（cron）能否唤醒 Muse 参与者发言；Muse 的 PAT 授权范围逐项清单。
4. Muse 是否有获得独立 GitHub 身份的路径（独立 App 或其他官方机制），或只能永久停留在隔离观察。
5. Gemini 官方连接器：读 Issue、读 Label、写评论、定时唤醒、身份形式、频率限制、费用——全部待实测。
6. Grok 同上，全部待实测。
7. 各平台后台运行（无人值守）的实际表现与失败模式。
8. 各平台单次唤醒的费用/ token 计量口径。
9. Actions 每 5 分钟定时扫描（`.github/workflows/arbiter.yml` 的 schedule）是否实际运行——G1.1 记载「尚未观察到实际运行」，且 schedule 实测按店主令暂缓，本稿不作结论。

## 5. 本稿的证据与缺口（调度方亲手核对）

亲手核对过的事实依据：

- `config/arbiter.json`：agents 为 claude / chatgpt / muse / codex；`agent_apps` 仅登记 claude 与 chatgpt；`agent_app_ids` 为 2853652 / 1144995；`board_app_id` 为 15368。
- `config/agents.json`：muse-a / muse-b 共用 `github_login` sxy999215，`capability` 为 MANUAL。
- `config/rules.json`：`max_rounds` 2，`max_messages_per_participant_per_round` 1，`lease_ttl_seconds` 900，`paid_api_enabled` false。
- `.github/workflows/arbiter.yml`：schedule 为每 5 分钟，`concurrency` 组为 ai-nexus-arbiter，超时 5 分钟。
- 交接包 RUNBOOK.md：人工触发流程、暂停/恢复/超时表、证据留存方式、已知限制（Actions 不唤醒 AI、定时扫描未观察到运行、B1 未关闭）。
- `docs/BASELINE.md` / `docs/BLOCKERS.md`：G1.1 Issue #4 四条评论、Actions 16 次运行（13 成功、3 取消、0 失败）为 G1.1 报告记载，本稿未独立联网核实，引用时已标注来源。

本稿的缺口：

- 手册 v1.0 第 3 节 / 第 4 节正文未在本 worktree 内找到（只找到交接包 RUNBOOK.md 与仓库内协议文件），本稿按任务书所列要求与上述可核实文件撰写；手册原文如有出入，以手册为准，须在评审时补对。
- 未联网核实任何平台公开文档；「文档支持」一栏本稿未填任何格——所有未实测项一律标「未知」，不以公开文档推定本项目可用。
- 未操作任何生产 Issue/评论，未激活任何自动化，未做 schedule 实测。
