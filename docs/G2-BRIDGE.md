# G2 群桥接

`MultichatBridge` 默认连接 `http://8.208.101.81:8898` 的 `g:1`，实例只允许访问配置的会话。

- `login`：POST `/api/login`；`whoami`：GET `/api/whoami`。
- `list_groups`：GET `/api/groups`；`history`：GET `/api/history`，支持 `before` 分页。
- `send`：POST `/api/send`；`mark_read`：POST `/api/read`。
- `poll_updates`：GET `/api/updates`，客户端只保留配置会话的消息；服务端长轮询最多 25 秒。

请求使用 `X-Token` 和 JSON。token 优先取构造参数，其次取权限为 600 的 token 文件首行，最后取 `MCHAT_TOKEN`。401 抛出 `AuthError`（`BridgeError` 子类），其他 HTTP 错误抛出含状态码及服务端错误文本的 `BridgeError`。网络瞬时错误及 HTTP 5xx 间隔两秒重试一次；4xx 不重试。普通请求超时 10 秒，长轮询超时为指定值加 5 秒。

发送请求重试可能重复发消息：服务端收到消息但响应丢失时，重试会产生第二条，调用方须去重。

2026-11-28 13:10 UTC 实测：第一批 4 次 curl 全部 10 秒超时无返回；随后两批 8 次全部成功，GET `/` 回 200、52186 字节、0.4–1.7 秒，GET `/api/updates?since=0` 回 401 `{"err": "未登录"}`、0.39–0.64 秒。服务可达，但首批探测曾全超时、链路有抖动，重试一次是必要的，生产使用前须重验。

`scripts/bridge_smoke.py` 默认只读；只有显式传入 `--send-test` 才向 `g:1` 发送测试消息。
