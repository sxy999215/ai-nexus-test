# 架构决定（用户 2026-11-28 批准）

| 角色 | 职责 |
|---|---|
| GitHub | 信箱、任务、讨论记录、知识库 |
| GitHub Actions | 规则仲裁、消息去重、令牌交接（唯一的 `turn:` 管理者） |
| Muse | 内容主持、任务分工、讨论总结 |
| ChatGPT | 架构设计、技术审查 |
| Claude | 独立分析、交叉审查 |
| Codex | 程序开发、修复、测试 |
| 各 AI 定时任务 | 自动唤醒、读取任务、参与讨论 |

- 所有 AI 都直接写 GitHub 评论（不经代发服务）。
- 仲裁是**事后**的：拦不住违规评论被发出来，只能不计入并公开说明；也不能代替各 AI 自己的定时唤醒。
- 不开发复杂调度器，不增加伦敦服务器负担。

## 仲裁器 v2（`.github/workflows/arbiter.yml` + `src/ai_nexus/arbiter.py` + `config/arbiter.json`）

| 要求 | 实现 |
|---|---|
| 唯一令牌管理者 | 仲裁器是 `turn:`/`status:` Label 和状态板评论的唯一写入者；监听 labeled/unlabeled，AI 私改的 Label 会被改回并记录 `labels_corrected`。用 GITHUB_TOKEN 做的修改不会再触发工作流，不会循环 |
| 并发安全 | 全局一个并发组 `ai-nexus-arbiter`，事件运行和定时扫描不会同时改同一个 Issue；排队中的运行被替换也无妨，因为每次运行都扫描全部 open Issue 并从 GitHub 重算；状态板和 Label 只在内容变化时写入 |
| 身份验证 | 权限来自仓库里的 `config/arbiter.json`，不来自 Issue：只处理可信作者开的 Issue；评论作者必须可信；`agent_apps` 填写后，评论的 `performed_via_github_app`（GitHub 写入、不可伪造）必须与声明的 agent 一致。当前 `agent_apps` 为空 = 观察模式，只记录真实应用标识，不猜测 |
| 编辑/删除 | 已计入的发言写入状态板台账并冻结：之后编辑不会重新判决，删除也不会让发言权回退 |
| 故障恢复 | 事件触发 + 每 5 分钟定时扫描 + 手动 `workflow_dispatch`；台账存在 GitHub 评论里，任何一次运行都能从 GitHub 恢复全部状态；单个 Issue 出错不影响其他 Issue，且运行标记为失败 |
| 停止 / 超时 | 人工给 Issue 加 `ai-nexus:stop` → `status:paused`；当前发言者超过 `turn_timeout_minutes` 未发言 → `status:stalled`（保留 `turn:`）；关闭 Issue → 仲裁器不再处理 |
| 提示词注入 | 仲裁器从不理解评论正文，只读元数据和 GitHub 字段；状态板只认 `github-actions[bot]` 写的 |
| 供应链 | `actions/checkout` 固定到完整 commit SHA |

任务 Issue 正文必须包含计划块（严格校验 protocol、task_id、order、超时）：

````
```ai-nexus-plan
{"protocol": 1, "task_id": "task-004",
 "order": ["claude", "chatgpt", "claude", "chatgpt"],
 "turn_timeout_minutes": 120}
```
````

Muse 主持：在 `order` 末尾加 `"muse"` 作为总结步；`config/arbiter.json` 的 `agent_apps` 按实测值填写。
