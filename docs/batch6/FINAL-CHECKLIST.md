# REPORT-G1.2.md 定稿检查清单

> 用途：`docs/REPORT-G1.2.md` 从草稿改为定稿前，逐项核对、逐项打勾。
> 执行方：lane5 第二阶段（线 2 批 5 落地、调度方通知开始后）。
> 规则：任一“必须”项未通过，不得改为定稿；“建议”项未通过须在 REPORT 的未完成清单中写明。
> 本清单本身不改 REPORT；核对结果由执行人在交卷时逐项报告。

- 基线：`840c1d0`（lane5 第一阶段）；第二阶段开始时以调度方通知的最新 `g1.2` 状态为准，重新核对。
- 工具：pytest 9.2.0 / mypy 2.4.1 在 `~/workspace/tools/g12-venv`；ruff 在 `/home/hatch/workspace/tools/ruff-venv/bin/ruff`。

## 一、各批 SHA 与内容核对（必须）

- [ ] 批 1 提交 `58a2153` 在 `git log` 中存在，内容为第 54 项测试找回＋类型修复＋基线文档；REPORT 批 1 章节的测试名与行号（`tests/test_arbiter.py:245`）与源码一致。
- [ ] 批 2 三提交 `58bba30`、`11bed42`、`2680afc` 均存在且顺序正确；REPORT 批 2 章节的裁决 R1 描述与 `docs/DECISIONS.md` 一致；红提交 `11bed42` 的“失败先行”有重建证据（红 8 failed）。
- [ ] 批 3 两提交 `6c9c17b`、`7e81775` 均存在且顺序正确；REPORT 批 3 章节的数字 ID（claude 2853652、chatgpt 1144995、板 15368）与 `config/arbiter.json` 及 `docs/DECISIONS.md` 一致。
- [ ] 批 4 提交 `03c38a3` 存在；REPORT 批 4 章节所列实现行号（M1/M2/M4/M6/M7/N4）逐一对源码核对无误。
- [ ] 批 5 提交（线 2 落地后补）：SHA 已填入 REPORT 批 5 章节与 `docs/batch6/EVIDENCE.md` 的 M3、M5 两行；批 5 报告断言已由复核人逐条核对（第二阶段复核发现清单为准）；**批 5 章节不再是 TBD 占位**。
- [ ] 批 6 提交 `9d2d68f` 存在；REPORT 批 6 章节的复核方法（重跑三门禁、逐批读 diff、红→绿重建、4 处变异抽查）与 `docs/batch6/REVIEW.md` 一致。
- [ ] 各批 SHA 在 REPORT、EVIDENCE、PR.md（`docs/batch6/PR.md`）三处一致，无一处漏写或写错。

## 二、测试数与门禁核对（必须，执行人亲手跑，非转述）

- [ ] 在最终 `g1.2` 状态上亲手跑 `python -m pytest -q`：记录通过数（基线 `840c1d0` 时为 **112 passed**）与耗时、exit 0；数字写入 REPORT 测试日志表，与正文各处引用一致。
- [ ] 亲手跑 `ruff check .`：All checks passed!，exit 0。
- [ ] 亲手跑 `python -m mypy --strict src tests`：Success: no issues found in 14 source files（文件数变化时以实测为准），exit 0。
- [ ] 亲手跑 `git diff --check`：无输出，exit 0。
- [ ] 批 5 落地后测试数变化已更新：REPORT 测试日志表、各批摘要、完成清单中的数字均为最终实测值，无一处沿用旧数。
- [ ] 红→绿重建数字核对：批 2 红 8 failed、批 4 红 20 failed / 6 passed；与批 4 报告“15 failed, 4 passed”的差异已按 F-1 处理（已更正数字，或已在 REPORT 中注明为中间状态）。

## 三、未关闭项核对（必须，缺一不可）

REPORT 的未完成清单与 EVIDENCE 矩阵须同时列出以下全部项，状态口径一致（OPEN / PARTIAL / PASS（本地）/ PENDING / 暂缓），不得漏项、不得把未关闭项写成已关闭：

- [ ] B1 OPEN（店主决定暂不处理；实际权限未核实）。
- [ ] B2 PARTIAL（独立检查点未建立；不能检测整板删除、替换或回滚；自动恢复验收阻塞）。
- [ ] B3/B4 PARTIAL（旧板迁移人工核对阻塞；真实时间线 API、生产评论和权限未操作验证；验收仍阻塞）。
- [ ] M1 PARTIAL（真实并发未验证；无已验证的 CAS/ETag 条件写）。
- [ ] M7 PARTIAL（真实删除未验证；哈希与板同属可编辑副本、非独立信任根）。
- [ ] N4 PARTIAL（完整 rejected JSON 仍无界；65536 字符约束未在真实环境核实）。
- [ ] M3、M5 状态已更新（批 5 落地后按复核结论填 PARTIAL 或 PASS（本地），不再是 PENDING；若仍为 PARTIAL，理由写清）。
- [ ] N1（schedule 实测）暂缓（店主令）；Private 暂缓。
- [ ] 复核发现 F-1–F-4（Low，不拦路）已列出，F-1 处理状态写明（已更正 / 已注明中间状态 / 待调度方决定）。
- [ ] ChatGPT 独立架构审查未进行；Claude 交叉审查因额度暂停未进行；店主最终审批未进行。
- [ ] 上线门槛（手册第 6 节）未达标；REPORT 明确写“本阶段交付物即为部分完成版”，**不得写“通过”**。
- [ ] REPORT 首部状态行仍为“草稿”改为“定稿（未宣布通过）”——只改状态词，警告内容（不得宣布通过、不得进入 G2、不得合并到 main）原样保留。

## 四、红线遵守核对（必须）

- [ ] 全程未操作任何生产 Issue/评论（核对 `git log` 与各批报告：全部验证为本地 FakeGitHub / REST 桩）。
- [ ] 未改分支保护、CODEOWNERS、仓库可见性、连接器权限（`git diff` 中无此类文件）。
- [ ] 未碰凭据、未写秘密进代码/测试/提交（grep 秘密模式：见第六节命令，零命中）。
- [ ] 未改 Private；未做 schedule 实测。
- [ ] 未用 Claude（无 Claude 调用记录、无 Claude 署名内容）；未模拟 Claude、未冒充任何 AI。
- [ ] 旧 Issue #3/#5 未关闭；关闭 Issue、正式上线、合并到 main 三项须店主本人授权的事项在 REPORT 中写明“挂起”，未擅自办理。
- [ ] M4“暂停即冻结”裁决标注“供阶段审查推翻”，REPORT 未替阶段审查拍板。

## 五、文件一致性核对（必须）

- [ ] REPORT、EVIDENCE、REVIEW、ROLLBACK、PR.md、TASKS、DECISIONS、BLOCKERS 八份文档之间的状态、数字、SHA 相互一致；发现不一致时以实测与源码为准，先修正文档再定稿。
- [ ] TASKS.md、DECISIONS.md、BLOCKERS.md 的批 5 状态已更新（第二阶段），与 REPORT 批 5 章节一致。
- [ ] ROLLBACK.md 的 revert 顺序覆盖批 5（如批 5 落地后有新提交）：从新到旧、成对 revert 规则已补写；revert 到 `b2cdcf5` 的期望基线（53 passed / mypy 27 错）仍写明。
- [ ] PR.md 的合并条件清单状态已按批 5 落地后的实际情况更新；PR 标题仍只列已落地项（批 5 落地后标题是否追加 M3/M5 由调度方定，本线只报告、不擅自改标题）。
- [ ] REPORT 的“PR 说明”一节与 PR.md 定稿一致（标题逐字一致、合并条件一致），或该节已注明“详见 docs/batch6/PR.md”且无冲突内容。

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

- [ ] 全角方括号 grep 检查（上节字节转义命令）在上述文档中零命中。
- [ ] 秘密模式抽查零命中（命中时先核查是否为误报——如文档中仅提及“令牌”概念而无值——误报须注明，实值须清除后重跑）。
- [ ] `git diff --check` 无输出。
- [ ] 文档中无隐藏链接（网址一律纯文本）；REPORT 与 PR.md 中的仓库地址为纯文本 `https://github.com/sxy999215/ai-nexus-test`。
- [ ] REPORT 日期、分支（`g1.2`）、`main` 状态（仍为 `07dc320`）与实际一致。

## 七、定稿动作（必须，按顺序）

- [ ] 以上六节全部打勾后，方可把 REPORT 首部“草稿”改为“定稿（未宣布通过）”，并在首部补一行定稿依据：定稿日期、定稿基线 SHA、复核人、三门禁实测结果。
- [ ] 定稿后在最终状态上重跑三门禁＋`git diff --check`一次（确认定稿编辑本身未引入问题），结果写入交卷。
- [ ] 向调度方交卷：commit SHA、测试日志、第二阶段复核发现清单、变异抽查结果、本清单逐项打勾情况。由调度方审过后合入 `g1.2` 再推送；**本线不自行 push、不合入、不合并到 main**。
