# 第 4 批本地报告

工作区 g1.2，起点 7e81775；未联网、未操作真实 GitHub、未提交。文件：`src/ai_nexus/arbiter.py`、`src/ai_nexus/github_port.py`、`tests/test_batch4.py`、`docs/DECISIONS.md`、`docs/BLOCKERS.md`、`docs/TASKS.md`、本报告。

实现位置（最终行号）：M1 `github_port.py:75`、`:88`、`:100`、`:194` 和 `arbiter.py:330`；M2 `github_port.py:183`；M4 `arbiter.py:220`、`:264`、`:330`；M6 `arbiter.py:88`、`:129`、`:330`、`:436`；M7 `arbiter.py:118`、`:220`、`:264`、`:330`；N4 `arbiter.py:259`、`:264`。计划 order 已在哈希去重前检查，本批补测试，无须改变原检查。

新增测试（26 个参数化案例）：`test_pause_freezes_and_resumes`、`test_write_fault_recovers`（4）、`test_open_issues_pagination`、`test_bad_order`（4）、`test_invalid_board_halts`（7）、`test_original_identity_and_edit_evidence`、`test_rejected_display_bounded_and_escaped`、`test_incremental_labels_preserve_concurrent_normal_label`、`test_rejected_limits`（4）、`test_unknown_plan_fields_ignored`、`test_main_continues_and_logs_failure`。主循环测试使用桩令首个 Issue 抛错并验证继续处理第二个及 JSON 输出；不代表真实 GitHub 行为。

失败先行：首次运行 `pytest -q tests/test_batch4.py` 得到 **15 failed, 4 passed**。失败包括暂停接受评论、post/lost-ack 异常外抛、update/labels 未注入故障、Issue 不分页、7 种损坏板未正确拒绝、缺少原始身份和拒绝展示截断。4 个 order 类型案例已通过。

反向验证：临时禁用 labels 故障、提前结束 Issue 分页、禁用暂停冻结、移除 plan_migrated 布尔校验、篡改记录的 agent、将省略数固定为零，分别运行对应 M1、M2、M4、M6、M7、N4 测试，均为 **1 failed**；之后恢复源码。M6 首次尝试移除时间戳类型检查仍被另一检查拦截（1 passed），故改为布尔校验变异并确认失败。写故障测试还覆盖 post error、lost ack、update 和 labels 重试。

最终门禁：`/tmp/g12-venv/bin/python -m pytest -q` **112 passed**；`/home/hatch/workspace/tools/ruff-venv/bin/ruff check src tests` **All checks passed!**；`/tmp/g12-venv/bin/python -m mypy --strict src tests` **Success: no issues found in 14 source files**；`git diff --check` 无输出，退出 0。

限制：真实删除及真实并发仍 BLOCKED；评论分页无原子快照；标签增量操作和板写入不具备已验证的 CAS；完整 rejected JSON 无界，不能保证不会触及评论容量；旧板身份回填不能证明此前未改，须人工核对；独立检查点未建立；schedule 实测暂缓。详见决策和阻塞记录。
