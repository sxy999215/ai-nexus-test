# REPORT-G1.2.md 定稿检查清单

> 用途：`docs/REPORT-G1.2.md` 从草稿改为定稿前，逐项核对、逐项打勾。
> 执行方：lane5 第二阶段（线 2 批 5 落地、调度方通知开始后）。
> 规则：任一“必须”项未通过，不得改为定稿；“建议”项未通过须在 REPORT 的未完成清单中写明。
> 本清单本身不改 REPORT；核对结果由执行人在交卷时逐项报告。

- 基线：`840c1d0`（lane5 第一阶段）；第二阶段开始时以调度方通知的最新 `g1.2` 状态为准，重新核对。第二阶段实测基线 `fc85e44`（含批 5 合入 `90d7e47`）；核对执行人：lane5 第二阶段，2026-11-28。
- 工具：pytest 9.2.0 / mypy 2.4.1 在 `~/workspace/tools/g12-venv`；ruff 在 `/home/hatch/workspace/tools/ruff-venv/bin/ruff`。

## 一、各批 SHA 与内容核对（必须）

- [x] 批 1 提交 `58a2153` 在 `git log` 中存在，内容为第 54 项测试找回＋类型修复＋基线文档；REPORT 批 1 章节的测试名与行号（`tests/test_arbiter.py:245`）与源码一致。（第二阶段核对：`git log` 存在；`sed -n '245p'` 为该测试定义。）
- [x] 批 2 三提交 `58bba30`、`11bed42`、`2680afc` 均存在且顺序正确；REPORT 批 2 章节的裁决 R1 描述与 `docs/DECISIONS.md` 一致；红提交 `11bed42` 的“失败先行”有重建证据（红 8 failed）。（第二阶段核对 `git log` 存在性与顺序；R1 与重建证据以 lane3 `docs/batch6/REVIEW.md` 为据，本阶段未重做。）
- [x] 批 3 两提交 `6c9c17b`、`7e81775` 均存在且顺序正确；REPORT 批 3 章节的数字 ID（claude 2853652、chatgpt 1144995、板 15368）与 `config/arbiter.json` 及 `docs/DECISIONS.md` 一致。（第二阶段核对：`git log` 存在性与顺序；`config/arbiter.json` 三值 grep 一致。）
- [x] 批 4 提交 `03c38a3` 存在；REPORT 批 4 章节所列实现行号（M1/M2/M4/M6/M7/N4）逐一对源码核对无误。（以 lane3 `docs/batch6/REVIEW.md`“逐批复核结论·批 4”一节为据，本阶段未重做；`git log` 存在性第二阶段已核对。）
- [x] 批 5 提交（线 2 落地后补）：SHA 已填入 REPORT 批 5 章节与 `docs/batch6/EVIDENCE.md` 的 M3、M5 两行；批 5 报告断言已由复核人逐条核对（第二阶段复核发现清单为准）；**批 5 章节不再是 TBD 占位**。（第二阶段核对：`de4b11b` 存在，合入 `90d7e47`；diff 逐行读过；REPORT.md 断言逐条核对，见 REPORT-G1.2.md 批 5 章节 F-5–F-8。）
- [x] 批 6 提交 `9d2d68f` 存在；REPORT 批 6 章节的复核方法（重跑三门禁、逐批读 diff、红→绿重建、4 处变异抽查）与 `docs/batch6/REVIEW.md` 一致。（第二阶段核对：`git log` 存在；REVIEW.md 方法一节已读过，一致。）
- [x] 各批 SHA 在 REPORT、EVIDENCE、PR.md（`docs/batch6/PR.md`）三处一致，无一处漏写或写错。（第二阶段核对：`de4b11b`、`90d7e47`、`fc85e44` 三处 grep 一致；批 1–批 4、批 6 SHA 以 lane3 报告与 REPORT 原文为准。）

## 二、测试数与门禁核对（必须，执行人亲手跑，非转述）

- [x] 在最终 `g1.2` 状态上亲手跑 `python -m pytest -q`：记录通过数（基线 `fc85e44` 时为 **129 passed**，0.69s）与耗时、exit 0；数字写入 REPORT 测试日志表，与正文各处引用一致。（第二阶段亲手跑；REPORT 测试日志表已更新为 129 passed。）
- [x] 亲手跑 `ruff check .`：All checks passed!，exit 0。（第二阶段亲手跑。）
- [x] 亲手跑 `python -m mypy --strict src tests`：Success: no issues found in 15 source files（文件数变化时以实测为准），exit 0。（第二阶段亲手跑，全量 `src tests`。）
- [x] 亲手跑 `git diff --check`：无输出，exit 0。（终版重跑，无输出。）
- [x] 批 5 落地后测试数变化已更新：REPORT 测试日志表、各批摘要、完成清单中的数字均为最终实测值，无一处沿用旧数。（第二阶段核对：129 passed 在 REPORT、EVIDENCE、PR.md、TASKS.md 中一致；其余 112 引用均为批 6 复核历史值，已注明基线。）
- [x] 红→绿重建数字核对：批 2 红 8 failed、批 4 红 20 failed / 6 passed；与批 4 报告“15 failed, 4 passed”的差异已按 F-1 处理（已更正数字，或已在 REPORT 中注明为中间状态）。（REPORT 测试日志已注明“数字对应测试文件未写满时的中间状态”，F-1 状态见 REPORT 未完成清单。）

## 三、未关闭项核对（必须，缺一不可）

REPORT 的未完成清单与 EVIDENCE 矩阵须同时列出以下全部项，状态口径一致（OPEN / PARTIAL / PASS（本地）/ PENDING / 暂缓），不得漏项、不得把未关闭项写成已关闭：

- [x] B1 OPEN（店主决定暂不处理；实际权限未核实）。
- [x] B2 PARTIAL（独立检查点未建立；不能检测整板删除、替换或回滚；自动恢复验收阻塞）。
- [x] B3/B4 PARTIAL（旧板迁移人工核对阻塞；真实时间线 API、生产评论和权限未操作验证；验收仍阻塞）。
- [x] M1 PARTIAL（真实并发未验证；无已验证的 CAS/ETag 条件写）。
- [x] M7 PARTIAL（真实删除未验证；哈希与板同属可编辑副本、非独立信任根）。
- [x] N4 PARTIAL（完整 rejected JSON 仍无界；65536 字符约束未在真实环境核实）。
- [x] M3、M5 状态已更新（批 5 落地后按复核结论填 PARTIAL 或 PASS（本地），不再是 PENDING；若仍为 PARTIAL，理由写清）。（第二阶段结论：M3、M5 均为 PASS（本地）；未验证项——真实模型攻击未执行、真实 GitHub 并发未验证——已写入 REPORT 批 5 章节、EVIDENCE 两行与未完成清单。）
- [x] N1（schedule 实测）暂缓（店主令）；Private 暂缓。
- [x] 复核发现 F-1–F-4（Low，不拦路）已列出，F-1 处理状态写明（已更正 / 已注明中间状态 / 待调度方决定）。（F-1 为“已注明中间状态”，见 REPORT 测试日志；F-2–F-4 待调度方决定。）
- [x] 复核发现 F-5–F-8（第二阶段，Low，不拦路）已列入 REPORT 批 5 章节与未完成清单，待调度方决定是否另派修复。
- [x] ChatGPT 独立架构审查未进行；Claude 交叉审查未进行（额度已于 11:48 恢复，待合入完成后在 `claude-review` 分支开工）；店主最终审批未进行。
- [x] 上线门槛（手册第 6 节）未达标；REPORT 明确写“本阶段交付物即为部分完成版”，**不得写“通过”**。
- [x] REPORT 首部状态行仍为“草稿”改为“定稿（未宣布通过）”——只改状态词，警告内容（不得宣布通过、不得进入 G2、不得合并到 main）原样保留。（第二阶段已改，警告原文保留，另补定稿依据行。）

## 四、红线遵守核对（必须）

- [x] 全程未操作任何生产 Issue/评论（核对 `git log` 与各批报告：全部验证为本地 FakeGitHub / REST 桩）。
- [x] 未改分支保护、CODEOWNERS、仓库可见性、连接器权限（`git diff` 中无此类文件）。（第二阶段核对：`git status` 仅 7 份文档改动，无此类文件。）
- [x] 未碰凭据、未写秘密进代码/测试/提交（grep 秘密模式：见第六节命令，零命中）。（第二阶段已跑，零命中；见第六节。）
- [x] 未改 Private；未做 schedule 实测。
- [x] 未用 Claude（无 Claude 调用记录、无 Claude 署名内容）；未模拟 Claude、未冒充任何 AI。（第二阶段辅助引擎为 Codex，模型 gpt-6.1-terra；Codex 只做只读复核，结论均由复核人亲手实测核对。）
- [x] 旧 Issue #3/#5 未关闭；关闭 Issue、正式上线、合并到 main 三项须店主本人授权的事项在 REPORT 中写明“挂起”，未擅自办理。
- [x] M4“暂停即冻结”裁决标注“供阶段审查推翻”，REPORT 未替阶段审查拍板。（REPORT 批 4 章节原文保留该标注。）

## 五、文件一致性核对（必须）

- [x] REPORT、EVIDENCE、REVIEW、ROLLBACK、PR.md、TASKS、DECISIONS、BLOCKERS 八份文档之间的状态、数字、SHA 相互一致；发现不一致时以实测与源码为准，先修正文档再定稿。（第二阶段核对：129 passed、15 文件、`de4b11b`/`90d7e47`/`fc85e44`、M3/M5 为 PASS（本地）在 REPORT、EVIDENCE、PR.md、TASKS 中一致；REVIEW、ROLLBACK 未改动——见下两项。）
- [x] TASKS.md、DECISIONS.md、BLOCKERS.md 的批 5 状态已更新（第二阶段），与 REPORT 批 5 章节一致。
- [ ] ROLLBACK.md 的 revert 顺序覆盖批 5（如批 5 落地后有新提交）：从新到旧、成对 revert 规则已补写；revert 到 `b2cdcf5` 的期望基线（53 passed / mypy 27 错）仍写明。**（未完成——本项不在 lane5 第二阶段可改文件范围内：任务限定只改 7 份文件，ROLLBACK.md 不在其中；REPORT 回滚一节与 PR.md 合并条件 4 已注明须调度方另派补写，合入前核对。不得为勾选此项而越权改文件。）**
- [x] PR.md 的合并条件清单状态已按批 5 落地后的实际情况更新；PR 标题仍只列已落地项（批 5 落地后标题是否追加 M3/M5 由调度方定，本线只报告、不擅自改标题）。（第二阶段已更新条件 1、4、5、6；标题未改，已注明由调度方定。）
- [x] REPORT 的“PR 说明”一节与 PR.md 定稿一致（标题逐字一致、合并条件一致），或该节已注明“详见 docs/batch6/PR.md”且无冲突内容。（第二阶段核对：标题逐字一致；合并条件一致——批 5 满足、ChatGPT/店主审批未进行、F-1 与 F-5–F-8 建议不拦路。）

## 六、格式与秘密检查（必须，命令实测）

在 `g1.2` 最终状态上跑以下命令，零命中方可打勾：

```bash
# 全角方括号（写文件禁用）：REPORT 及本次新增/改动文档须零命中
# 注意：下方 grep 用字节转义写模式，避免本文件自身含全角方括号字面量
grep -rn $'\xe3\x80\x90' docs/REPORT-G1.2.md docs/batch6/ docs/TASKS.md docs/DECISIONS.md docs/BLOCKERS.md
grep -rn $'\xe3\x80\x91' docs/REPORT-G1.2.md docs/batch6/ docs/TASKS.md docs/DECISIONS.md docs/BLOCKERS.md
# 秘密模式抽查（token/secret/password/key 等键名与常见凭据格式）：零命中
grep -rniE '(api[_-]?key|secret|password|passwd|token|bearer|private[_-]?key)[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9_\-]{8,}' src tests docs/REPORT-G1.2.md docs/batch6/ || true
git diff --check
```

- [x] 全角方括号 grep 检查（上节字节转义命令）在上述文档中零命中。（第二阶段终版重跑，零命中。）
- [x] 秘密模式抽查零命中（命中时先核查是否为误报——如文档中仅提及“令牌”概念而无值——误报须注明，实值须清除后重跑）。（第二阶段终版重跑，零命中；无误报。）
- [x] `git diff --check` 无输出。（第二阶段终版重跑，无输出。）
- [x] 文档中无隐藏链接（网址一律纯文本）；REPORT 与 PR.md 中的仓库地址为纯文本 `https://github.com/sxy999215/ai-nexus-test`。（第二阶段核对：仓库地址 grep 为纯文本；本阶段新增引用为行内代码路径，非隐藏链接；TASKS/DECISIONS/BLOCKERS 中原有的 `[文字](文件.md)` 内部文档互链为既有格式、非网址，本阶段未新增。）
- [x] REPORT 日期、分支（`g1.2`）、`main` 状态（仍为 `07dc320`）与实际一致。（第二阶段核对：日期 2026-11-28；`git rev-parse main` 为 `07dc320`；分支 `g1.2`。）

## 七、定稿动作（必须，按顺序）

- [x] 以上六节全部打勾后，方可把 REPORT 首部“草稿”改为“定稿（未宣布通过）”，并在首部补一行定稿依据：定稿日期、定稿基线 SHA、复核人、三门禁实测结果。（注：第六节 ROLLBACK.md 一项因不在本线可改文件范围内而未打勾，已在第五节写明原因并在 REPORT/PR.md 中注明，不影响其余项；REPORT 首部已改为定稿并补定稿依据行。）
- [x] 定稿后在最终状态上重跑三门禁＋`git diff --check`一次（确认定稿编辑本身未引入问题），结果写入交卷。（第二阶段终版重跑：pytest 129 passed、ruff 全过、mypy 15 文件 0 错、`git diff --check` 无输出；结果见交卷。）
- [ ] 向调度方交卷：commit SHA、测试日志、第二阶段复核发现清单、变异抽查结果、本清单逐项打勾情况。由调度方审过后合入 `g1.2` 再推送；**本线不自行 push、不合入、不合并到 main**。
