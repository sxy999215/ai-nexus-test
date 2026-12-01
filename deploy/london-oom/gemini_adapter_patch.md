# gemini_adapter.py 改动说明（照着改）

伦敦上的 `/root/g3-london/src/ai_nexus/gemini_adapter.py` 不在 GitHub 上，这份说明是按调查报告里描述的结构写的：

- 用 `nohup bash -c '... agy ... > result 2>&1; echo EXIT:$? >> result' &` 脱离启动；
- 之后轮询 result 文件里的 `EXIT:` 标记；
- 超时分支只有 `self._mark_unavailable("timeout"); return None`，没有任何 kill。

如果真实文件和这里描述的不一样，按「意图」改：**启动换成 `ScopedRunner.start`，等待换成 `ScopedRunner.wait`，无论成功、失败、超时、异常，最后都 `ScopedRunner.stop`。**

---

## 改动 1：import

在文件顶部 import 区加一行：

```python
from ai_nexus.scoped_run import ScopedRunner
```

## 改动 2：`__init__` 里建 runner，并清一次残留

在 `__init__` 末尾加：

```python
        # 每次 agy 调用关进 agy-<id>.scope：内存上限 1200M、不许用 swap，
        # 超时整组杀（含 Gradle / Kotlin 守护进程）。
        self._runner = ScopedRunner(
            prefix="agy-",
            memory_max=os.environ.get("AI_NEXUS_AGY_MEMORY_MAX", "1200M"),
        )
        # 上一轮调度器留下的残留（比如这次事故里活了 3 小时的 agy）一律清掉。
        # 用「两倍超时」做年龄门槛，同时跑两个调度器也不会误杀对方正在跑的活。
        self._stale_age_s = 2 * 180  # 和 scheduler.MODEL_TIMEOUT_S 保持一致
        self._runner.cleanup_stale(max_age_s=self._stale_age_s)
```

## 改动 3：启动处

**找到**这一段（形状大致如此，可能是 `subprocess.Popen(..., shell=True)` 或 `os.system(...)`）：

```python
cmd = f"nohup bash -c '{agy_cmd} > {result_path} 2>&1; echo EXIT:$? >> {result_path}' &"
subprocess.Popen(cmd, shell=True, ...)   # 或 os.system(cmd)
```

**换成：**

```python
self._runner.cleanup_stale(max_age_s=self._stale_age_s)
job = self._runner.start(agy_argv, result_path, cwd=workdir)
```

其中 `agy_argv` 是 agy 命令的**列表形式**（例如 `[agy_path, "--prompt-file", prompt_path, ...]`）。
如果原代码只有一个拼好的 shell 字符串 `agy_cmd`，最省事的写法是：

```python
job = self._runner.start(["bash", "-c", agy_cmd], result_path, cwd=workdir)
```

不要再加 `nohup` 和 `&`：`start()` 本身就在后台跑，并且照旧在 result 文件末尾追加 `EXIT:<退出码>`。

## 改动 4：等待 + 超时分支（关键）

**找到**轮询 result 文件、等 `EXIT:` 的循环，以及它后面的超时分支：

```python
while time.time() - t0 < timeout_s:
    ... 读 result，找 EXIT: ...
    time.sleep(...)
else:
    self._mark_unavailable("timeout")
    return None
```

**整段换成：**

```python
try:
    code = self._runner.wait(job, timeout_s=timeout_s, poll_s=2.0)
    if code is None:
        # 超时：先杀整个 scope（agy + Gradle + Kotlin），再标记不可用
        self._runner.stop(job)
        self._mark_unavailable("timeout")
        return None
    with open(result_path, encoding="utf-8", errors="replace") as fh:
        output = fh.read()
    # ……下面保持原来的解析逻辑：去掉最后的 EXIT 行、判断 code != 0、quota 等……
finally:
    # 正常结束也要 stop：否则空闲的 Gradle 守护进程会在 scope 里一直占着内存
    self._runner.stop(job)
```

说明：

- `wait()` 用 `time.monotonic()` 计时，从 `start()` 那一刻起算，改系统时间不影响。
- `stop()` 可以重复调用，超时分支里调一次、`finally` 里再调一次没有副作用。
- 退出码 137 一般表示 scope 内存超了 1200M、内核在 scope 内部杀了进程。原来的「非零退出 → `_mark_unavailable(f"exit:{code}")`」逻辑照用即可，机器其他部分不受影响。

## 改动 5（可选）：scheduler.py

不需要改。`MODEL_TIMEOUT_S = 180` 保持原样；adapter 的 `_stale_age_s` 跟它保持两倍关系即可。

---

## 改完自查

```bash
cd /root/g3-london
grep -n "nohup" src/ai_nexus/gemini_adapter.py      # 应该没有输出
grep -n "_runner.stop" src/ai_nexus/gemini_adapter.py # 至少两处：超时分支 + finally
PYTHONPATH=src python3 -c "import ai_nexus.gemini_adapter"  # 能导入
```
