# 安全

- 凭证只放环境变量 `AI_NEXUS_GITHUB_TOKEN`（或各平台官方授权），绝不进 Git；`.gitignore` 已排除 `state/`、`*.db`、`.env`。
- 可信作者名单在 `config/agents.json`；不在名单里的评论不参与恢复、不进入上下文。
- 本测试仓库当前为 **Public**（用户选择），与 V3.0 第十一条「必须 Private」不符：只放测试内容。
- AI 输出视为不可信输入，不自动执行其中的命令。
