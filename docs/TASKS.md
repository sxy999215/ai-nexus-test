# 任务状态

| 状态 | 任务 | 证据或下一步 |
|---|---|---|
| PASS | 找回原第 54 项并验证 | Claude 交接包补丁；收集和变异验证见 [基线](BASELINE.md) |
| PASS | 测试类型修复及质量门禁 | [基线](BASELINE.md) 列出三条命令、退出码和结果 |
| PASS | 建立基线与跟踪文档 | `docs/BASELINE.md`、`TASKS.md`、`DECISIONS.md`、`BLOCKERS.md` |
| TODO | B2/B3/B4 与其他审计修复 | 按 [计划](G1.2-PLAN.md) 分批执行 |
| BLOCKED | 真实删除及并发验证 | App 数字 ID 已从 Issue #4 时间线核实；见 [阻塞](BLOCKERS.md) |
| BLOCKED | schedule 实测 | 店主令暂缓 |

店主 2026-11-28 10:48 令：从现在起不问店主，审查由调度方 Muse 代行。任何 PR 不得自行合并到 main；推分支并报告后由调度方审查，审过由调度方合并，不达标打回。关闭 Issue #3/#5、正式上线等须店主本人授权的事项先挂起，不擅自决定。

第 2 批：fail-closed 局部加固已实现，待阶段审查；独立持久检查点渠道尚未选定，B2 仍为 **PARTIAL**，不得宣称完全修复。

第 3 批续做：B3 计划摘要冻结、B4 数字 ID 绑定和 N3 元数据校验已在本地实现并以 Fake 测试，待调度方审查；旧板迁移人工核对与独立检查点仍阻塞。M4 暂停消费行为留第 4 批，schedule 实测继续暂缓。

## 第 4 批（本地实现，待阶段审查）

| 项 | 状态 | 证据 |
|---|---|---|
| M1 写故障与标签竞争 | PARTIAL | `test_write_fault_recovers` 四种故障、`test_incremental_labels_preserve_concurrent_normal_label`；真实并发 BLOCKED |
| M2 分页 | PASS | `test_open_issues_pagination` 250 项含 PR；快照边界见决策 |
| M4 暂停 | PASS | `test_pause_freezes_and_resumes`；冻结裁决待阶段审查 |
| M6 无效输入 | PASS | `test_bad_order` 四例、`test_invalid_board_halts` 七例、`test_unknown_plan_fields_ignored`、`test_main_continues_and_logs_failure` |
| M7 审计 | PARTIAL | `test_original_identity_and_edit_evidence` 及原有删除/编辑测试；真实删除 BLOCKED |
| N4 容量和显示 | PARTIAL | `test_rejected_limits` 四例、`test_rejected_display_bounded_and_escaped`；完整 JSON 仍无界 |

门禁：112 passed；ruff 通过；mypy strict 14 文件通过；`git diff --check` 通过。详情见 [报告](batch4/REPORT.md)。

第 5 批：M3、M5 本地实现，第二阶段复核通过（PASS（本地））；证据见 `docs/batch5/REPORT.md`，复核见 `docs/REPORT-G1.2.md` 批 5 章节（发现 F-5–F-8，Low，不拦路）；真实模型攻击、真实 GitHub 并发未验证。

门禁（第二阶段复核，基线 `fc85e44`，全量 `mypy --strict src tests`）：129 passed；ruff 通过；mypy strict 15 文件通过；`git diff --check` 通过。
