# G1.2 证据矩阵

基线：`03c38a3`（批 4 已完成并推送）；第二阶段复核基线 `fc85e44`（含批 5 合入 `90d7e47`）。历史复核时三门禁（复核人亲手跑，全量 `mypy --strict src tests`）：批 6 复核时 pytest **112 passed**、ruff 全过、mypy 0 错（14 文件）；第二阶段复核时 pytest **129 passed**、ruff 全过、mypy 0 错（15 文件）。未联网、未操作真实 GitHub；全部证据为本地 FakeGitHub / REST 桩测试。

fix1 基线 `e1824e3` 实测：pytest **259 passed**、ruff 通过、`mypy --strict src tests` 27 文件 0 错；命令分别为 `/tmp/g12-venv2/bin/python -m pytest -q`、`/tmp/g12-venv2/bin/ruff check src tests`、`/tmp/g12-venv2/bin/mypy --strict src tests`。fix1 本工作树实测：pytest **264 passed**、ruff 通过、mypy 27 文件 0 错（同上命令）。以下复核数字均为当时的历史记录。

状态口径：OPEN＝未处理；PARTIAL＝局部实现、验收仍阻塞；PASS（本地）＝本地实现＋测试通过、真实环境未验证；PENDING＝待落地后补（本阶段已无 PENDING 项）。

| 项 | 状态 | 修复提交 SHA | 测试证据（测试名＋数量） | 未验证项 |
|---|---|---|---|---|
| B1 规则可被有写权限的 AI 改写 | OPEN（店主决定暂不处理） | —（无修复；权限/分支保护/CODEOWNERS/可见性/连接器权限均未改动） | — | 实际权限未核实；不可宣称关闭 |
| B2 状态板单副本、无完整性/恢复锚点 | PARTIAL | `2680afc`（fail-closed 加固）；设计见 `58bba30`、`docs/RECOVERY.md`、`docs/DECISIONS.md` 的 B2 提议 | `test_integrity_fault_stops_before_accepting_new_message`（5 例：missing/edited/metadata/board_edit/duplicate）、`test_deleted_board_with_managed_labels_halts`、`test_out_of_order_and_duplicate_history_is_deterministic`、`test_conflicting_duplicate_comment_halts`；红提交 `11bed42` 在父提交上重跑 8 failed | 独立检查点渠道未建立（存储/认证/单调版本/恢复写入能力均未选定）；不能检测整板删除、替换或回滚；自动恢复验收仍阻塞 |
| B3 可变计划重解释冻结台账 | PARTIAL | `6c9c17b`（严格解析）、`7e81775`（摘要冻结） | `test_plan_drift_halts_without_writes`、`test_plan_fields_frozen`、`test_board_contains_plan_digest`、`test_removed_and_repeated_plan_skip_without_writes`、`test_legacy_plan_migration_discloses_limit`、`test_duplicate_plan_blocks_rejected`、`test_duplicate_json_key_rejected`（批 3 两个测试文件在 e1824e3 共 24 个收集项） | 旧板迁移人工核对阻塞（补录摘要不能证明此前未改）；B3/B4 验收仍阻塞 |
| B4 未绑定参与者可冒用 | PARTIAL | `7e81775` | `test_unregistered_app_is_rejected`、`test_app_must_match_claimed_agent`、`test_rest_uses_timeline_identity`、`test_timeline_missing_identity_fails_closed`、`test_forged_bot_board_halts`；变异抽查 B：身份校验置 `False` 后 2 failed | 真实时间线 API、生产评论和权限未在本批操作验证；codex/muse 未登记、不能被接受（按设计）；验收仍阻塞 |
| M1 部分写入、重复及并发缺乏完整故障验证 | PARTIAL | `03c38a3` | `test_write_fault_recovers`（4 例：post/lost_ack/update/labels）、`test_incremental_labels_preserve_concurrent_normal_label` | 真实并发未验证；评论/标签无已验证的 CAS/ETag 条件写；多次增量写之间仍有竞态 |
| M2 扫描遗漏（Issue 不分页） | PASS（本地） | `03c38a3` | `test_open_issues_pagination`（250 项，含 PR 过滤） | 评论分页跨页期间新增/删除评论不能保证原子快照；真实跨页竞态未验证 |
| M3 旧 SQLite 调度器仍可启动并冲突 | PASS（本地） | `de4b11b`（合入 `90d7e47`） | 批 5 共 17 例（`tests/test_batch5.py`，第二阶段复核时全量 129 passed）：租约/交接事务（过期租约恢复与发布不写消息、交接任务更新失败回滚）、禁用开关与标签唯一写入者（`tick`/`run_step` 默认拒绝、CLI 七命令设门、AST 断言唯一调用点 `arbiter.py:421`）；变异抽查：恢复 `_finish` 写标签后 2 failed，备份恢复、md5 一致后全绿 | 真实 GitHub 并发未验证；F-5：`test_handoff_interruption_leaves_no_orphan_step` 未实际注入中断（`handoff` 内联更新任务、不调 `set_task_state`）；F-6：CLI 设门测试只覆盖 `claim` 与 `status` |
| M4 暂停仍消费评论 | PASS（本地） | `03c38a3` | `test_pause_freezes_and_resumes`；变异抽查 C：暂停早返置 `False` 后 1 failed | “暂停即冻结”本身是供阶段审查推翻的裁决（DECISIONS.md），复核不替阶段审查拍板 |
| M5 提示词注入边界不足 | PASS（本地） | `de4b11b`（合入 `90d7e47`） | 批 5 共 17 例（`tests/test_batch5.py`，第二阶段复核时全量 129 passed）：`test_build_context_fences_untrusted_data`、`test_build_context_minimizes_and_truncates`、`test_build_context_delimiter_breakout_fails`、对抗电池 5 例（参数化）、`test_build_context_drops_unaccepted_text`；失败先行 16 failed、1 passed（`/tmp/batch5-pytest-output.txt`） | 真实模型攻击未执行，对抗电池为字符串级，不能证明真实模型注入抵抗；F-7：截断上限口径——单块实测最长 4011 字符（非 4000），总长 8000 在当前计划形状下实测守住、长标题/多块下可超（30 步、500 字符标题实测 17237） |
| M6 格式异常可造成单 Issue 处理失败 | PASS（本地） | `03c38a3` | `test_bad_order`（4 例）、`test_invalid_board_halts`（7 例）、`test_unknown_plan_fields_ignored`、`test_main_continues_and_logs_failure` | 同一损坏 Issue 每次扫描重复失败、仅靠 Actions 日志可见，无独立持久化去重（已披露） |
| M7 编辑/删除的冻结保证依赖状态板存在 | PARTIAL | `03c38a3`（身份/哈希存证）；`2680afc`（删除停机条件） | `test_original_identity_and_edit_evidence` 及原有删除/编辑测试（含第 54 项测试 `test_board_still_lists_an_accepted_comment_after_its_metadata_is_edited_away`） | 真实删除未验证；哈希与板同属可编辑副本、非独立信任根 |
| N3 顺序及协议校验不足 | PASS（本地） | `6c9c17b`、`7e81775` | `test_metadata_must_start_comment`、`test_bool_protocol_rejected`、`test_duplicate_json_key_rejected`、`test_invalid_metadata_rejected`（参数化多例）；`arbitrate`/`run_issue` 按 comment ID 排序 | REST 响应顺序/翻页稳定性依赖外部行为；`lease_id` 只允许 `manual`、不代表租约保护（已披露） |
| N4 容量和显示 | PARTIAL | `03c38a3` | `test_rejected_limits`（4 例：0/20/21/250）、`test_rejected_display_bounded_and_escaped` | 完整 rejected JSON 仍无界（板内 state 含全部记录），不能保证不触及 GitHub 评论大小限制；65536 字符为设计约束、未在真实环境核实触发阈值 |
| N1 安全专项第 9 项（schedule 实测） | 暂缓（店主令） | — | 仅静态审计：工作流含每 5 分钟 schedule、手动触发、同一并发组 | 不做实测、不列入本阶段验收；手动/事件触发不能证明 schedule 生效 |

## 补充说明

- N2（测试数量差异）：已解决——原第 54 项由 Claude 交接包找回（批 1，`58a2153`），批 6 复核时收集 112 项；G1.1 报告“mypy --strict 通过”的说法已在 `docs/BASELINE.md` 更正。
- 复核发现（非审计原项）：见 `docs/batch6/REVIEW.md` 的 F-1–F-4（均为 Low、不拦路）：批 4 报告红跑数字与重建不一致；`arbiter.py:248` 死代码；`parse_plan` 计数边界；`Policy.load` 缺键 KeyError。
- 变异抽查（复核人亲手做）：A2（第 54 项守卫）、B（B4 身份校验）、C（M4 暂停冻结）、D（B2 完整性停机）均变红后恢复全绿；另一次误选改动点（A）未变红，已在 REVIEW.md 注明原因。红→绿重建：批 2 红 8 failed、批 4 红 20 failed/6 passed（与批 4 报告数字差异见 F-1）。
- 第二阶段复核发现（批 5，lane5）：见 `docs/REPORT-G1.2.md` 批 5 章节的 F-5–F-8（均为 Low、不拦路）：F-5 中断测试未实际注入、F-6 CLI 设门测试只覆盖 `claim` 与 `status`、F-7 截断上限口径（单块实测 4011 字符；总长 8000 在当前计划形状下守住、长标题下可超）、F-8 `status`“只读”指不写任务状态。变异抽查（复核人亲手做）：恢复 `_finish` 写标签后 2 failed，备份恢复、md5 一致后当时 129 passed；截断边界探针：单块 5000 字符 Issue 正文 → 块内 4011 字符，30 步短标题总长恰为 8000，30 步 500 字符标题总长 17237。
