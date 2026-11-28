# 第 6 批复核报告（复审与决策准备）

复核范围：G1.2 批 1–批 4（基线 `03c38a3`）。复核是重新验证，不是重做；只报告、不修代码。
复核人：Muse（调度方，lane3）。日期：2026-11-28。工作区：`/tmp/ai-nexus-g12-lane3`，分支 `lane3`。

## 方法

1. 重跑三门禁（亲手跑，非转述）：pytest、ruff、`mypy --strict`，见下表。
2. 逐批读 diff：批 1 `58a2153`；批 2 `58bba30`、`11bed42`、`2680afc`；批 3 `6c9c17b`、`7e81775`；批 4 `03c38a3`。
3. 核对各批报告断言：`docs/BASELINE.md`、`docs/batch4/REPORT.md`、`docs/TASKS.md`、`docs/DECISIONS.md`、`docs/BLOCKERS.md`，以及源码行号。
4. 红→绿重建：在 `/tmp/verify-b4`、`/tmp/verify-b2` 用 `git archive` 重建父提交状态，把终版测试文件叠加上去重跑，验证“先红后绿”是否可复现。
5. 变异抽查：4 处核心实现改动后确认对应测试变红，恢复后全绿（见“变异抽查”一节）。
6. 未联网、未操作真实 GitHub、未动生产 Issue/评论；全部验证用 FakeGitHub 或 REST 桩。

## 三门禁（复核人亲手跑，基线 03c38a3）

| 命令 | 结果 |
|---|---|
| `/home/hatch/workspace/tools/g12-venv/bin/python -m pytest -q` | **112 passed**（0.78s），exit 0 |
| `/home/hatch/workspace/tools/ruff-venv/bin/ruff check .` | All checks passed!，exit 0 |
| `/home/hatch/workspace/tools/g12-venv/bin/python -m mypy --strict src tests` | Success: no issues found in 14 source files，exit 0 |
| `git diff --check` | 无输出，exit 0 |

测试收集数：112（`test_g1` 21、`test_cli` 1、`test_arbiter` 40、`test_batch3_regression` 4、`test_batch3_completion` 20、`test_batch4` 26——以上为收集数，含参数化展开；`grep -c "def test"` 仅计函数定义，不等同收集数）。

## 逐批复核结论

### 批 1（`58a2153`）——找回原第 54 项测试、类型修复、基线文档：通过

- 原第 54 项测试 `test_board_still_lists_an_accepted_comment_after_its_metadata_is_edited_away` 存在于 `tests/test_arbiter.py:245`，通过。
- `docs/BASELINE.md` 的基线数据与本轮复测一致（53→54 的收集数变化有交接包补丁为据；本轮在 112 的总盘子下复核，未逐字节重算交接包 blob——blob 值见 BASELINE.md 原文）。
- 变异 A2 复现了 BASELINE.md 的变异思路并变红（见下）。

### 批 2（`58bba30`、`11bed42`、`2680afc`）——B2 fail-closed 加固：通过（PARTIAL 状态属实）

- 红提交 `11bed42` 的 4 个新测试在父提交 `58bba30` 代码上重跑：**8 failed, 0 passed**（参数化展开后），红态属实。
- 绿提交 `2680afc` 实现与报告一致：板缺失＋受管标签＋重算台账非空时停机（`src/ai_nexus/arbiter.py:372`，即裁决 R1）、台账完整性校验与重放比对（`:374–397`）、正文 SHA-256（`arbitrate` 内 `hashes`）、确定性排序（`run_issue` 内按 comment ID 排序）。
- `docs/RECOVERY.md` 的人工恢复流程与 `docs/DECISIONS.md` 的 B2 提议一致；独立检查点未建立，B2 仍为 PARTIAL——报告未夸大。

### 批 3（`6c9c17b`、`7e81775`）——B3 计划冻结、B4 数字 ID、N3 元数据校验：通过（验收仍阻塞，属实）

- 计划摘要冻结：`Plan.digest()`（`src/ai_nexus/arbiter.py:77`）为规范 JSON SHA-256；板存 `plan_hash`/`plan_version`，不一致停机（`:359–362`）；`test_board_contains_plan_digest`、`test_plan_drift_halts_without_writes` 通过。
- 数字 ID 绑定：`config/arbiter.json` 中 claude 2853652、chatgpt 1144995、`board_app_id` 15368，与 DECISIONS.md 记载的 Issue #4 时间线实测值一致；`_reject_reason`（`:191`）按 `agent_app_ids` 校验 `app_id`，未登记一律拒绝；`test_unregistered_app_is_rejected`、`test_app_must_match_claimed_agent` 通过。`agent_apps` 仍保留 slug 映射，但代码已不以 slug 作为身份依据。
- 严格解析：`parse_meta` 用 `_META_RE.match` 锚定开头（`src/ai_nexus/protocol.py`）、`unique_object` 拒重复键、bool 用 `type(...) is not int` 拒掉；`test_bool_protocol_rejected`、`test_duplicate_json_key_rejected`、`test_metadata_must_start_comment` 通过。
- 旧板迁移只补录当前摘要并在板上明示“不能证明此前未改，须人工核对”——人工核对仍阻塞，报告未宣称已验收。

### 批 4（`03c38a3`）——M1、M2、M4、M6、M7、N4：通过（M1/M7/N4 的 PARTIAL 属实）

- 报告所列实现行号逐一核对无误：M1 `src/ai_nexus/github_port.py:75`、`:88`、`:100`、`:194` 与 `arbiter.py:330`；M2 `github_port.py:183`；M4 `arbiter.py:220`、`:264`、`:330`；M6 `arbiter.py:88`、`:129`、`:330`、`:436`；M7 `arbiter.py:118`（Board 定义，含 `hashes`/`identities` 字段）、`:220`、`:264`、`:330`；N4 `arbiter.py:259`（`_md` 转义）、`:264`。
- 26 个参数化案例全部通过；`test_write_fault_recovers` 覆盖 post / lost_ack / update / labels 四种故障；`test_open_issues_pagination` 覆盖 250 项含 PR 过滤；`test_invalid_board_halts` 覆盖 7 种损坏板。
- M4“暂停即冻结”裁决（DECISIONS.md）已实现；该裁决本身标注“供阶段审查推翻”，复核不替阶段审查拍板。
- M1/M7/N4 标 PARTIAL 的理由（真实并发未验证、真实删除未验证、完整 rejected JSON 无界）在代码中得到印证：`render_board` 的板内 state 仍含全部 `rejected` 记录，仅展示截断为最新 20 条。

## 红→绿重建（复核人实测）

| 重建 | 方法 | 结果 |
|---|---|---|
| 批 4 红 | `/tmp/verify-b4`：`git archive 7e81775`＋终版 `tests/test_batch4.py` | **20 failed, 6 passed**（26 个收集项） |
| 批 2 红 | `/tmp/verify-b2`：`git archive 58bba30`＋`11bed42` 版 `tests/test_arbiter.py`，只跑 4 个新 B2 测试 | **8 failed**（参数化展开后） |

注意：批 4 的重建结果与 `docs/batch4/REPORT.md` 所写“15 failed, 4 passed”不一致（见发现 F-1）。“失败先行”的实质成立，但报告数字描述的是测试文件未写满 19 项时的中间状态，无法从终版提交复现。

## 变异抽查（复核人亲手改源码、跑测试、恢复；每次恢复后 `git status` 干净）

| 编号 | 改动 | 目标测试 | 结果 | 结论 |
|---|---|---|---|---|
| A | 初次尝试：`render_board` 去掉 `meta is None or` 子句（`arbiter.py:285`） | 第 54 项测试 | **仍绿（1 passed）** | 改错了位置：该子句只对未列入行（unlisted）评论起作用，已计入行走另一分支；见备注 N-1 |
| A2 | 正确复现 BASELINE 思路：`render_board` 去掉 `not listed and` 限定 | 第 54 项测试 | **变红（1 failed）** | 第 54 项测试确实守卫“已计入评论元数据被删仍列出” |
| B | `_reject_reason` 身份校验改为 `if False:`（`arbiter.py:198`） | `tests/test_batch3_completion.py`＋`tests/test_arbiter.py` | **2 failed**（含 `test_app_must_match_claimed_agent`） | B4 数字 ID 校验真实生效 |
| C | `arbitrate` 暂停早返改为 `if False:`（`arbiter.py:226`） | `test_pause_freezes_and_resumes` | **变红（1 failed）** | M4 冻结真实生效 |
| D | `run_issue` 完整性停机改为 `if False:`（`arbiter.py:387`） | B2 完整性测试 6 项 | **4 failed, 2 passed** | 4 种完整性故障（missing/edited/metadata/board_edit）由该停机守卫；另 2 项由其他防线守卫（见备注 N-2） |

每次变异后均用 `git checkout -- src/ai_nexus/arbiter.py` 恢复；最终 `git status` 干净，三门禁重跑全绿。

备注 N-1：变异 A 的“未变红”不是测试无效，而是改动点选错——该测试的守卫对象是 `not listed and` 这一限定条件，A2 已证实。
备注 N-2：变异 D 中仍绿的 2 项是 `test_integrity_fault...[duplicate]`（冲突重复 ID 在更早的唯一性检查 `arbiter.py:347` 处停机）与 `test_deleted_board_with_managed_labels_halts`（板缺失停机在 `arbiter.py:372`，即裁决 R1），属于纵深防线，不是缺口。

## 复核发现清单

| 编号 | 文件＋行号 | 严重程度 | 是否拦路 | 内容 |
|---|---|---|---|---|
| F-1 | `docs/batch4/REPORT.md`（“失败先行”一节） | Low（文档准确性） | 否 | “15 failed, 4 passed”与终版测试文件在父提交上的重跑结果（20 failed, 6 passed）不一致；数字对应测试文件未写满时的中间状态，终版提交无法复现。建议更正数字或注明为中间状态。 |
| F-2 | `src/ai_nexus/arbiter.py:248` | Low（死代码） | 否 | `arbitrate` 末尾的 `if stopped:` 检查不可达——函数开头 `:226` 已对 `stopped` 早返。批 4 加早返时旧检查未删。无行为影响，建议随手清理，不必单独立批。 |
| F-3 | `src/ai_nexus/arbiter.py:93`（`parse_plan`） | Low（边界） | 否 | 用 `issue_body.count('```ai-nexus-plan')` 计数判定多计划块；第二个 opener 若出现在引用块内会误判为多计划块。极端边界，未见真实触发，建议后续加固时顺手处理。 |
| F-4 | `src/ai_nexus/arbiter.py:63–70`（`Policy.load`） | Low（健壮性） | 否 | `d["board_app_id"]` 未设默认值，配置缺该键时抛 KeyError（非 PlanError/友好报错）。当前配置含该键，无现实影响。 |

未发现新的 Blocker 或 Major 问题。审计原有的未关闭项（B1 开放、B2 PARTIAL、M1/M7/N4 PARTIAL、旧板迁移人工核对阻塞、真实删除/并发未验证、schedule 实测暂缓）状态属实，复核未将其改判为已关闭。

## 结论

- 批 1–批 4 的代码改动与各自报告的断言一致，三门禁全绿，关键测试经变异抽查证实有效。
- 复核发现 4 项 Low 级问题（1 项文档数字、3 项代码边界/死代码/健壮性），均不拦路，不修代码（按本批规则，修复由调度方另派）。
- **不宣布通过**：B1 开放、B2 PARTIAL、批 5（M3/M5）未落地、ChatGPT 独立架构审查与店主最终审批未进行，G1.2 仍为部分完成。详见 `docs/REPORT-G1.2.md`（草稿）。
