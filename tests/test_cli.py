"""CLI path: same store functions, operator relays the GitHub calls."""

from __future__ import annotations

import json

from ai_nexus.cli import main
from ai_nexus.protocol import parse_meta


def test_cli_full_loop_and_recovery(tmp_path, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("AI_NEXUS_LEGACY_RUNNER", "1")
    db = str(tmp_path / "n.db")
    comments: list[dict[str, object]] = []
    cfile = tmp_path / "c.json"
    body = tmp_path / "issue.md"
    body.write_text("问题", encoding="utf-8")

    def cli(*args: str) -> str:
        assert main(["--db", db, *args]) == 0
        return str(capsys.readouterr().out)

    cli("init", "--task", "t1", "--issue", "1")
    for i, agent in enumerate(["muse-a", "muse-b", "muse-a", "muse-b"]):
        lease = json.loads(cli("claim", "--task", "t1", "--agent", agent, "--owner", "op"))
        assert lease["needs_model"]
        cfile.write_text(json.dumps(comments), encoding="utf-8")
        chk = json.loads(cli("check", "--task", "t1", "--lease", lease["lease"],
                             "--comments", str(cfile), "--trusted", "bot"))
        assert chk["already_posted"] is False
        cli("context", "--task", "t1", "--lease", lease["lease"],
            "--issue-body", str(body), "--comments", str(cfile))
        text = tmp_path / "t.md"
        text.write_text(f"{agent} 第 {i + 1} 条", encoding="utf-8")
        cli("save", "--task", "t1", "--lease", lease["lease"], "--text", str(text))
        rendered = cli("render", "--task", "t1", "--lease", lease["lease"])
        assert parse_meta(rendered) is not None
        cid = 500 + i
        comments.append({"id": cid, "body": rendered, "author": "bot"})
        out = json.loads(cli("published", "--task", "t1", "--lease", lease["lease"],
                             "--comment-id", str(cid)))
    assert out == {"next": None}
    st = json.loads(cli("status", "--task", "t1"))
    assert st["task"]["state"] == "COMPLETED"
    assert json.loads(cli("claim", "--task", "t1", "--agent", "muse-a",
                          "--owner", "op")) == {"claimed": False}
