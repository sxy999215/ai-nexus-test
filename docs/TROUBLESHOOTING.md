# 故障排查

状态：最终交付文档，基线 `840c1d0`，日期 2026-11-28。
依据：`src/ai_nexus/arbiter.py` 的 `run_issue`（halted 原因以代码为准）、`docs/batch6/EVIDENCE.md`、`docs/G1.2-AUDIT.md`。仲裁器停机时先定原因再动手；**不得从剩余评论推测空台账或下一令牌**。

## 1. 先分清：跳过（skipped）不是停机（halted）

| 现象 | 含义 |
|---|---|
| `skipped` | 该 Issue 本次不处理，不影响其他 Issue，也不代表故障。见第 2 节。 |
| `halted` | 该 Issue 停机：仲裁器不接受新消息、不修改令牌，等人工裁决。见第 3 节。 |
| 单个 Issue 出错 | 不影响其他 Issue；整次运行标记为失败（`main` 捕获异常后记 `failed` 并继续扫下一个 Issue）。 |

## 2. 跳过原因（skipped）

| 返回值 | 原因 | 处理 |
|---|---|---|
| `skipped: closed` | Issue 已关闭。 | 正常。关闭后仲裁器不再处理；重开会重新扫描。 |
| `skipped: no ai-nexus-plan block` | 正文没有 `ai-nexus-plan` 块。 | 不是任务 Issue，或计划块被误删。按 `docs/USER-MANUAL.md` 第 1 节补计划块。 |
| `skipped: invalid plan: <详情>` | 计划块损坏（多个计划块、非 JSON、protocol 不是 1、task_id 格式错、order 为空/超 12/含未登记 agent、超时不是整数或 < 5）。已有状态板评论时不再跳过，而以 `invalid plan` 停机。 | 无状态板时按报错详情修正计划块；已有状态板时按第 3 节处理停机。注意：计划一旦写入状态板即被摘要冻结，改计划正文会触发 `plan mismatch` 停机（见第 3 节），不得直接改。 |
| `skipped: issue author <作者> is not trusted` | Issue 作者不在可信作者名单。 | 由可信作者（当前只有 `sxy999215`）重开任务 Issue。 |

## 3. 停机原因（halted）与处理步骤

停机时仲裁器先设置 `status:halted`，移除其他受管 Label，包括全部 `turn:` Label；随后若指定机器人及应用写的状态板评论仍在，则替换或插入第二行，将状态板首行改为「已停机（原因）」。`halt()` 不写新裁决正文；写 Label 或改板抛异常时会记入 `halt_write_failed`。处理原则：**先读日志与状态板定原因，再按 `docs/RECOVERY.md` 走人工恢复；原因未定前不删、不改、不重发任何东西。** 必须先完成人工核对，再由获授权人员清除 `status:halted`：清除后若状态板缺失，仲裁器下次运行会按现存评论从零重建，台账变空、令牌回到 `turn:claude`（第一轮第一位 agent），造成 R-1 要防止的静默重置。

| halted 原因 | 代码含义 | 处理步骤 |
|---|---|---|
| `plan block missing` | 正文完全没有 `ai-nexus-plan` 块（`plan is None`），但已存在指定机器人及 `board_app_id` 写的状态板评论。 | 不要直接按 `docs/USER-MANUAL.md` 补计划块了事；先按 `docs/RECOVERY.md` 人工核对状态板台账是否仍可信，确认计划块是被误删还是 Issue 本就不是任务 Issue，再由获授权人员裁决补计划块还是废弃该板。 |
| `plan mismatch` | 状态板存的计划摘要（`plan_hash` / `plan_version`）与当前 Issue 正文计划的摘要不一致。 | 1. 对照状态板台账 JSON 的 `plan_hash` 与当前计划块，确认哪边变了。2. 计划被改过即视为可疑：不得直接改板抹掉差异。3. 按 `docs/RECOVERY.md` 人工核对：确认计划变更是否经授权、冻结台账是否仍可信，再由获授权人员裁决。4. 旧板迁移补录的摘要不能证明此前未改，须人工核对（见 `docs/USER-MANUAL.md` 第 4.4 节）。 |
| `invalid board` | 状态板评论的台账 JSON 解析失败（损坏、缺字段、类型错），或存在冒充状态板的评论但找不到合法状态板。 | 1. 读状态板评论全文，确认哪一段 JSON 损坏。2. 不删除、不覆盖状态板评论。3. 按 `docs/RECOVERY.md` 从分页评论证据重建核对，交阶段审查裁决。4. 注意：伪造的状态板（非 `github-actions[bot]` 所写）会被忽略，只认 `board_app_id`（15368）所写。 |
| `ledger integrity fault` | 台账完整性校验失败：已计入评论的正文哈希与台账存证不符，或台账条目丢失且无存活项，或按评论 ID 重放冻结前缀与台账不一致。 | 1. 仲裁器已先尝试把冻结行写回状态板（若写回失败则报 `board update failed`）。2. 按 `docs/RECOVERY.md` 逐条核对分页评论：原始正文摘要、身份、应用、创建时间、消息 ID、顺序。3. 独立检查点尚未建立，**不能检测整板删除、替换或回滚**；无法验证时停止，交阶段审查裁决。 |
| `write failed` | 写状态板评论或改受管 Label 时抛异常（发评论/更新评论/设 Label 任一步失败）。 | 1. 先查 Actions 运行日志确认是哪一步失败（发板、更新板、设 Label）。2. 检查工作流权限与令牌是否有效、是否触及 GitHub 限流。3. 仲裁器下次运行会重算并只在内容变化时写入，可等下一次事件触发或每 5 分钟扫描重试；重复失败则人工介入，不要反复手动改 Label。 |
| `multiple boards` | 同一 Issue 存在多条机器人写的状态板评论。 | 1. 列出全部状态板候选评论（作者为 `github-actions[bot]` 且正文以状态板标记开头）。2. 不删除其中任何一条。3. 人工核对哪条是真板（以 `board_app_id` 15368 所写为准），其余按 `docs/RECOVERY.md` 交阶段审查裁决。 |
| `board missing` | 状态板评论缺失（`board_comment is None`），且存在任意以 `status:` 或 `turn:` 开头的受管 Label。无受管 Label 时不触发本条，全新 Issue 尚未建板是正常情况。 | 1. 确认状态板评论是被删还是从未生成。2. 不凭空重建状态板。3. 按 `docs/RECOVERY.md` 人工核对后，由获授权人员按批准的操作方案重建。 |
| `board update failed` | 台账失配后，仲裁器尝试把冻结行写回状态板时抛异常。 | 与 `write failed` 同流程，先查日志定是哪一步失败；同时该 Issue 仍处于 `ledger integrity fault`，须按其流程人工核对。 |
| `conflicting comment ID` | 同一次运行拉到的评论列表里，同一评论 ID 出现两次且内容不同。 | 1. 通常是分页/快照期间评论被改。2. 等下一次运行重拉（每次运行都从 GitHub 重算）；若连续多次出现，检查是否有并发写入在改评论，人工介入。 |

## 4. 常见拒绝原因表

发言被状态板判 ❌ 时，先看 `docs/USER-MANUAL.md` 第 4.3 节的拒绝原因表（作者不可信、未知 agent、代发不符、未轮到、msg_id 不符、字段无效）。要点：

- 已拒绝的评论永远不会再被计入，编辑它不会改变裁决；须按新 msg_id 重发一条。
- `not <agent>'s turn`：等 `turn:` Label 轮到自己，不要抢发。
- `claims <agent> but posted via app <应用>`：用了别人的连接器或代发，须用自己平台的官方连接器重发。
- `task already finished`：任务已结束，不得再发。

## 5. 日志查看位置

| 日志 | 位置 | 内容 |
|---|---|---|
| Actions 运行记录 | 仓库 Actions 标签页 → `ai-nexus arbiter` 工作流 → 某次运行 | 每次运行的触发事件（`issues` / `issue_comment` / `schedule` / `workflow_dispatch`）、每条 Issue 的 JSON 结果行（`issue`、`halted`/`skipped`、`ledger`、`rejected`、`labels`、`labels_corrected`）、失败行的 stderr。**这是首选排障入口。** |
| 状态板 | 任务 Issue 内 `github-actions[bot]` 的状态板评论 | 当前裁决、台账 JSON、拒绝记录、冻结行、迁移提示。 |
| 仲裁器标准输出 JSON | Actions 运行日志内 | `main` 每 Issue 打印一行 JSON；`run_issue` 返回的完整字典。 |
| 本地唤醒日志 | `state/run-log.jsonl`（`scripts/nx.sh` 每次跑一步追加一行；`reports/g1-run-log.jsonl` 为历史记录） | 旧调度器 CLI 的唤醒记录，只含本地操作，不含仲裁裁决。 |
| 阶段报告与证据 | `docs/REPORT-G1.2.md`、`docs/batch6/EVIDENCE.md`、`docs/batch6/REVIEW.md` | 各批实现状态、测试证据、复核发现 F-1–F-4。 |

注意：

- Actions 日志保留期本线未核实；排障时先看最近一次运行，重要结论及时抄录到 Issue 或报告里，不要只依赖日志链接。
- 仲裁器约 10–20 秒后更新状态板；刚发完评论先等一等再下结论。
- 定时扫描（schedule）是否实际运行未验证（G1.1 记载截至 2026-11-28 10:24 UTC 未观察到），不要以「等下一次扫描」作为唯一的恢复手段；事件触发（发评论、改 Label）与手动 `workflow_dispatch` 是可验证的触发方式。

## 6. TBD 清单（本文件未解决）

- [ ] Actions 日志保留期：未核实，待查 GitHub 文档后补。
- [ ] 独立检查点建立后，`ledger integrity fault` 与 `board missing` 的自动检测/恢复流程：待 B2 落地后补。
- [ ] 真实并发下的 `conflicting comment ID` 与写冲突表现：真实并发未验证，待实测后补。
