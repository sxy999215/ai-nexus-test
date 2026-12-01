# 伦敦服务器防内存爆满：部署说明

对应事故：2026-12-01 Gemini（agy）拉起的 Gradle 构建 + 超时不杀进程，把 3.4 GB 的机器拖死。

这次补丁做三件事：

1. **每次 agy 调用关进一个 systemd scope**（`agy-<id>.scope`），内存上限 1200M、禁止用 swap。Gradle 守护进程怎么脱离进程组都逃不出这个 cgroup。
2. **超时整组杀**：`systemctl stop`，不行再 `systemctl kill --signal=SIGKILL`。正常结束也杀，免得空闲的 Gradle 守护进程赖着。
3. **启动时和每次派活前清残留**：超过两倍超时还活着的 `agy-*` scope 一律停掉。

文件：

| 文件 | 作用 |
|---|---|
| `src/ai_nexus/scoped_run.py` | 新模块，只用标准库 |
| `tests/test_scoped_run.py` | 测试，用假的 systemd-run/systemctl，不碰真系统，可以放心在服务器上跑 |
| `deploy/london-oom/gemini_adapter_patch.md` | gemini_adapter.py 要改哪几段、换成什么 |

以下命令都以 root 在伦敦服务器上执行。

---

## 第 0 步：确认环境（只读）

```bash
stat -fc %T /sys/fs/cgroup          # 应输出 cgroup2fs（Ubuntu 24.04 默认）
which systemd-run systemctl         # 两个都要有
python3 --version                   # >= 3.11
```

试一次真 scope（1 秒就结束，无副作用）：

```bash
systemd-run --scope --quiet --collect --unit=agy-smoketest \
  -p MemoryMax=100M -p MemorySwapMax=0 -- bash -c 'echo ok'
systemctl list-units --all 'agy-*'   # 应为空（scope 已自动回收）
```

## 第 1 步：放模块

```bash
cd /root/g3-london
cp src/ai_nexus/gemini_adapter.py src/ai_nexus/gemini_adapter.py.bak-20261201   # 备份，回滚用

# 从 GitHub 分支取两个文件（任选一种）
BR=claude/project-thread-jo2quy
RAW=https://raw.githubusercontent.com/sxy999215/ai-nexus-test/$BR
curl -fsSL $RAW/src/ai_nexus/scoped_run.py   -o src/ai_nexus/scoped_run.py
curl -fsSL $RAW/tests/test_scoped_run.py     -o tests/test_scoped_run.py

python3 -m pytest tests/test_scoped_run.py -q   # 应 9 passed
```

## 第 2 步：改 adapter

照 `deploy/london-oom/gemini_adapter_patch.md` 改 `src/ai_nexus/gemini_adapter.py`，要点：

- 启动：`nohup bash -c ... &` → `self._runner.start(argv, result_path, cwd=...)`
- 等待：自写的轮询 → `self._runner.wait(job, timeout_s)`
- 超时分支：先 `self._runner.stop(job)`，再 `_mark_unavailable("timeout")`
- `finally` 里再 `stop` 一次（正常结束也要清 Gradle 守护进程）
- `__init__` 里 `cleanup_stale(max_age_s=360)`

改完自查：

```bash
grep -n "nohup" src/ai_nexus/gemini_adapter.py        # 无输出
grep -n "_runner.stop" src/ai_nexus/gemini_adapter.py   # 至少两处
PYTHONPATH=src python3 -c "import ai_nexus.gemini_adapter"
```

## 第 3 步：给 Gradle 套笼头

写在 **`/root/.gradle/gradle.properties`**（用户级，优先级高于项目里的 gradle.properties；agy 这次就自己改过项目里的那份，放用户级它改不掉）：

```properties
org.gradle.jvmargs=-Xmx512m -XX:MaxMetaspaceSize=256m
org.gradle.workers.max=1
org.gradle.parallel=false
# 守护进程空闲 1 分钟自动退出（默认 3 小时）
org.gradle.daemon.idletimeout=60000
# Kotlin 在 Gradle 进程里编译，不再单独起一个 Kotlin 守护进程
kotlin.compiler.execution.strategy=in-process
```

```bash
cat /root/.gradle/gradle.properties   # 确认内容
```

账算一下：Gradle 堆 512M + 元空间 256M + JVM 其他开销 ≈ 0.9 GB，加 agy 约 170 MB，刚好在 1200M 的 scope 上限内。如果之后构建老是在 scope 里被杀（退出码 137），先把 `MaxMetaspaceSize` 降到 192m，或把 `AI_NEXUS_AGY_MEMORY_MAX` 调到 `1500M`（机器常驻基线约 1.4 GB，3.4 GB 里再给 1.5 GB 还有余量）。

## 第 4 步：earlyoom 兜底（建议）

scope 管住了 agy，earlyoom 管其他所有东西。**先看清进程名**（earlyoom 按 `/proc/<pid>/comm` 匹配，最长 15 个字符；这次 OOM 报告里 MT5 主进程显示为 `main`）：

```bash
ps -eo pid,comm,rss --sort=-rss | head -20
```

安装并配置：

```bash
apt-get install -y earlyoom
```

`/etc/default/earlyoom`：

```bash
# -m 5   ：可用内存低于 5% 就动手
# -s 100 ：不看 swap 余量（这次是换页抖动拖死的，swap 没满也得动手）
# --avoid：保护 MT5 / Wine / 桥 / OCR 等常驻进程（按上面 ps 的实际名字改）
# --prefer：优先杀 java / agy / gradle
# 正则里不要有空格、也不要再套单引号（systemd 展开 $EARLYOOM_ARGS 时不处理引号）
EARLYOOM_ARGS="-m 5 -s 100 -r 3600 --avoid ^(main|terminal64.exe|wineserver|wine.*|python|python3|claude)$ --prefer ^(java|agy|gradle.*|kotlin.*)$"
```

```bash
systemctl enable --now earlyoom
journalctl -u earlyoom -n 5     # 应看到启动参数，avoid/prefer 已生效
```

注意：`--avoid` 里的 `python|python3` 会连调度器一起保护，这是有意的；如果桥或 OCR 进程名不是这些，按 ps 结果补进去。

## 第 5 步（需要你自己决定）：停掉崩溃循环的 chat.service

报告里 chat.service 重启了 7 万多次。先看它在干什么：

```bash
systemctl status chat.service --no-pager
journalctl -u chat.service -n 50 --no-pager
```

确定不需要它再跑：

```bash
systemctl stop chat.service
systemctl disable chat.service
```

（只是列出命令，是否执行由你决定。）

---

## 验收（改完必做）

### A. 真机 scope 能杀脱离的子进程（不需要 agy，30 秒）

```bash
cd /root/g3-london
PYTHONPATH=src python3 - <<'EOF'
from ai_nexus.scoped_run import ScopedRunner
r = ScopedRunner(prefix="agy-")
print("systemd mode:", r.use_systemd)
# 模拟 Gradle：起一个 setsid 脱离的「守护进程」然后挂住
job = r.start(["bash", "-c", "setsid sleep 900 & sleep 900"], "/tmp/agy-accept.txt")
print("wait ->", r.wait(job, timeout_s=3, poll_s=0.5))   # 应打印 None（超时）
print("stop clean ->", r.stop(job))                       # 应打印 True
EOF
systemctl list-units --all 'agy-*'   # 必须为空
pgrep -af 'sleep 900'                # 必须为空
```

### B. 真机内存上限生效（机器不受影响）

```bash
PYTHONPATH=src python3 - <<'EOF'
from ai_nexus.scoped_run import ScopedRunner
r = ScopedRunner(prefix="agy-", memory_max="300M")
job = r.start(["python3", "-c", "b = b'x' * 2_000_000_000"], "/tmp/agy-mem.txt")
print("exit ->", r.wait(job, timeout_s=60, poll_s=0.5))   # 应为 137（scope 内被 OOM 杀）
r.stop(job)
EOF
journalctl -k -n 5 --no-pager | grep -i oom   # 应看到 memcg OOM，task_memcg 带 agy- 字样
```

### C. 真 agy 超时一次

临时把 `scheduler.py` 的 `MODEL_TIMEOUT_S` 改成 30，派一次会跑 Gradle 的 G3 活，等调度器报 `model-failed timeout` 后：

```bash
systemctl list-units --all 'agy-*'   # 必须为空
pgrep -af GradleDaemon               # 必须为空
pgrep -ax agy                        # 必须为空
free -h                              # 可用内存回到基线（约 1.7 GB 以上）
```

验完把 `MODEL_TIMEOUT_S` 改回 180。

## 回滚

```bash
cd /root/g3-london
cp src/ai_nexus/gemini_adapter.py.bak-20261201 src/ai_nexus/gemini_adapter.py
# scoped_run.py 留着无害；Gradle 笼头和 earlyoom 可以独立保留
```

## 这个方案管不到的

- 机器不是 systemd（不会发生在 Ubuntu 24.04 上）时会退回 `setsid + killpg`，并按环境变量 `AI_NEXUS_SCOPED_JOB` 扫 `/proc` 补杀脱离的进程；这条退路**没有内存上限**，日志里会有 warning。
- 调度器如果改成非 root 用户跑，`systemd-run --scope` 要加 `--user` 并确认用户实例开了内存控制器委派，否则 `MemoryMax` 不生效。
