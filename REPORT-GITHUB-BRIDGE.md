# REPORT-GITHUB-BRIDGE — Batch G0 + 受控 G1

- 日期：2026-11-28（UTC）
- 执行者：Claude（claude.ai 会话），通过官方 GitHub MCP 连接器（Claude Github MCP Connector）操作仓库
- 仓库：`sxy999215/ai-nexus-test`（**Public**，见"偏离项"）
- 结论：**G0 完成；G1 在受控单执行者条件下跑通完整两轮闭环，包括一次真实环境故障恢复。尚未达到无人值守运行，必须经过 G2。**

## 1. 偏离 V3.0 指令的地方（先说清楚）

| 指令要求 | 实际情况 | 影响 |
|---|---|---|
| 仓库必须 Private（第十一条） | 用户选择公开仓库 | 任何人可见、可评论；代码已加"只信任可信作者"防护 |
| 由 Muse 调用 Codex CLI | 本环境没有 Codex CLI，也接不到用户的 Muse A/B | 两个 Muse 的发言**均由 Claude 扮演**，不是真实 Muse 平台 |
| 第一轮独立分析 | 程序层面隔离已验证（Muse B 的上下文不含 Muse A 的发言）；但同一个模型先后扮演两人，**内容层面并不独立** | 独立性需在接入真实的不同 AI 后重新验证 |
| 定时任务唤醒 | 未创建定时任务；每次唤醒由执行者手动触发并记录 | 没有"定时任务执行日志"，只有手动唤醒日志 |
| 独立 Codex 代码审查 | 未执行（无 Codex） | 须在进入 G2 前补做 |
| 各 AI 独立 GitHub 身份 | 所有评论都以 `sxy999215` 身份发出 | 身份只能靠调度器记录区分 |
| 连接器最小权限 | 连接器安装时选了 All repositories | 建议改为只授权本仓库 |

## 2. Git 提交

| commit | 内容 |
|---|---|
| `0c1dea49b2f6ef46913c09d00a328d06235c4851` | G0：AGENTS.md、协议（message / state-machine / security）、config、pyproject |
| `dc998f60dc73638f7d850f690b4b551a3d7bdecf` | G1：protocol / store / runner / github_port / cli + 22 个测试 |
| 本报告所在提交 | 报告 + 证据（reports/） |

推送后用 `git hash-object` 对比了 19 个文件的远端 blob SHA，**全部与本地一致**。

## 3. 实现内容

- `protocol.py`：评论隐藏元数据；`msg_id = {task}-r{round}-s{step}-{agent}`，重试不变。
- `store.py`：SQLite 唯一权威状态。`BEGIN IMMEDIATE` 事务认领；所有写操作带 `lease_id` + 未过期条件；过期或被替换的租约写入抛 `StaleLease`；状态 PENDING→CLAIMED→RUNNING→RESULT_SAVED→PUBLISHED→HANDOFF，外加 UNKNOWN / FAILED / CANCELLED；人工 retry / skip。
- `runner.py`：一次唤醒的完整流程（指令第七节）：无任务直接返回、不调模型 → 认领 → **先按 msg_id 查 GitHub** → 已有可信评论则恢复交接、不调模型 → 否则调模型 → 先落库再发评论 → 交接 → 同步 Labels。
- `github_port.py`：`FakeGitHub`（测试用，可注入"发送失败""发送成功但没收到确认"）；`RestGitHub`（真实 REST 客户端，**本次未在真实环境验证**）。
- `cli.py`：分步命令行，让外部执行者（本次是 Claude + MCP）转发 GitHub 调用，状态逻辑与 `tick()` 共用同一套函数。

## 4. 检查结果

| 检查 | 结果 |
|---|---|
| mypy --strict | 通过（7 个源文件） |
| ruff | 通过 |
| pytest | 22 passed |
| 变异检查 | 关闭作者校验 → 伪造评论测试失败 ✔；放开过期租约 → 2 个测试失败 ✔（第一次变异没被发现，因此补了 2 个测试） |
| 真实环境 | 见第 5 节 |

覆盖的故障场景：8 线程并发认领只有 1 个成功；过期租约写入被拒绝（无论是否已被别人重新认领）；评论已发但没收到确认 → 按 msg_id 恢复，模型 1 次；发送失败 → 重发已保存结果，模型 1 次；模型调用中途掉线 → UNKNOWN，不自动重调，人工 retry 后才再调；评论已发但没交接 → 恢复；陌生人用相同 msg_id 伪造评论 → 被忽略，不进入上下文；重复唤醒 → 不重复发言；任务暂停 → 不认领；超时的模型结果 → 丢弃，不发布。

## 5. 真实环境运行记录（Issue #2，task-001）

Issue：https://github.com/sxy999215/ai-nexus-test/issues/2（已关闭，Label `status:done`）

| 步 | 发言 | comment_id | 认领次数 | 模型调用 |
|---|---|---|---|---|
| 1 | Muse A｜第一轮独立分析 | [7237141564](https://github.com/sxy999215/ai-nexus-test/issues/2#issuecomment-7237141564) | 1 | 1 |
| 2 | Muse B｜第一轮独立分析 | [7237146887](https://github.com/sxy999215/ai-nexus-test/issues/2#issuecomment-7237146887) | **2** | 1 |
| 3 | Muse A｜第二轮交叉审查 | [7237182006](https://github.com/sxy999215/ai-nexus-test/issues/2#issuecomment-7237182006) | 1 | 1 |
| 4 | Muse B｜第二轮交叉审查 | [7237186268](https://github.com/sxy999215/ai-nexus-test/issues/2#issuecomment-7237186268) | 1 | 1 |

**模型调用次数：4 次**（每步一次，恢复路径 0 次）。GitHub 上恰好 4 条评论，4 个 msg_id 互不相同，无重复。

**真实故障注入（第 2 步）**：Muse B 用 60 秒租约认领 → 结果落库 → 评论发到 GitHub → **故意不交接**（模拟进程崩溃）→ 等 65 秒 → 以新身份 `claude-session-restarted` 重新唤醒：拿到新租约，`needs_model=false` → 用旧租约写入被拒（`StaleLease: lease fdd9facd4c68 is not current`）→ 读取 GitHub 评论，按 msg_id + 可信作者找到已发评论 → 直接恢复交接。**没有再调模型，也没有重复评论。**

其他真实验证：轮到 Muse A 时 Muse B 认领被拒，反之亦然；任务完成后两个 Muse 的认领都返回 `claimed:false`；第二轮上下文只包含第一轮两条发言。

完整状态流转：`reports/g1-events.md`（SQLite events 表导出，23 行）。唤醒日志：`reports/g1-run-log.jsonl`（34 条 CLI 调用，带 UTC 时间戳）。

## 6. 已知问题

1. **Blocker（进入无人值守前）**：没有真实的定时唤醒，也没有真实 Muse 平台接入；G1 证明的是协议和状态机，不是"两个不同 AI 自动对话"。
2. **Major**：`RestGitHub` 未在真实 GitHub 上跑过；本环境 shell 没有可用 token，所有真实读写都走 MCP 连接器。
3. **Major**：所有 AI 共用 `sxy999215` 身份，无法靠 GitHub 作者区分 Muse A/B；公开仓库下尤其需要独立身份。
4. **Major**：CLI 模式下 `RUNNING` 和 `RESULT_SAVED` 时间戳相同（`save` 一次写入两个状态），没有记录真实的模型开始时间；`tick()` 模式没有这个问题。
5. Minor：旧租约被拒发生在 `load_lease` 阶段，没有写进 events 表（只在 run-log 里有记录）。
6. Minor：Labels 只在使用时自动创建（颜色是默认灰色）；连接器没有单独创建 Label 的工具，`status:open/paused/error`、`turn:chatgpt` 等还没建。
7. Minor：评论列表没有分页处理（MCP 读取时用 perPage；`RestGitHub` 已分页）；超过 65536 字符的评论还没有拆分。
8. 本轮未做独立 Codex 代码审查、性能测量和 24 小时运行。

## 7. 下一阶段建议（G2）

1. 在伦敦服务器上部署 `tick()` + `RestGitHub`，用**只授权本仓库**的 fine-grained token（Issues 读写）或独立 GitHub App，cron 每 5 分钟唤醒一次；先跑 FakeGitHub 测试，再跑真实 Issue。
2. 给 Muse A、Muse B 各开一个独立 GitHub 身份（或用同一个 App 加不同的 `agent` 签名校验），`trusted_authors` 按 agent 分别配置。
3. 模型调用前写心跳，长调用时续约；把 CLI 的 `save` 拆成 `start` / `save` 两步，记录真实耗时。
4. 补上：评论分片（60000 字符）、评论分页、Label 初始化脚本、Webhook 签名验证（G5 用）。
5. 安排独立 Codex 审查本次代码，Blocker/Major 修完再进 G2 无人值守测试。
6. 仓库改为 Private，连接器权限收窄到本仓库。

等待 ChatGPT 审查批准后再进入 G2。
