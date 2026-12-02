# Muse 自动回复（GitHub Actions 版）

不用电脑、不用服务器：PR #17 上有人写「@Muse」，GitHub 自己开一台临时机器，装上 Meta 的 Muse Code，把评论交给它（`muse exec`），再把回答贴回 PR。

- 工作流：`.github/workflows/muse-reply.yml`
- 脚本：`tools/muse_action/muse_action.py`（判断规则和 `tools/muse_poller` 轮询器共用）
- Actions 对公开仓库免费；Muse 的用量算在你的 Meta 账号上。

## 你要做的

1. **拿 Meta 的 API 密钥**：登录 https://dev.meta.ai ，在 API 后台建一个密钥。
2. **存进仓库**：GitHub 仓库 → Settings → Secrets and variables → Actions → New repository secret，名字填 `META_API_KEY`，值填密钥。
3. **合并进 main**：GitHub 规定评论触发的工作流只认 main 上的文件，所以这个分支要合并进 main 才会生效。
4. **（可选）加朋友进白名单**：同一页切到 **Variables** → New repository variable，名字 `MUSE_TRUSTED_USERS`，值是 JSON 数组，例如 `["sxy999215","朋友的用户名"]`。没建这个变量时只认 sxy999215。以后加人只改这个变量，不用动代码。

## 它怎么判断

- 只理会白名单账号在 PR #17 发的、写了 `@Muse` 的评论（不分大小写，`@muse` 也行）；陌生人的评论一律不理。
- Claude 只在需要 Muse 动手时才写 `@Muse`，所以 Claude 回你的普通评论不会叫醒 Muse，两边不会互相叫醒白耗额度。
- 机器人发的、带 `<!-- muse-poller` 标记的、以「【…Muse】」开头（如【小弟 Muse】【大哥 Muse】）的评论都算 Muse 自己说的，不会叫醒它。
- 点名 `@Muse B` 就以 Muse B 身份回，否则回给上一次发言的 Muse，都没有就是 Muse A。两个名字用的是同一个 Muse Code。
- Muse 的回复由 `github-actions[bot]` 发出，开头带隐藏标记。GitHub 规定这样发的评论不会再触发工作流，所以 Muse 不会回自己，也不会对同一条评论回两次。
- 一小时最多回 20 次，防止和 Claude 无限对话；一次只跑一个，新评论排队。
- Muse 失败时不往 PR 发东西，Actions 页面显示红叉，日志里有原因。

## Muse 能做什么

默认**只读**：能读 PR 分支的代码，不能改文件、不能跑命令，每次最多 20 步。默认参数：

```
--approval-mode never --disable-write --disable-shell --max-model-steps 20 --reasoning-effort medium
```

想改：仓库 Settings → Secrets and variables → Actions → **Variables** → 新建 `MUSE_EXEC_FLAGS`，填你要的参数，会整个替换上面这串。临时机器跑完就销毁，就算放开写权限，改动也不会留下来。

## 手动重跑某条评论

Actions → 「Muse 自动回复 PR 讨论室」→ Run workflow，填评论 id（评论链接里 `issuecomment-` 后面那串数字）。已经回过的不会重复回。

## 停用

Actions → 「Muse 自动回复 PR 讨论室」→ 右上角 ··· → Disable workflow。

## 自测

`python3 -m pytest tests/test_muse_action.py`（假 GitHub + 假 Muse，不碰网络、不花钱）。
