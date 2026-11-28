# G2 Codex 适配器（① 线）

分支：`g2-lane1-codex-adapter`。文件：`src/ai_nexus/codex_adapter.py`，
测试：`tests/test_codex_adapter.py`。

## 接口

```python
from ai_nexus.codex_adapter import CodexAdapter

adapter = CodexAdapter()  # CLI 默认 ~/workspace/tools/codex-0.171.0/codex
adapter.identity()        # -> "codex"
adapter.is_available()    # -> bool
adapter.generate(context, task, *, timeout_s=300)  # -> str | None
adapter.unavailable_reason  # -> str | None
adapter.reset_availability()
```

- `cli_path` 构造参数优先于环境变量 `AI_NEXUS_CODEX_CLI`，再优先于默认路径
  （测试用 stub 时走环境变量覆盖）。
- `workdir` 传给 `codex exec -C`，默认当前工作目录；模型固定
  `gpt-6.1-terra`，沙箱 `-s workspace-write`，`--skip-git-repo-check`，
  prompt 作位置参数，stdin 用 `DEVNULL`。
- `generate` 的 prompt 只含三部分：一段简短中文系统指令（围绕用户问题
  讨论、审查别人的观点、纠正错误、给出结论）、`task`、调用方传入的
  `context`。适配器绝不自己读群全量历史。

## 失败语义（绝不编造回复）

| 失败 | 返回值 | `unavailable_reason` |
|---|---|---|
| 超时（`timeout_s`，默认 300） | `None` | `timeout` |
| CLI 非零退出 | `None` | `exit:<code>` |
| 退出码 0 但输出为空 | `None` | `empty-output` |
| CLI 不存在 / 启动失败 | `None` | `cli-missing` / `cli-error` |
| stderr 含 quota / rate limit / 额度类字样 | `None` | `quota` |

任何一次失败都把适配器置为不可用；不可用时 `generate` 直接返回
`None`，不再调 CLI。调度器应把 `None` 当作“本轮 Codex 弃权”，
跳过该 Agent、不阻塞其他 Agent。`reset_availability()` 由人工
在原因排除后调用，恢复可用。

## 额度处理

- 不做重试、不排队等待。触发额度字样只记原因 `quota`、标记不可用，
  不阻塞别人，不伪造回复。
- 额度触发阈值与恢复方式**未实测**（见下节），须后续在真实额度耗尽
  时再记录；不得把本次单次成功写成“额度无上限”。

## 真实 CLI 验证（2026-11-28，实测原样记录）

调用：`CodexAdapter().generate([], "请只回复 OK，不要输出其他任何内容。", timeout_s=280)`，
CLI 为默认路径，模型 `gpt-6.1-terra`。

```
available-before: True reason: None
OUTPUT-REPR: 'OK'
available-after: True reason: None
```

耗时约 10.4 秒。结论：单次最小调用跑通；未触发额度，未测到额度
阈值。能力矩阵 §1.7 的 Codex 一格仍标“未知（单次调用成功，未触发
额度；触发阈值与恢复方式未测）”，待额度实测后再改。

## 红线遵守

- 不改 `adapters.py`，不 import 其他 G2 线的文件，不碰 `/root/multichat`
  与 MD3 文件；无凭证、token、密码进文件、日志或提交。
- 本页不宣称通过任何第三方审查。
