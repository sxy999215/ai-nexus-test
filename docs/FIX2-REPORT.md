# G1.2-fix2 修复报告

- 基线：`g1.2-fix1` 尖端 `09f3500`；本分支 `g1.2-fix2`，未合 main
- 依据：Claude 再审 `docs/G1.2-FIX1-REREVIEW-CLAUDE.md`（`claude-review` @ `06c949a`，结论有条件通过）
- 范围：只修合 main 前必须修的两条 R-9（Major）与 R-10（Minor，文档）；R-11/R-12 两个 Minor 按再审结论下轮再修，本轮未动
- 方法：两路并行 Codex（模型 gpt-6.1-terra），协调员逐路合入、亲手重跑三门禁与变异验证

## 合入链

- A `144b4c8` fix2-laneA：R-9 halt on invalid plan when board exists
- B `1304807` fix2-laneB：R-10 update TROUBLESHOOTING.md section 3
- 合并 `236de84` fix2: merge lane B（无冲突）
- 本报告（尖端 SHA 见协调员交卷时核对）

## R-9（Major）：计划块改成非法内容后静默停转

- 位置：`src/ai_nexus/arbiter.py` `run_issue` 的 `except PlanError` 分支
- 修法：照搬 `plan is None` 分支的条件——取评论，有 BOT（`board_app_id`）写的状态板评论时 `return halt("invalid plan", comments)`；无板时保持 `skipped: invalid plan: …`。停机理由字面量就是 `"invalid plan"`，未附加错误细节，未发明其他条件。改动 `arbiter.py` +4 行。
- 回归测试（`tests/test_arbiter.py`，新增 2 个）：
- `test_invalid_plan_halt_is_visible`：复现 Claude 探针 P1（板已存在、claude 已计入 1 条、protocol 改成 2）→ `halted == 'invalid plan'`、`labels == {'status:halted'}`、无 `turn:`、板第二行含 `invalid plan` 且不含「轮到」。
- `test_invalid_plan_without_board_is_skipped`：无板时非法 plan 仍只 `skipped`，不建板、不设标签。
- 一处必要的旧测试改写（`tests/test_batch3_completion.py`，7 行）：旧 `test_repeated_plan_skips_without_writes` 断言「板已存在＋非法 plan → skipped 且无写操作」，正是 R-9 要改掉的行为；已最小改写并改名 `test_repeated_invalid_plan_halt_is_idempotent`：首次非法 plan 停机（`halted == 'invalid plan'`），随后重复跑不再产生任何写操作（保留原测试「重复运行无写」的意图）。
- 变异验证（协调员亲手）：去掉 R-9 的 halt 调用 → `test_invalid_plan_halt_is_visible` 与 `test_repeated_invalid_plan_halt_is_idempotent` 同时变红（2 failed）；恢复后 275 全绿。

## R-10（Minor，文档）：TROUBLESHOOTING.md 第 3 节与新行为对齐

- 改动：仅 `docs/TROUBLESHOOTING.md`，4 行新增、3 行删除；全文无。
- 五处修改逐条对照代码复核通过（协调员亲手复核）：
1. 第 3 节开头「停机时保留现有 Label 与状态板」→ 真实行为（写 `status:halted`、去掉 `turn:`、改写状态板首行）：`arbiter.py` 内嵌 `halt()`（第 334–358 行）；`Verdict.labels()`（第 186–189 行）halted 只返回 `["status:halted"]`；`github_port.py` `set_managed_labels`（第 194–202 行）＋`MANAGED_PREFIXES`（第 17 行）删掉所有不在 wanted 里的受管 Label。
2. `board missing` 触发条件 → 新条件（状态板缺失且存在任意受管 Label 即停机，无重算）：`arbiter.py` 第 398–401 行。
3. 新增 `plan block missing` 行：`arbiter.py` 第 366–371 行（`plan is None` 且存在 BOT 状态板评论即停机）。
4. 清除 `status:halted` 的前提（须先人工核对、再由授权人执行；清掉后仲裁器按现存评论从零重建，台账变空、令牌回到第一轮第一位 agent）：`arbiter.py` 第 398–401 行（板缺失＋无受管 Label 不停机）＋第 438–449 行（无板时发新板、`arbitrate` 从空 `Board` 重算）。
5. 第 2 节 `skipped: invalid plan` 行与 R-9 新行为一致（有板时停机、无板时仍跳过）：与 Lane A 的代码改动一致，合入后复核通过。

## 三门禁（合入后尖端亲手重跑，全过）

```
pytest -q 275 passed（基线 273＋A 新增 2，无减少）
ruff check. All checks passed!
mypy --strict src tests Success: no issues found in 27 source files
```

## 针对性验证（协调员亲手，变异后均恢复、恢复后重跑全绿）

1. R-9 回归测试通过（含 P1 复现与无板跳过两场景）。
2. 变异：去掉 R-9 的 halt 调用 → 2 failed；恢复后 275 全绿。
3. 文档逐条对照代码复核：五处修改均有代码位置对应，无一处与代码不符。

## 遗留与未验证

- R-11（新 Issue 预带受管 Label 永久停机）、R-12（停机 Issue 每轮写两次板）按再审结论下轮再修，本轮未动。
- B1 仍按店主决定未关闭（独立检查点未建立，不能检测整板删除/替换/回滚）；N1（schedule 实测）仍暂缓。
- 所有结论只在 FakeGitHub/本地验证。真实 GitHub API 的时间线身份缺口和分页漏读概率未实测。
- 本轮不宣布「可合 main」。针对性复核（跑回归测试、改坏验证、看文档）等店主决定由谁做。

## 回滚

本分支尚未合 main。如需撤销 fix2，在 `g1.2-fix2` 分支上 `git revert -m 1 236de84`（先 revert 合并提交），或直接把分支 reset 回 `09f3500`。revert 后期望回到 273 passed。
