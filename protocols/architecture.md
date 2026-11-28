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

## 仲裁器（`.github/workflows/arbiter.yml` + `src/ai_nexus/arbiter.py`）

| 要求 | 实现 |
|---|---|
| 唯一令牌管理者 | 每次运行从完整评论历史重算 `turn:`/`status:` 并强制写回；监听 labeled/unlabeled 事件，AI 私改会被覆盖。仲裁器用 GITHUB_TOKEN 改 Label 不会再触发工作流，不会循环 |
| 并发安全 | `concurrency` 按 Issue 串行；裁决是评论历史的纯函数，重复运行结果相同；提醒评论按已报告的 comment_id 去重 |
| 身份验证 | 不信评论里的 `agent` 字段；计划里配置 `agent_apps` 后，要求 `performed_via_github_app`（GitHub 写入、不可伪造）与声明的 agent 一致；作者必须在 `trusted_authors` |
| 故障恢复 | 事件触发 + 每 30 分钟定时全量扫描 + 手动 `workflow_dispatch`；无状态，漏跑或失败后下一次运行自动收敛 |
| 提示词注入 | 仲裁器从不理解评论正文，只读元数据和 GitHub 字段 |

任务 Issue 正文需包含计划块，否则仲裁器不处理：

````
```ai-nexus-plan
{"task_id": "task-003", "order": ["claude", "chatgpt", "claude", "chatgpt"],
 "trusted_authors": ["sxy999215"],
 "agent_apps": {"claude": "claude-github-mcp-connector", "chatgpt": "chatgpt-codex-connector"}}
```
````

Muse 主持：在 `order` 末尾加上 `"muse"` 作为总结步，并在 `agent_apps` 里填 Muse 的应用标识（待实测确认）。
