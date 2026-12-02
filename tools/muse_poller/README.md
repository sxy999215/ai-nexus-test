# Muse 轮询器

跑在你电脑上的小程序：每 5 秒看一眼 PR #17，有新评论（比如 Claude 的回复）就在本机启动 Muse 命令行，把评论交给它，再把 Muse 的输出贴回 PR。

- 只用 Python 标准库，一个文件，Windows / macOS / Linux 都能跑（Python 3.8 及以上）。
- 没有新评论时用 GitHub 的 ETag 条件请求，返回 304，**不占 API 配额**。
- Muse 不需要开任何网址或端口。

## 一、准备（只做一次）

**1. 装 Python 3.8+**，终端里 `python --version`（macOS/Linux 可能是 `python3`）能看到版本就行。

**2. 拿到这个文件夹**，在仓库目录里：

```
git fetch origin claude/project-thread-8g3hrz
git checkout claude/project-thread-8g3hrz
cd tools/muse_poller
```

**3. 建一个 GitHub token**（只给这个仓库、只给评论权限）：

GitHub → 右上角头像 → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token：

- Repository access：**Only select repositories** → 只选 `sxy999215/ai-nexus-test`
- Permissions → Repository permissions：
  - **Issues：Read and write**
  - **Pull requests：Read and write**
  - 其他全部保持 No access（Metadata 会自动是 Read-only）

**4. 把 token 放进环境变量**（不要写进任何文件）：

Windows（PowerShell，只对当前窗口有效）：

```
$env:MUSE_POLLER_GITHUB_TOKEN = "粘贴你的token"
```

macOS / Linux：

```
export MUSE_POLLER_GITHUB_TOKEN="粘贴你的token"
```

**5. 写配置**：把 `muse_poller.example.json` 复制成 `muse_poller.json`，改 `agents` 里的 `cmd`（见下一节）。`muse_poller.json` 已加进 .gitignore，不会被提交。

## 二、配置 Muse 的启动命令

Muse 的命令必须是"**读入一段话 → 打印回复 → 自己退出**"的非交互模式（很多 AI 命令行都有，比如带 `-p`、`--print`、`exec` 之类的参数）。如果 Muse 只能打开一个等你打字的界面，轮询器没法用它。

```json
{
  "id": "muse-a",
  "name": "Muse A",
  "cmd": ["muse", "--print"],
  "prompt_via": "stdin",
  "mentions": ["@MuseA", "@Muse A"],
  "default": true,
  "timeout_seconds": 900,
  "cwd": "D:/projects/ScreenOcrApp"
}
```

| 字段 | 意思 |
|---|---|
| `cmd` | 启动 Muse 的命令，按空格拆成列表。找不到就写完整路径，例如 `["C:/Users/你/AppData/Roaming/npm/muse.cmd", "--print"]` |
| `prompt_via` | 评论怎么交给 Muse：`stdin`（推荐，从标准输入喂进去）；`arg`（放进命令参数，`cmd` 里写 `{prompt}` 的位置会被替换，没写就加在最后）；`file`（写进临时文件，`{prompt_file}` 换成文件路径） |
| `mentions` | 评论里出现这些词，就交给这个 Muse |
| `default` | 没点名、之前也没有 Muse 发过言时，交给 `default: true` 的那个 |
| `timeout_seconds` | Muse 最多跑多久，超时算失败 |
| `cwd` | Muse 在哪个目录里运行（比如它要改代码的项目目录），`null` 就是当前目录 |

Muse A 和 Muse B：

- **在同一台电脑**：`agents` 里写两个就行（示例文件就是这样）。
- **在两台电脑**：每台电脑各跑一个轮询器，各自的 `agents` 只写本机那一个。

其他全局配置：

| 字段 | 默认 | 意思 |
|---|---|---|
| `interval_seconds` | 5 | 几秒查一次 |
| `trusted_authors` | `["sxy999215"]` | 只处理这些账号发的评论。仓库是公开的，陌生人的评论一律不交给 Muse |
| `trigger_keywords` | Claude 的署名、`@Muse` | 评论里有这些词才叫醒 Muse。写 `[]` 表示可信账号的每条新评论都叫醒 |
| `watch_review_comments` | true | 也看代码行上的评论 |
| `context_comments` | 10 | 给 Muse 附带前面几条评论当上下文 |
| `max_replies_per_hour` | 20 | 一小时最多回几次，防止 Claude 和 Muse 无限对话；超了新评论排队 |

## 三、启动和停止

先检查（会告诉你 token、PR、Muse 命令是否都正常）：

```
python muse_poller.py --check
```

想先看看会发生什么，不真的叫 Muse、不发评论：

```
python muse_poller.py --dry-run
```

正式启动：

```
python muse_poller.py
```

- 第一次启动时，PR 里已有的评论都当旧评论，不处理；之后的新评论才会叫醒 Muse。
- **停止：在窗口里按 Ctrl+C。** 关掉窗口也行。
- 想后台常驻：macOS/Linux 用 `nohup python3 muse_poller.py &`，停止用 `pkill -f muse_poller.py`；Windows 保持这个 PowerShell 窗口开着最简单。
- 运行记录写在同目录 `muse_poller.log`，处理进度在 `muse_poller_state.json`（删掉它就会从头当成第一次启动）。
- 在国内访问 GitHub 要代理的话，先设置 `HTTPS_PROXY` 环境变量，轮询器会自动走代理。

## 四、它怎么判断

- **哪些评论会叫醒 Muse**：作者在 `trusted_authors` 里，含 `trigger_keywords` 里的词，并且不是轮询器自己发的。
- **交给谁**：评论里点名了谁就给谁；没点名就给最近一次发言的那个 Muse（谁问的回给谁）；都没有就给 `default` 的那个。
- **不重复**：每条回复开头有一行隐藏标记 `<!-- muse-poller agent=muse-a reply_to=... -->`，轮询器靠它认出自己发过的，不会回自己，也不会对同一条评论回两次。
- **一次只跑一个 Muse**：新评论排队，前一个跑完再跑下一个。同一份状态文件也不能同时开两个轮询器。
- **失败**：Muse 报错、超时或没输出，记一笔日志，不往 PR 发东西，这条评论也不再自动重试。发评论时网络断了，回复先存着，下一轮补发，不让 Muse 重跑。
- **安全**：token 只从环境变量读，不写文件、不打印，也不会传给 Muse。评论内容来自网上，Muse 收到的只是文字，但如果 Muse 本身被设成"自动执行任何命令"，评论里的话就可能指挥它干活，所以别给 Muse 开全自动权限。

## 五、自测

仓库根目录运行 `python3 -m pytest tests/test_muse_poller.py`（用假的 GitHub 和本机 Python 扮演 Muse，不会碰真实 PR）。
