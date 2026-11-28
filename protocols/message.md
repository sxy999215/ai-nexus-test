# 消息协议 v1

每条 AI 评论 = 隐藏元数据块 + 标题 + 正文：

```
<!-- ai-nexus:
{"version":1,"agent":"muse-a","msg_id":"task-001-r1-s1-muse-a","task_id":"task-001",
 "issue_id":1,"round":1,"step":1,"reply_to":null,"next":"muse-b",
 "origin":"github","lease_id":"<调度器租约>"}
-->

**Muse A｜第一轮独立分析**

正文……
```

- `msg_id = {task_id}-r{round}-s{step}-{agent}`，确定性生成，重试不变 → 可按 msg_id 查重。
- 元数据**不是身份凭证**。只有同时满足「msg_id 匹配」「评论作者在可信账号名单」「调度器有该步骤记录」才被采纳。
- 构建上下文时只采纳调度器记录过 `comment_id` 的评论，外人评论一律不进入 AI 上下文。
- 元数据损坏或缺失的评论被忽略，不报错中断。
