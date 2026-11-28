# G1.2 PR 准备文档

> 状态：准备文档，不代表 PR 已开、不代表可合并。
> 本文件由 lane5（第 5 线，复核＋定稿＋PR 准备）起草，基线 `840c1d0`。
> PR 标题与正文以下文定稿为准；开 PR、合入 `g1.2`、推送、合并到 `main` 均由调度方执行，本线不操作。

- 仓库：https://github.com/sxy999215/ai-nexus-test
- 源分支：`g1.2`（未合并；`main` 仍为 `07dc320`）
- 目标分支：`main`
- 审计基线：`b2cdcf5`（G1.2 审计与计划提交）；G1.1 基线：`07dc320`
- 日期：2026-11-28

## PR 标题（定稿）

```
G1.2: fail-closed hardening for arbiter board, plan freeze, numeric identity, fault recovery (B2/B3/B4/M1/M2/M4/M6/M7/N3/N4)
```

说明：标题只列批 1–批 4 已落地的审计项；批 5（M3、M5）未落地，不列入标题。标题经与 `docs/REPORT-G1.2.md` 草稿的建议标题逐字核对一致。

## PR 正文（定稿）

### Summary

G1.2 安全加固：仲裁器状态板 fail-closed、计划摘要冻结、数字身份绑定、写故障恢复与分页/暂停/无效输入处理。全部验证为本地 FakeGitHub / REST 桩测试；真实删除、真实并发、schedule 实测均未验证。本 PR 交付的是**部分完成版**，不是通过版。

### Scope（包含什么）

| 批 | 提交 | 内容 | 状态 |
|---|---|---|---|
| 批 1 | `58a2153` | 找回原第 54 项测试（`test_board_still_lists_an_accepted_comment_after_its_metadata_is_edited_away`，`tests/test_arbiter.py:245`）、测试类型修复、基线与跟踪文档 | 完成 |
| 批 2 | `58bba30`、`11bed42`、`2680afc` | B2 fail-closed 加固：板缺失＋受管标签＋重算台账非空时停机（裁决 R1）、台账完整性校验与重放比对、正文 SHA-256 存证、确定性排序；人工恢复流程（`docs/RECOVERY.md`） | PARTIAL：独立检查点未建立，不能检测整板删除、替换或回滚 |
| 批 3 | `6c9c17b`、`7e81775` | B3 计划摘要冻结（`Plan.digest()`，规范 JSON SHA-256）、B4 数字 ID 绑定（claude 2853652、chatgpt 1144995、板 15368，按 Issue #4 时间线实测）、N3 元数据严格校验（锚定开头、拒重复键、bool 不当 int） | PARTIAL：旧板迁移人工核对阻塞；B3/B4 验收仍阻塞 |
| 批 4 | `03c38a3` | M1 写故障恢复（post/lost_ack/update/labels）与增量标签保并发；M2 Issue 分页（250 项含 PR 过滤）；M4 暂停即冻结；M6 无效输入停机（7 种损坏板、4 种坏 order）与主循环单 Issue 失败继续；M7 原始身份与编辑证据；N4 拒绝展示截断最新 20 条并转义 | 局部完成：M1/M7/N4 为 PARTIAL（真实并发/删除未验证、完整 rejected JSON 仍无界） |
| 批 6 | `9d2d68f` | 复核与决策准备：`docs/REPORT-G1.2.md`（草稿）、`docs/batch6/REVIEW.md`、`docs/batch6/EVIDENCE.md`、`docs/batch6/ROLLBACK.md` | 完成（复核批 1–批 4；批 5 待补） |

改动规模（`b2cdcf5..840c1d0`，调度方实测 `git diff --numstat`）：

- `src/ai_nexus/arbiter.py` ＋224/−40；`src/ai_nexus/github_port.py` ＋53/−12；`src/ai_nexus/protocol.py` ＋13/−4
- 测试：`tests/test_arbiter.py` ＋71/−11、`tests/test_batch3_completion.py` ＋116、`tests/test_batch3_regression.py` ＋28、`tests/test_batch4.py` ＋154、`tests/test_cli.py` ＋1/−1、`tests/test_g1.py` ＋4/−4
- 收集数 53 → 112 项；文档新增 25 文件改动共 ＋1522/−75（含全部文档）

### 不包含什么

- **批 5（M3 旧调度器隔离及事务、M5 提示词注入边界）不在本 PR 当前内容中**——线 2 正在另一 worktree 执行，尚未落地。批 5 落地并复核后，须先补写 `docs/REPORT-G1.2.md` 批 5 章节与 `docs/batch6/EVIDENCE.md` 的 M3、M5 两行，再更新本文件与 PR 正文，方可进入合并条件检查。
- 不含生产 Issue/评论操作、不含权限/分支保护/CODEOWNERS/可见性/连接器权限改动、不含 Private、不含 schedule 实测。

### Test evidence（调度方亲手跑，基线 `840c1d0`，lane5 工作区）

| 命令 | 结果 |
|---|---|
| `/home/hatch/workspace/tools/g12-venv/bin/python -m pytest -q` | **112 passed**（0.76s），exit 0 |
| `/home/hatch/workspace/tools/ruff-venv/bin/ruff check .` | All checks passed!，exit 0 |
| `/home/hatch/workspace/tools/g12-venv/bin/python -m mypy --strict src tests` | Success: no issues found in 14 source files，exit 0 |
| `git diff --check` | 无输出，exit 0 |

批 6 复核（lane3，基线 `03c38a3`）同为 112 passed / ruff 全过 / mypy 0 错；红→绿重建：批 2 红 8 failed、批 4 红 20 failed / 6 passed；变异抽查 4 处（A2/B/C/D）均变红后恢复全绿。详见 `docs/batch6/REVIEW.md`。

### Known limitations（不得宣布通过的依据）

- OPEN：B1（权限全部放开为店主决定，暂不处理；实际权限未核实）。
- PARTIAL：B2（独立检查点未建立）、B3/B4（旧板迁移人工核对阻塞、验收阻塞）、M1（真实并发未验证）、M7（真实删除未验证）、N4（完整 rejected JSON 仍无界）。
- PENDING：M3、M5（批 5，线 2 执行中）。
- 暂缓（店主令）：N1 schedule 实测、Private。
- 复核发现 F-1–F-4（均为 Low，不拦路）：F-1 批 4 报告红跑数字与重建不一致（建议更正）；F-2 `arbiter.py:248` 死代码；F-3 `parse_plan` 计数边界；F-4 `Policy.load` 缺键 KeyError。详见 `docs/batch6/REVIEW.md`。
- 上线门槛（手册第 6 节）未达标：未达标只交付测试版/部分完成版——本 PR 即为部分完成版。

### Rollback

见 `docs/batch6/ROLLBACK.md`。`g1.2` 未合并时回滚即不合并；若已合并后需回滚，严格从新到旧逐批 revert（批 4→批 3 完成→批 3 部分→批 2 绿→批 2 红→批 2 部分→批 1），批 2 红/绿与批 3 两提交须成对 revert，禁止先 revert 批 3 而留批 4；revert 到 `b2cdcf5` 时期望回到 53 passed / mypy 27 错的审计基线。

## 合并条件清单（未满足，逐项写清状态）

| # | 条件 | 状态（2026-11-28，lane5 定稿时） | 责任方/下一步 |
|---|---|---|---|
| 1 | 批 5 落地并复核 | **未满足**——线 2（批 5，M3/M5）正在另一 worktree 执行，尚未落地；`docs/REPORT-G1.2.md` 批 5 章节为 TBD 占位，`docs/batch6/EVIDENCE.md` 的 M3、M5 两行为 PENDING | 线 2 落地后由调度方通知 lane5 进入第二阶段：复核批 5、补写章节与证据行、更新 TASKS/DECISIONS/BLOCKERS、REPORT 改为定稿 |
| 2 | ChatGPT 独立架构审查 | **未进行**——尚未安排；Claude 交叉审查因额度暂停未进行，不得用 Claude、不得模拟 Claude | 调度方安排 ChatGPT 审查；审查意见须写入 REPORT 后再议合并 |
| 3 | 店主最终审批 | **未进行**——须店主本人审批；关闭 Issue #3/#5、正式上线、合并到 `main` 均须店主本人授权，先挂起 | 调度方提请店主审批；未获批不得合并 |
| 4 | REPORT-G1.2.md 定稿 | **未完成**——当前为草稿；定稿须走 `docs/batch6/FINAL-CHECKLIST.md` 逐项核对，批 5 补写后方可定稿 | lane5 第二阶段执行 |
| 5 | 三门禁全绿（合入前最后一跑） | **当前基线全绿**（112 passed / ruff / mypy 0 错，见上表），但合入前须在 `g1.2` 最终状态上重跑一次确认 | 调度方合入时重跑 |
| 6 | F-1 数字更正 | **建议，不拦路**——批 4 报告“15 failed, 4 passed”与重建（20 failed, 6 passed）不一致，建议在合入前更正数字或注明为中间状态；F-2–F-4 同为建议，不拦路 | 调度方决定是否另派修复 |

**合并禁令**：上述条件 1–4 任一未满足，不得合并到 `main`；不得由本线自行 push、合入 `g1.2` 或合并到 `main`。PR 只可由调度方开立与合入。

## 合入顺序说明

1. 线 2 批 5 落地 → 调度方通知 lane5 进入第二阶段。
2. lane5 第二阶段：复核批 5（三门禁重跑、读 diff、核对批 5 报告断言、至少 1 处变异抽查）→ 补写 REPORT 批 5 章节与 EVIDENCE 的 M3、M5 两行 → 更新 TASKS/DECISIONS/BLOCKERS 的批 5 状态 → REPORT 由草稿改为定稿（仍明确写未宣布通过）→ 按 `docs/batch6/FINAL-CHECKLIST.md` 逐项核对 → 向调度方交卷（commit SHA＋测试日志＋证据）。
3. 调度方审过 lane5 第二阶段交卷后，按顺序合入 `g1.2` 再推送（先批 5，后 lane5 定稿与 PR 准备文档；顺序不可颠倒：定稿内容依赖批 5 落地）。
4. ChatGPT 独立架构审查（调度方安排）→ 审查意见落入 REPORT → 店主最终审批。
5. 店主批准后，调度方开 PR（用本文件定稿的标题与正文，须先按批 5 落地后的实际内容更新“不包含什么”与合并条件状态）→ 合并到 `main`。
6. 关闭 Issue #3/#5、正式上线等事项仍须店主本人逐项授权，不随本次合并自动办理；schedule 实测与 Private 继续暂缓。

## 红线遵守（本文件起草过程）

- 未操作任何生产 Issue/评论；未改分支保护、CODEOWNERS、仓库可见性、连接器权限；未碰凭据、未写秘密进代码/测试/提交；未改 Private；未做 schedule 实测；未用 Claude；旧 Issue #3/#5 未关闭。
- 本文件只新建文档性质内容（PR 准备），不改源码、不改其他任何文件。
