# 第 5 批报告：M3、M5

状态：本地实现，待调度方审查；未提交。

改动文件：`src/ai_nexus/store.py`、`runner.py`、`cli.py`；`tests/test_batch5.py`（第 1 阶段新增）、`test_g1.py`、`test_cli.py`；`docs/DECISIONS.md`、`TASKS.md`、`BLOCKERS.md`、`batch5/REPORT.md`。

M3：`store.py` 的 `_guarded`、`recover_published`、`mark_published` 将消息写入与租约检查放在同一事务，`handoff` 原子完成步骤与任务；`runner.py` 的 `_require_legacy_enabled`、`run_step`、`tick` 默认禁用旧调度器，`_finish` 不写受管标签；`cli.py` 的 `main` 对七个命令复用开关且不输出标签。仲裁器是唯一受管标签写入者，开关、事务与单一写入者各解决不同风险。

M5：`runner.py` 的 `build_context` 固定指令区和裸数据标签、来源标题、大小写不敏感界定符转义及 4000/8000 字符上限；第一轮不含评论。数据隔离是结构性措施，不代表已证明模型安全。

失败先行：第 1 阶段 16 failed、1 passed，完整输出在 `/tmp/batch5-pytest-output.txt`。未修改 `tests/test_batch5.py` 的断言。

变异检查（每项均恢复代码并重跑）：

| 变异 | 测试 | 变异后 | 恢复后 |
|---|---|---|---|
| 恢复发布的 INSERT 移出事务 | `test_expired_lease_recover_published_writes_nothing` | 1 failed | 1 passed |
| `_finish` 写受管标签 | `test_runner_never_writes_managed_labels`、`test_only_arbiter_writes_managed_labels` | 2 failed | 2 passed |
| 移除闭合标签转义 | `test_build_context_delimiter_breakout_fails` | 1 failed | 1 passed |
| 放大截断上限 | `test_build_context_minimizes_and_truncates` | 1 failed | 1 passed |

旧测试改动，单列供调度方裁决：`test_g1.py` 的 env 夹具显式启用旧路径，两个标签断言改为不写标签并验证 `desired_labels` 纯函数；`test_cli.py` 显式启用，最终输出断言去掉 labels。其余断言保留。

门禁：全量 pytest 129 passed；ruff check src tests 通过（0 错误）；mypy --strict src tests 通过（15 个源文件，0 错误）；git diff --check 通过，状态见收尾记录。

未解决：真实模型攻击未执行，结构化字符串测试不能证明真实模型注入抵抗；真实 GitHub 并发未验证。G2/G3 的信任边界见 `docs/DECISIONS.md`。
