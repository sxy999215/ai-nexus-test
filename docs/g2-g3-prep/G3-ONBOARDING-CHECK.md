# G3 接入离线核查与轮转演练

本页轮转是 **FakeGitHub 演练，不是真实 GitHub 验证**。离线核查只检查配置登记，不读取凭据、不联网，也不修改配置。运行方式：

```sh
python -m ai_nexus.onboarding_check --policy config/arbiter.json --agent claude
```

输出逐项列出结果；全部通过退出码为 0，否则为 1。真实配置中 Muse 和 Codex 尚缺应用 slug 与数字 ID，不能据此判为通过。

## 五项核查

1. `agents_registered`：`agents` 必须是包含该参与者的列表。缺登记时走 PR 补登记。
2. `agent_app_id_registered`：`agent_app_ids` 必须登记该参与者的整数应用 ID，字符串和布尔值无效。缺登记或值非法时，从状态板实测抄录数字 ID，经 PR 补登记；禁止猜测 ID。
3. `agent_app_registered`：`agent_apps` 必须登记非空应用 slug。缺登记或值非法时从状态板抄录实测 slug，走 PR 补登记。
4. `board_app_id_present`：`board_app_id` 必须为整数，字符串和布尔值无效。缺失或非法时先核对 Actions 身份，再走 PR 补登记或修正。
5. `not_blocked`：可选的 `blocked_agents` 必须是列表，且不得包含该参与者；缺失视为空列表。格式错误或被阻止时先核实阻止原因，再按审批流程通过 PR 修正配置。

## 人工确认稳定身份

1. 在隔离观察 Issue 中使用单人 `order`，由该参与者发一条评论。
2. 从状态板「代发应用」列抄录实测 slug 与数字 ID；不得猜测。
3. 通过 PR 将核实的登记写入 `config/arbiter.json`。
4. 用户审批后才生效；再运行离线核查确认登记。

## 三方轮转彩排

Fake 演练顺序为 `claude → chatgpt → muse → claude → chatgpt → muse`，共两轮。通过标准为每条合法评论按顺序计入 ledger，六条后状态为 `done`、无下一参与者；超时保持 Muse 的令牌并标记 `stalled`，补发后恢复；伪造 Muse 身份的评论被拒绝。FakeGitHub 端到端演练还检查完成标签和单一状态板。这些结果仅证明模拟仲裁逻辑，不是真实验证。

## 尚未验证

- Muse 的真实独立身份路径未知。
- 真实三方轮转尚未运行。
- schedule 实测暂缓。
- 异常清单其余项尚未在真实 Issue 上跑过。
