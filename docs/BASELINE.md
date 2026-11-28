# G1.2 批次 1 基线与证据

日期：2026-11-28。仓库：https://github.com/sxy999215/ai-nexus-test。以下 SHA 来自本地 `git log --all`：main `07dc3205419f1faa6a096c5a1ee9b576e8346eab`，g1.2 HEAD `b2cdcf5a`。远端及实际 Issue、Actions 状态本批未联网核验；下列历史证据为 [G1.1 报告](../REPORT-G1.1.md) 的记载，不等同本批独立验证。

## 文件清单

- 规则和设计：`AGENTS.md`、`protocols/architecture.md`、`protocols/message.md`、`protocols/security.md`、`protocols/state-machine.md`。
- 仲裁：`src/ai_nexus/arbiter.py`、`src/ai_nexus/github_port.py`、`config/arbiter.json`、`.github/workflows/arbiter.yml`。
- 其他实现：`src/ai_nexus/{__init__,cli,protocol,runner,store,workflow}.py`；配置 `config/{agents,rules,workflow}.json`。
- 测试：`tests/test_arbiter.py`、`tests/test_cli.py`、`tests/test_g1.py`；构建配置 `pyproject.toml`。
- 报告和记录：`REPORT-G1.1.md`、`REPORT-GITHUB-BRIDGE.md`、`docs/G1.2-AUDIT.md`、`docs/G1.2-PLAN.md`、`reports/g1-events.md`、`reports/g1-run-log.jsonl`、`scripts/nx.sh`、`README.md`；本批新增 `docs/BASELINE.md`、`docs/TASKS.md`、`docs/DECISIONS.md`、`docs/BLOCKERS.md`。

## 本地质量门禁

| 命令 | 退出码 | 输出 |
|---|---:|---|
| `/tmp/g12-venv/bin/python -m pytest tests/ -q` | 0 | 54 passed in 0.25s |
| `/home/hatch/workspace/tools/ruff-venv/bin/ruff check .` | 0 | All checks passed! |
| `/tmp/g12-venv/bin/python -m mypy --strict src tests` | 0 | Success: no issues found in 11 source files |

修改前 pytest 为 53 passed，`mypy --strict src tests` 为 27 errors。Claude 交接包找回了原第 54 项测试 `test_board_still_lists_an_accepted_comment_after_its_metadata_is_edited_away`；本轮删除上一轮自写的同名测试，应用交接包 `test_54.patch`。交接包原测试文件 blob 为 `e7035253b2130b1bee738260031535a71f175557`；保留 mypy 类型修复后的工作区文件 blob 为 `e62ae92d855ec85c364d8e94a2bfb0d7804287cc`，两者差异为类型修复和必要的类型收窄。收集结果为 54 项，包含原测试。

更正：REPORT-G1.1 的「mypy --strict 通过」不准确；交接包说明当时只检查 src，结果为 0 错，包含 tests 为 27 错。证据：`/home/hatch/workspace/ai-nexus/g1.1-handoff/handoff-g1.1/mypy-src-only.txt` 与 `/home/hatch/workspace/ai-nexus/g1.1-handoff/handoff-g1.1/mypy-strict-src-tests.txt`。本轮保留类型修复后复测 `mypy --strict src tests` 为 0 错，见上表。

按交接包 README 的方法变异：将 `render_board` 中 `if not listed and (meta is None or meta.task_id != plan.task_id):` 临时改为 `if meta is None or meta.task_id != plan.task_id:`。运行原第 54 项测试 exit 1，输出 `1 failed in 0.06s`，断言 `| 1 | （元数据已被编辑删除） | owner | — | ✅ 计入 |` 不在状态板中；恢复原源码并逐字节核对后同一测试 exit 0，输出 `1 passed in 0.04s`。这是 Claude 交接包里的原第 54 项测试。

G2 唤醒协议以交接包的 `RUNBOOK.md` 为准：`/home/hatch/workspace/ai-nexus/g1.1-handoff/handoff-g1.1/RUNBOOK.md`。本批不执行 G2。

## 历史证据与能力

G1.1 报告列出 Issue #4 四条评论：[7237790339](https://github.com/sxy999215/ai-nexus-test/issues/4#issuecomment-7237790339)、[7237829787](https://github.com/sxy999215/ai-nexus-test/issues/4#issuecomment-7237829787)、[7237860524](https://github.com/sxy999215/ai-nexus-test/issues/4#issuecomment-7237860524)、[7237881209](https://github.com/sxy999215/ai-nexus-test/issues/4#issuecomment-7237881209)。报告记载 [Actions](https://github.com/sxy999215/ai-nexus-test/actions) 当时 16 次运行：13 成功、3 取消、0 失败；本批未观察运行。

| 能力 | 已核实范围 |
|---|---|
| 仲裁逻辑和 T5 状态板显示 | 本地 FakeGitHub 测试通过；不证明真实环境故障行为 |
| Claude、ChatGPT 的人工评论及 Actions 交接 | G1.1 历史报告记载；本批未独立核实 |
| Claude / ChatGPT / Muse 定时唤醒 | 未知，留待 G2 验证 |
| schedule 实际运行 | 暂缓实测；仅核实工作流存在配置 |
| 真实删除和并发 | 未验证 |

## 风险

B1 权限信任边界开放；B2 状态板单副本、B3 计划漂移、B4 身份绑定及 M1–M7 等问题仍见 [审计](G1.2-AUDIT.md)。权限、Private 和 schedule 实测均按店主决定暂缓；不得将本批测试通过解释为正式验收或无人值守能力已验证。
