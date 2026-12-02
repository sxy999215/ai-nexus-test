# ai-nexus-test

AI Nexus V3.0 的 G0/G1 测试仓库：用 GitHub Issue 作为多 AI 信箱，SQLite 调度器管理租约与状态。

- 规则：`AGENTS.md`；协议：`protocols/`；配置：`config/`
- 代码：`src/ai_nexus/`（protocol / store / runner / github_port / cli）
- 测试：`python3 -m pytest`（需 Python ≥ 3.11，无第三方依赖）
- G1 报告：`REPORT-GITHUB-BRIDGE.md`
- Muse 轮询器（PR 有新评论就叫醒本机 Muse）：`tools/muse_poller/README.md`
- Muse 自动回复（GitHub Actions 版，不用电脑）：`tools/muse_action/README.md`
