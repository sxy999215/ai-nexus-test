#!/usr/bin/env python3
"""GitHub Actions 里跑一次：把 PR 上的一条新评论交给 Meta Muse Code（muse exec），再把回答贴回 PR。

由 .github/workflows/muse-reply.yml 调用。判断规则和轮询器（tools/muse_poller）共用：
只理会白名单账号、写了「@Muse」的评论，跳过 Muse 自己的发言，一小时有上限。

环境变量：
    MUSE_POLLER_GITHUB_TOKEN  发评论用（工作流传入自带的 GITHUB_TOKEN；不会交给 Muse）
    META_API_KEY              Muse Code 登录用（仓库 Secret）
    MUSE_EXEC_FLAGS           可选，覆盖 muse exec 的默认参数（仓库 Variable）
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import sys
import time
from datetime import datetime
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "muse_poller"))
import muse_poller as mp  # noqa: E402

# 默认只读：能读 PR 分支的代码，不能改文件、不能跑命令，也不会停下来等人批准
DEFAULT_FLAGS = ("--approval-mode never --disable-write --disable-shell "
                 "--max-model-steps 20 --reasoning-effort medium")
VIA = "GitHub Actions 自动（muse-reply 工作流）"
BOT_AUTHORS = ["github-actions[bot]"]
# Muse 手动发言的开头，如【Muse】【小弟 Muse】【大哥 Muse】：是 Muse 自己说的，不再叫醒它
MUSE_SELF_RE = re.compile(r"^\s*【[^】]*muse】", re.IGNORECASE)
HEADER = (
    "你是 {name}。下面是 GitHub 仓库 {repo} 的 PR #{pr}（讨论室）里的新评论。"
    "你现在在 GitHub 的临时机器上只读运行：当前目录是这个 PR 分支的代码，你可以读，"
    "但不能改文件、不能跑命令。请直接写出你要回复的内容，你的输出会原样贴回 PR 作为评论。"
)


def make_cfg(repo: str, pr: int, flags: str, timeout: int, cwd: str | None,
             max_per_hour: int, trusted: list[str]) -> dict[str, Any]:
    cmd = ["muse", "exec", *shlex.split(flags), "--prompt-file", "{prompt_file}"]
    agents = [
        {"id": "muse-a", "name": "Muse A", "mentions": ["@MuseA", "@Muse A", "@Muse-A"],
         "default": True},
        {"id": "muse-b", "name": "Muse B", "mentions": ["@MuseB", "@Muse B", "@Muse-B"],
         "default": False},
    ]
    for a in agents:
        a.update(cmd=cmd, prompt_via="file", timeout_seconds=timeout, cwd=cwd,
                 prompt_header=HEADER)
    return {
        "repo": repo, "pr": pr,
        # 触发只认用户账号；上下文里也要带上 Muse 之前的回复（由 Actions 机器人账号发出）
        "trusted_authors": trusted,
        "context_authors": trusted + BOT_AUTHORS,
        # 只认 @Muse（不分大小写）：Claude 不写 @Muse 就不叫醒 Muse，免得两边互相叫醒
        "trigger_keywords": ["@Muse"],
        "context_comments": 10,
        "max_replies_per_hour": max_per_hour,
        "agents": agents,
    }


def replies_last_hour(history: list[dict[str, Any]], now: float) -> int:
    n = 0
    for h in history:
        if not mp.poller_marker(h["body"]):
            continue
        try:
            t = datetime.strptime(h["created_at"], "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue
        ts = (t - datetime(1970, 1, 1)).total_seconds()
        if now - ts < 3600:
            n += 1
    return n


def handle(gh: Any, cfg: dict[str, Any], comment_id: int, runner: Any = mp.run_agent,
           now: float | None = None) -> int:
    """处理一条评论。返回 0 正常（含"不需要回"），1 表示 Muse 失败。"""
    history = gh.comments(False)
    key = f"issue:{comment_id}"
    c = next((h for h in history if h["key"] == key), None)
    if c is None:
        mp.log(f"找不到评论 {key}（可能已删除），不处理。")
        return 0
    if MUSE_SELF_RE.match(c["body"]) or not mp.is_trigger(c, cfg):
        mp.log(f"评论 {key} 不需要 Muse 回复（作者或内容不符合规则）。")
        return 0
    used = replies_last_hour(history, time.time() if now is None else now)
    if used >= cfg["max_replies_per_hour"]:
        mp.log(f"一小时内 Muse 已回复 {used} 次，达到上限，这条不回（防止无限对话）。")
        return 0
    ctx_cfg = dict(cfg, trusted_authors=cfg["context_authors"])
    agents_by_id = {a["id"]: a for a in cfg["agents"]}
    status = 0
    for agent in mp.route(c, history, cfg["agents"]):
        if mp.already_replied(history, agent["id"], key):
            mp.log(f"{agent['name']} 已经回复过 {key}。")
            continue
        prompt = mp.build_prompt(agent, gh.get_pr(), c, history, ctx_cfg, agents_by_id)
        mp.log(f"叫醒 {agent['name']} 处理评论 {key} …")
        ok, out = runner(agent, prompt, c)
        if not ok:
            mp.log(f"{agent['name']} 失败：{out}")
            status = 1
            continue
        res = gh.post_comment(mp.reply_body(agent, c, out, via=VIA))
        mp.log(f"{agent['name']} 已回复：{(res or {}).get('html_url', '')}")
    return status


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--comment-id", type=int, required=True)
    p.add_argument("--cwd", default=None, help="Muse 运行的目录（PR 分支的代码）")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--max-per-hour", type=int, default=20)
    p.add_argument("--trusted", default="sxy999215", help="可信账号，逗号分隔")
    args = p.parse_args(argv)

    _, token = mp.read_token()
    if not token:
        print("缺少 MUSE_POLLER_GITHUB_TOKEN")
        return 2
    if not os.environ.get("META_API_KEY"):
        print("缺少 META_API_KEY：请在仓库 Settings → Secrets and variables → Actions 里添加。")
        return 2
    flags = os.environ.get("MUSE_EXEC_FLAGS", "").strip() or DEFAULT_FLAGS
    cfg = make_cfg(args.repo, args.pr, flags, args.timeout,
                   os.path.abspath(args.cwd) if args.cwd else None, args.max_per_hour,
                   [x.strip() for x in args.trusted.split(",") if x.strip()])
    return handle(mp.GitHub(token, args.repo, args.pr), cfg, args.comment_id)


if __name__ == "__main__":
    sys.exit(main())
