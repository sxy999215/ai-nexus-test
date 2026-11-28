#!/usr/bin/env python3
"""Read-only Multichat connectivity check, with an explicit send option."""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_nexus.multichat import MultichatBridge  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://8.208.101.81:8898")
    parser.add_argument("--conv", default="g:1")
    parser.add_argument("--token-file")
    parser.add_argument("--username")
    parser.add_argument("--password")
    parser.add_argument("--send-test", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("MCHAT_TOKEN")
    if not token and not args.token_file and not (args.username and args.password):
        print("请设置 MCHAT_TOKEN、提供 --token-file 或提供 --username 和 --password", file=sys.stderr)
        return 2
    bridge = MultichatBridge(args.base_url, args.conv, token=token, token_file=args.token_file)
    if not token and not args.token_file:
        bridge.login(args.username, args.password)
    me = bridge.whoami()
    print(f"uid={me['uid']} username={me['username']}")
    messages = bridge.history()
    print(f"消息数量: {len(messages)}")
    if messages:
        print(f"最新消息 id={messages[-1]['id']} ts={messages[-1]['ts']}")
    if args.send_test:
        if args.conv != "g:1":
            parser.error("--send-test 只允许发送到 g:1")
        stamp = datetime.now(UTC).isoformat()
        print(f"测试消息 id={bridge.send(text='[AI Nexus G2 桥接测试] ' + stamp)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
