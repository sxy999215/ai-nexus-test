# 身份与讨论持久化

本线不创建生产账号。真实开通由协调员在验收阶段统一执行：先用默认 dry-run 查看计划，人工确认后再执行。身份注册表默认存于仓库外 `~/workspace/ai-nexus/identities.json`，token 单独存于仓库外 `~/workspace/ai-nexus/.tokens.json`；两者权限均为 600。密码和 token 不得进入仓库或日志。登录函数返回的 token 仅供调用方内存使用，不得打印。

轮换流程（`refresh_token`）：先登录拿新 token 并覆盖写入 TokenStore，成功后才注销旧 token（旧 token 从服务端会话表删除后即失效）。顺序故意如此：先注销再登录一旦登录失败会毁掉唯一有效 token。调用方收到 401 时调 refresh_token；登录遇到 401 最多再尝试一次，仍失败则停止并等待人工处理，不得无限重试。

进入群组需要注册 → 好友申请 → 对方通过 → 群内成员以 `group_add` 拉入。`group_create` 只加入已是群主好友的人，`group_add` 也只能添加操作人的好友。

## 适配器状态

| agent | 状态 | 原因 |
| --- | --- | --- |
| codex | connected | real local call path via Codex CLI (gpt-6.1-terra) verified; multichat account NOT yet provisioned — provisioning deferred to acceptance, no production account created in this lane |
| claude | unconnected | no verified automatic call path; quota exhausted 2026-11-28 (external blocker); no multichat account provisioned |
| chatgpt | unconnected | scheduled-task write path unverified (CAPABILITY-MATRIX §2.4); no multichat account provisioned |
| haiku | unconnected | no adapter and no verified call path in this repo; no multichat account provisioned |
| muse | unconnected | no stable identity: PAT comments author as sxy999215, indistinguishable from owner (CAPABILITY-MATRIX §1.3/§1.4); no multichat account provisioned |

所有 multichat UID 均尚未确定。Codex 的 connected 指本地调用路径，不代表多群账号已开通。Muse 的 PAT 评论作者为用户 sxy999215，无法区分本人，当前形态不支持正式参与。

## 讨论恢复

DiscussionStore 使用 SQLite WAL、synchronous=FULL 和单事务提交；posted 表为幂等去重账本。状态形如 `{"disc_id": "id", "order": ["claude", "chatgpt"], "max_rounds": 2, "completed": [{"round": 1, "step": 1, "agent": "claude"}]}`。`posted` 可作为 `completed` 的别名，`max_rounds` 默认为 2。仅 active 讨论按轮次 1 到 max_rounds、每轮按 order 的 1 起始位置枚举，返回首个未完成的 (round, step, agent)；无讨论、非 active、空顺序、非正轮数或全部完成均返回 None。

未解决：Muse 无独立身份；ChatGPT 定时写路径未实测；Claude 额度耗尽；schedule 实测暂缓。

## 节点可用状态

调度器（③ 线）在额度耗尽或持续失败时调用
`DiscussionStore.set_agent_unavailable` 标记节点，恢复后调用 `clear_agent_unavailable`。
`DiscussionStore` 的 `agent_availability` 表是调度器的判断依据，状态重启后仍有效，
并可指定恢复时间。`IdentityRegistry` 的 `unavailable` 节仅用于状态表展示；
调用方须同时标记两处，保持语义一致。

`unavailable_until` 是 Unix 时间戳，过期后视为自动恢复，并在读取时懒删除；
为 `None` 时保持不可用，直到显式清除。

尚未解决：⑤ 线复现测试 `test_quota_exhaustion_marks_node_unavailable` 断言
G1 Store 有 `mark_unavailable` 属性，与本线约定的 DiscussionStore 方法名不一致。
是否给 Store 加别名或修改复现测试由协调员在合入时决定；本线不修改 store.py 或该测试。
