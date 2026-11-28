# REPORT-G1.2（定稿，未宣布通过）

> 状态：定稿（未宣布通过）。G1.2 未完成，不得宣布通过、不得进入 G2、不得合并到 main。
> 定稿依据：2026-11-28，lane5 第二阶段（批 5 复核＋定稿）；定稿基线 `fc85e44`（含批 5 合入 `90d7e47`）；复核人亲手跑三门禁：pytest 129 passed、ruff 全过、`mypy --strict src tests` 15 文件 0 错（全量 `src tests`）。
> 本报告由第 6 批（复审与决策准备，lane3）起草；批 5（M3/M5）章节由 lane5 第二阶段补写并复核。
> ChatGPT 独立架构审查、店主最终审批尚未进行；Claude 交叉审查未进行（额度已于 11:48 恢复，任务已定：合入完成后的 `g1.2` 全量 diff 交叉审查，分支 `claude-review`，报告交 `docs/G1.2-CROSS-REVIEW-CLAUDE.md`，待合入完成后开工）。

- 仓库：https://github.com/sxy999215/ai-nexus-test
- 分支：`g1.2`（未合并；`main` 仍为 `07dc320`）
- 基线：`03c38a3`（批 4 已完成并推送）；审计对象：`07dc320`（`docs/G1.2-AUDIT.md`）
- 日期：2026-11-28

## 各批摘要

### 批 1（`58a2153`）：基线与第 54 项测试——完成

找回 Claude 交接包中的原第 54 项测试（`test_board_still_lists_an_accepted_comment_after_its_metadata_is_edited_away`，`tests/test_arbiter.py:245`），修复测试类型错误，建立 `docs/BASELINE.md` 与跟踪文档（TASKS/DECISIONS/BLOCKERS）。更正 G1.1 报告“mypy --strict 通过”的说法：只查 src 为 0 错，含 tests 为 27 错。基线：54 passed、ruff 全过、mypy 0 错。

### 批 2（`58bba30`、`11bed42`、`2680afc`）：B2 fail-closed 加固——PARTIAL

先写失败测试（`11bed42`，红提交），再实现（`2680afc`）：板缺失＋受管标签＋重算台账非空时停机（裁决 R1）、台账完整性校验与重放比对、正文 SHA-256 存证、确定性排序；`docs/RECOVERY.md` 给出人工恢复流程，`docs/DECISIONS.md` 给出独立检查点设计提议。**未完成**：独立检查点渠道未建立（存储/认证/单调版本/恢复写入能力均未选定），不能检测整板删除、替换或回滚；B2 仍为 PARTIAL。

### 批 3（`6c9c17b`、`7e81775`）：B3 计划冻结、B4 数字 ID、N3——PARTIAL

计划以规范 JSON SHA-256 冻结（`Plan.digest()`），板存摘要与协议版本，不一致即停机；数字身份按 Issue #4 时间线实测绑定（claude 2853652、chatgpt 1144995、板 15368），未登记一律拒绝，slug 不再作为身份依据；元数据锚定开头、拒重复键、bool 不当 int。**未完成**：旧板迁移人工核对阻塞（补录摘要不能证明此前未改）；B3/B4 验收仍阻塞；真实时间线 API、生产评论和权限未操作验证。

### 批 4（`03c38a3`）：M1、M2、M4、M6、M7、N4——局部完成

M1 写故障恢复（post/lost_ack/update/labels）与增量标签（保并发普通标签）；M2 Issue 分页（250 项含 PR 过滤）；M4 暂停即冻结（供阶段审查推翻的裁决）；M6 无效输入停机（7 种损坏板、4 种坏 order 等）与主循环单 Issue 失败继续；M7 原始身份与编辑证据；N4 拒绝展示截断最新 20 条并转义。**未完成**：M1 真实并发未验证、M7 真实删除未验证、N4 完整 rejected JSON 仍无界——三项均为 PARTIAL。

### 批 5（`de4b11b`，合入 `90d7e47`）：M3、M5——本地完成（PASS（本地））

M3：旧 SQLite 调度器默认禁用（`AI_NEXUS_LEGACY_RUNNER=1` 才显式启用，`runner.py:_require_legacy_enabled`；`run_step`、`tick` 与 CLI 七命令 `init/claim/check/context/save/render/published` 均设门，`status` 不设门、只读任务状态）；租约校验与消息写入同一事务（`store.py:_guarded` 的 `on_success` 回调在 `BEGIN IMMEDIATE` 事务内执行，`recover_published`/`mark_published` 的消息 INSERT 在该事务内，过期租约抛 `StaleLease` 回滚）；`handoff` 单事务完成步骤 HANDOFF＋任务 COMPLETED（`store.py:289`）；`_finish` 不再写受管标签，`src` 内 `set_managed_labels` 唯一真实调用点为 `arbiter.py:421`，仲裁器是唯一写入者。

M5：`build_context` 用裸 `<data>` 块隔离不可信内容，评论标题行带来源（`msg_id`、`agent`），大小写不敏感转义 `</data>` 与 `<data>`，超长内容截断并标记 `[truncated]`；第一轮不含评论，未登记评论 ID 的文本被排除；对抗电池 5 例（字符串级）通过。

测试：新增 `tests/test_batch5.py` 17 例（收集数 112→129）；失败先行 16 failed、1 passed（输出 `/tmp/batch5-pytest-output.txt`，复核人已核对）；旧测试改动为行为变更驱动的断言更新（`test_g1.py`、`test_cli.py` 加 env 开关，标签断言改为断言 runner 不写标签，`desired_labels` 纯函数仍验证；未删测试，其他断言未动），调度方已裁决接受。

第二阶段复核（lane5，基线 `fc85e44`）：重跑三门禁 129 passed / ruff 全过 / mypy 15 文件 0 错；逐行读批 5 diff；核对批 5 报告断言；变异抽查 1 处（恢复 `_finish` 的写标签调用 → `test_runner_never_writes_managed_labels`、`test_only_arbiter_writes_managed_labels` 均变红 2 failed；从备份恢复、md5 核对一致后全绿 129 passed）。批 5 报告其余 3 处变异本阶段未重跑，以批 5 报告记录为准。复核发现 F-5–F-8（均为 Low，不拦路，见下）。

复核发现（第二阶段，F-5–F-8；F-1–F-4 见 `docs/batch6/REVIEW.md`）：

- F-5（Low，测试有效性）：`tests/test_batch5.py:120` 的 `test_handoff_interruption_leaves_no_orphan_step` 替换 `Store.set_task_state` 注入中断，但现行 `handoff`（`store.py:289`）是内联 `UPDATE tasks`、从不调用 `set_task_state`，注入未实际触发，断言在正常路径上恒真，不能证明中断时无孤儿步骤。原子性本身由相邻测试 `test_handoff_task_update_failure_rolls_back_step`（`:133`，在 `UPDATE TASKS` 处注入 `ConnectionError`，验步骤仍为 PUBLISHED、任务仍为 RUNNING）真实覆盖；建议后续将 F-5 测试改名或改写，不在本阶段修（不碰 tests/）。
- F-6（Low，覆盖不全）：`test_cli_legacy_commands_require_explicit_enable`（`tests/test_batch5.py:185`）只实测 `claim`（设门）与 `status`（不设门），其余六个设门命令（`init/check/context/save/render/published`）未逐个测。设门为单行集合判断，风险低。
- F-7（Low，文档准确性）：截断上限口径比实现保证更强。单块截断为 `content[:4000] + "[truncated]"`，实测最长 4011 字符（5000 字符 Issue 正文 → 块内 4011 字符）；总长 8000 在当前计划形状下实测守住（两探针总长恰为 8000），但函数未对块数与标题长度设上限——30 步、500 字符标题的计划下总长实测 17237（`available < 11` 时仍追加完整 `[truncated]` 标记）。当前 `two_muse_plan`（4 步、短标题）下不触发。批 5 报告与 `docs/DECISIONS.md` 的“4000/8000 字符上限”表述须按此理解。
- F-8（Low，表述精度）：`status` 命令的“只读”指不写任务状态；`cli.py main` 在分发前仍会建父目录、`Store(a.db)`（建库＋建表＋WAL），不是文件系统只读。

**未验证**：真实模型攻击未执行（对抗电池为字符串级，不能证明真实模型注入抵抗）；真实 GitHub 并发未验证。M3、M5 均为 PASS（本地），不得宣称生产验收。

### 批 6（本批）：复审与决策准备——完成（本文档及配套文档）

重跑三门禁、逐批读 diff、核对报告断言、红→绿重建、4 处变异抽查；发现 4 项 Low 级问题（见 `docs/batch6/REVIEW.md` 的 F-1–F-4），均不拦路、只报告不修。复核结论：批 1–批 4 代码与报告断言一致，未发现新的 Blocker/Major；审计原有未关闭项状态属实。

## 测试日志

复核人亲手跑（基线 `03c38a3`，lane3 工作区；工具：`~/workspace/tools/g12-venv` 的 pytest 9.2.0 / mypy 2.4.1、`~/workspace/tools/ruff-venv/bin/ruff`）：

| 命令 | 结果 |
|---|---|
| `python -m pytest -q` | **112 passed**（0.78s），exit 0 |
| `ruff check .` | All checks passed!，exit 0 |
| `python -m mypy --strict src tests` | Success: no issues found in 14 source files，exit 0 |
| `git diff --check` | 无输出，exit 0 |

各批自报门禁与复核结果一致（批 1：54 passed；批 2/3：未在报告中单列全量数字，以本轮 112 为准；批 4：112 passed；批 5：129 passed，112＋17）。

第二阶段复核（基线 `fc85e44`，lane5 工作区，2026-11-28；工具相同，全量 `mypy --strict src tests`）：

| 命令 | 结果 |
|---|---|
| `python -m pytest -q` | **129 passed**（0.69s），exit 0 |
| `ruff check .` | All checks passed!，exit 0 |
| `python -m mypy --strict src tests` | Success: no issues found in 15 source files，exit 0 |
| `git diff --check` | 无输出，exit 0 |

红→绿重建（`/tmp/verify-b4`、`/tmp/verify-b2`，`git archive` 重建父提交＋终版测试文件）：批 2 红 8 failed；批 4 红 20 failed / 6 passed——与批 4 报告“15 failed, 4 passed”不一致（数字对应测试文件未写满时的中间状态，见 REVIEW.md F-1；“失败先行”实质成立）。变异抽查 4 处（A2/B/C/D）均变红后恢复全绿，另一次误选改动点（A）未变红、原因已注明。详见 `docs/batch6/REVIEW.md`。第二阶段另做批 5 变异抽查 1 处（恢复 `_finish` 写标签 → 2 failed；备份恢复、md5 一致后 129 passed）与截断边界探针（见批 5 章节 F-7）。

测试全部为本地 FakeGitHub / REST 桩；真实删除、真实并发、schedule 实测、真实模型攻击均未验证（见未完成清单）。

## 证据矩阵

见 `docs/batch6/EVIDENCE.md`：B1–B4、M1–M7、N3、N4 每项一行（状态、修复提交 SHA、测试证据、未验证项）。要点：

- OPEN：B1（店主决定暂不处理）。
- PARTIAL：B2、B3、B4、M1、M7、N4。
- PASS（本地）：M2、M4、M6、N3、M3、M5（批 5；真实模型攻击与真实 GitHub 并发未验证）。
- 暂缓（店主令）：N1（schedule 实测）。

## PR 说明（定稿，详见 `docs/batch6/PR.md`）

- 标题建议：`G1.2: fail-closed hardening for arbiter board, plan freeze, numeric identity, fault recovery (B2/B3/B4/M1/M2/M4/M6/M7/N3/N4)`（标题是否追加 M3/M5 由调度方定，本线不擅自改标题）。
- 内容：批 1–批 6 改动——批 1–批 4（`src/ai_nexus/arbiter.py` ＋224/−40、`github_port.py` ＋53/−12、`protocol.py` ＋13/−4，测试 53→112 项）＋批 5（M3/M5，`de4b11b`：`store.py`、`runner.py`、`cli.py`，测试 112→129 项）＋批 6 复核文档与本报告定稿。
- 合并条件（未全部满足）：批 5 已落地并复核（满足）；ChatGPT 独立架构审查未进行；店主最终审批未进行；F-1 数字更正（建议，不拦路）；F-5–F-8（建议，不拦路）。
- 合并方式：由调度方按顺序合入 `g1.2` 再推送；**不得自行合并到 main**；关闭 Issue #3/#5、正式上线等须店主本人授权的事项挂起。

## 回滚方案

见 `docs/batch6/ROLLBACK.md`。要点：`g1.2` 未合并，回滚即不合并；若已合并则严格从新到旧逐批 revert（批 4→批 3 完成→批 3 部分→批 2 绿→批 2 红→批 2 部分→批 1），批 2 红/绿与批 3 两提交须成对 revert，禁止先 revert 批 3 而留批 4；全程未动生产数据，无需数据恢复；revert 到 `b2cdcf5` 时期望回到 53 passed / mypy 27 错的审计基线。

注意：`docs/batch6/ROLLBACK.md` 尚未补写批 5 的 revert 顺序（批 5 落地后新增 `de4b11b`＋合入 `90d7e47`，且在批 6 文档合入之后；从新到旧 revert 时批 5 须先于批 6 文档 revert）；ROLLBACK.md 不在本线第二阶段可改文件范围内，须调度方另派补写，合入前核对。

## 完成清单

- [x] 批 1：原第 54 项测试找回并验证；基线与跟踪文档建立；mypy 更正。
- [x] 批 2：B2 fail-closed 局部加固实现＋失败测试先行＋人工恢复流程文档。
- [x] 批 3：计划摘要冻结、数字 ID 绑定、元数据严格校验实现＋ Fake 测试。
- [x] 批 4：M1/M2/M4/M6/M7/N4 局部实现＋故障注入测试（26 个参数化案例）。
- [x] 批 6：复核（重跑三门禁、逐批读 diff、红→绿重建、4 处变异抽查）与本报告、证据矩阵、回滚方案、复核报告四份文档。
- [x] 批 5：M3 旧调度器隔离及事务、M5 提示词注入边界本地实现（`de4b11b`，合入 `90d7e47`），17 例新测试，129 passed；第二阶段复核（重跑三门禁、读 diff、核对批 5 报告断言、1 处变异抽查、截断边界探针），发现 F-5–F-8（Low，不拦路）。
- [x] 本报告定稿：批 5 章节补写、证据矩阵 M3/M5 行更新、PR.md 与 TASKS/DECISIONS/BLOCKERS 的批 5 状态更新；定稿仍明确未宣布通过。
- [x] 全程红线遵守：未操作生产 Issue/评论；未改权限、分支保护、CODEOWNERS、可见性、连接器权限；未动 Private；未做 schedule 实测；未用 Claude；Issue #3/#5 未关闭。

## 未完成清单（不得宣布通过的依据）

- [ ] B1 开放：权限全部放开为店主决定，暂不处理；实际权限未核实。
- [ ] B2 PARTIAL：独立检查点未建立；不能检测整板删除、替换或回滚；自动恢复验收阻塞。
- [ ] B3/B4 验收阻塞：旧板迁移人工核对未做；真实时间线 API、生产评论和权限未操作验证。
- [ ] M1 PARTIAL：真实并发未验证；无已验证的 CAS/ETag 条件写。
- [ ] M7 PARTIAL：真实删除未验证；哈希与板同属可编辑副本、非独立信任根。
- [ ] N4 PARTIAL：完整 rejected JSON 仍无界；65536 字符约束未在真实环境核实。
- [ ] M3、M5 未验证项：真实模型攻击未执行（对抗电池为字符串级，不能证明真实模型注入抵抗）；真实 GitHub 并发未验证。
- [ ] 复核发现 F-5–F-8（Low，不拦路）待调度方决定是否另派修复；其中 F-5（中断测试未实际注入）与 F-7（截断上限口径）建议在合入前注明或随手处理。
- [ ] schedule 实测暂缓（店主令）；Private 暂缓。
- [ ] ChatGPT 独立架构审查未进行；Claude 交叉审查未进行（额度已于 11:48 恢复，待合入完成后在 `claude-review` 分支开工）；店主最终审批未进行。
- [ ] 上线门槛（手册第 6 节）未达标：未达标只交付测试版/部分完成版——**本阶段交付物即为部分完成版**。
- [ ] 复核发现 F-1–F-4（Low，不拦路）待调度方决定是否另派修复；其中 F-1（批 4 报告红跑数字）建议在合入前更正。
