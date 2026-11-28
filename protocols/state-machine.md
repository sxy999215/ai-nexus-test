# 状态机（SQLite 为唯一权威）

任务：`RUNNING → COMPLETED`，可人工 `PAUSED` / `CANCELLED` / `FAILED`。

步骤：
```
PENDING → CLAIMED → RUNNING → RESULT_SAVED → PUBLISHED → HANDOFF
                       │ 租约过期
                       ▼
                    UNKNOWN ──(GitHub 上找到同 msg_id 可信评论)──→ PUBLISHED
                       │ 找不到
                       └──→ 等人工：retry → PENDING / skip → CANCELLED
```

规则：
- 认领在 `BEGIN IMMEDIATE` 事务里完成；同一步骤同时只有一个有效租约。
- 所有写操作都带 `lease_id` 和未过期条件；过期或被替换的租约写入被拒绝（StaleLease）并记入 events。
- 每次唤醒先按 msg_id 查 GitHub：已有评论 → 直接恢复交接，**不调用模型**。
- RESULT_SAVED 后发评论失败 → 下次唤醒重发已保存结果，**不调用模型**。
- RUNNING 中掉线 → UNKNOWN，系统不自行重调模型，等人工决定。
- 不宣称跨系统 Exactly Once；保证的是「不重复调用模型、不重复发同一 msg_id 评论」在上述场景下成立。
