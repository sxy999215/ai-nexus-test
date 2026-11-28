# G1.2 修复轮报告（FIX1）

- 审查依据：Claude 交叉审查 `docs/G1.2-CROSS-REVIEW-CLAUDE.md`（`claude-review` 分支，commit `4e6f7a6`；结论**不通过**；审 `976dd61`，代码结论同样适用于 `e1824e3`）。
- 修复基线：`g1.2` 尖端 `e1824e3`；修复分支 `g1.2-fix1`；`main` 仍为 `07dc320`，未动。
- 执行：Codex 四路并行（模型只用 `gpt-6.1-terra`），协调员逐路合并、每合一路重跑三门禁。
- 状态：**未宣布可合 main**，等 Claude 再审。

## 四路交卷

| 路 | 负责 | Commit | 三门禁（本路） |
|---|---|---|---|
| A | R-1 | `80a01a7` | 261 passed / ruff 过 / mypy 0 错 |
| B | R-2 | `274e415` | 263 passed / ruff 过 / mypy 0 错 |
| C | R-3＋R-5 | `4d182e5` | 262 passed / ruff 过 / mypy 0 错 |
| D | R-4＋R-6/R-7/R-8 | `6b9aa04` | 264 passed / ruff 过 / mypy 0 错 |

## 逐项修法与测试

- **R-1（Major，板缺失检测写反）**：`run_issue` 板缺失分支改为"存在任何受管标签（`status:`/`turn:`）即停机 `board missing`"，删掉旧的"重算台账非空且标签与重算一致才停机"条件。新增参数化回归测试 `test_deleted_board_and_accepted_comment_halts`（删板＋删唯一已计入评论、删板＋评论去元数据两变体），修前两变体全红（静默重置），修后均返回 `halted == 'board missing'`。既有测试 `test_deleted_board_with_managed_labels_halts`（仅删板）继续通过；全新 issue 无受管标签时仍正常首建板。
- **R-2（Major，重放不认旧 rejected）**：完整性重放从空 `Board()` 重判改为用旧板拒绝记录做种子（`Board(rejected=dict(old.rejected))`），重放语义与 `arbitrate` 正常路径一致。新增 4 测试：身份暂缺后补齐、新 agent 登记后重发两场景（修前均 `halted: ledger integrity fault`，修后两轮复跑均不停机、台账不变），以及有拒绝记录在场时编辑/删除已计入评论仍停机（`test_integrity_fault_with_rejected_record`）。M7/B2 完整性检测未动。
- **R-3（Major，停机不可见）**：`run_issue` 内新增 `halt(reason, comments)` 辅助，所有 halt 路径改走它，统一写标签 `["status:halted"]`（无 `turn:`），有板评论时把板首行改写为「已停机（原因）」；`Verdict` 新增 `halted` 状态＋`halt_reason`，`render_board` 首行映射为「已停机（原因）」。完整性故障路径的冻结板改用 halted Verdict 渲染，不再写 "running"。删计划块：有板时改为 halt `"plan block missing"`，无板时保留原 skip。新增 3 回归测试（完整性停机可见、删计划停机可见、其余 halt 路径同样走 `halt()`）。既有测试按新行为调整 3 处（均属意图内的行为变更，见 Lane C 交卷说明）。
- **R-5（Minor，done 加 stop 变 paused）**：`arbitrate` 的 `stopped` 早返改为 ledger 已满时返回 `"done"`。新增 `test_done_stays_done_when_stopped`。
- **R-4（Major，B4 无测试守护）**：新增参数化测试 `test_unregistered_agent_is_rejected[None]` / `[999]`（未登记 agent 以任意 app 发首轮发言必须被拒）。变异验证：把 `arbiter.py` 条件改回旧语义 → 2 failed；恢复后 2 passed（本轮协调员亲手重做，见下）。
- **R-6（Minor，拒绝事件被回滚）**：`store._guarded` 与 `handoff` 的拒绝分支改为先正常退出原事务、再在新 `with self.db:` 里写 REJECTED 日志、然后 raise；成功路径日志仍在原事务内。新增 2 测试（断言 `store.events()` 含 REJECTED 行）；用 HEAD 原版 `store.py` 替换变异 → 2 failed，恢复后 2 passed。
- **R-7（Minor，文档不一致）**：以 `e1824e3` 为准逐项核对：EVIDENCE.md 的 112/129 等数字全部标注为历史复核时数字，新增实测行（fix1 基线 `e1824e3`：pytest 259 passed、mypy 27 文件）；补齐 `docs/batch1/2/3/REPORT.md`（均声明为 fix1 轮事后重建、引 SHA 与收集数）；REPORT-G1.2 确认位于 `docs/`，PR.md 与 FINAL-CHECKLIST.md 中两处「见 REPORT-G1.2.md」改为明确路径 `docs/REPORT-G1.2.md`。PR.md:79 的「129 passed」未改——它是 lane5 第二阶段复核当时的历史数字，改写即造假。另：本轮协调员顺手修了 `docs/batch6/ROLLBACK.md:8` 的尖端 SHA（`e328099` → `e1824e3`，D 路指出、R-7 范围外的一行）。
- **R-8（Minor，tick 开关无测试）**：新增 `test_tick_checks_legacy_switch_before_run_step`（环境变量未设时 tick 必须抛 RuntimeError，且 run_step 桩一次也不被调用）。变异：只删 tick 内 `_require_legacy_enabled()` 一行 → 1 failed；恢复后 1 passed。

## 协调员合入

- 合入顺序 A → B → C → D，每合一路重跑三门禁。A、B、D 干净合入；C 合入时 `arbiter.py` 与 `tests/test_arbiter.py` 冲突（A/C 同动 `run_issue` 板缺失分支），亲手解完：板缺失分支取 A 的条件（任何受管标签即停机）＋C 的 `halt()`（写 `status:halted`、去 `turn:`）；测试取两路全集。无代码被静默丢弃。
- **合入后发现的真交互 bug（A＋C）**：C 路把所有 halt 路径统一走 `halt()`（写 `status:halted` 标签），导致写失败 halt 也写标签——板首次发失败后，下轮板仍缺失＋已有受管标签，R-1 规则直接判 `board missing` 停机，`test_write_fault_recovers[post]` 失败。修法（协调员提交 `9d7b03e`）：瞬时写失败只报 halt、不写标签，下轮重试发板；R-1 的板缺失停机保持粘性（不停机则第一轮 halt 写的 `status:halted` 会让第二轮继续停机）。另把 A 路测试的标签断言更新为新行为（停机后 `{'status:halted'}`、无 `turn:`）。修后三门禁全绿。

## 最终三门禁（g1.2-fix1 尖端，协调员亲手重跑）

```
$ /tmp/g12-venv2/bin/python -m pytest -q
273 passed
$ /tmp/g12-venv2/bin/ruff check .
All checks passed!
$ /tmp/g12-venv2/bin/mypy --strict src tests
Success: no issues found in 27 source files
```

测试数 259 → 273（A＋2、B＋4、C＋3、D＋5），只增不减。

## 四项针对性验证（协调员亲手重做，变异后均 git checkout 恢复、恢复后重跑确认全绿）

1. **R-1 复现**：`test_deleted_board_and_accepted_comment_halts` 两变体通过——删板＋删唯一已计入评论后停机 `board missing`，不新建板、标签为 `{'status:halted'}`、无 `turn:`。
2. **R-2 两场景**：`test_replay_preserves_rejection_when_identity_arrives_late`、`test_replay_preserves_rejection_after_agent_onboarding` 通过——身份暂缺后补齐、新 agent 登记后重发，均不再误停机；完整性检测仍有效（编辑/删除已计入评论仍 `ledger integrity fault`）。
3. **R-3 可见性**：`test_integrity_halt_is_visible`、`test_deleted_plan_halt_is_visible` 通过——停机时标签 `{'status:halted'}`、无 `turn:`、板首行含停机原因且不含「轮到」。
4. **R-4 变异**：把 `arbiter.py` 条件改回旧语义 → `test_unregistered_agent_is_rejected` **2 failed**；恢复后全量 **273 passed**。

## 遗留问题

- Lane C 说明：`halt()` 写标签/板是尽力而为，GitHub 拒绝写入时结果带 `halt_write_failed`，此时可见性无法保证（Fake 测试中未触发）；完整性故障路径会写两次板（先渲染 halted 板，再由 `halt()` 做首行替换），第二次替换后首行不带 `｜task_id` 后缀，属外观小不一致。
- Lane D 说明：EVIDENCE.md 与 PR.md 批 5 行的「`tests/test_batch5.py` 17 例」是批 5 交付时的历史数，本轮加 3 例后该文件现为 20 例；按「不改写历史数字」口径未动。
- R-2 触发条件中"时间线身份缺口在真实 API 上的出现概率未验证"（Claude 原话），本次只在 Fake 上验证。

## 红线遵守

不合 main、不关 Issue、不碰生产 Issue/评论/权限、不改 Private、不做 schedule 实测、Codex 全程 `gpt-6.1-terra`、无秘密写入文件（各路 grep 自查）。
