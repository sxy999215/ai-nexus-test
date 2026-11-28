"""对基线实际路径的隔离测试；不代表群桥接已存在。"""
import time
from pathlib import Path
from datetime import timedelta

import pytest

from ai_nexus.arbiter import Board, arbitrate
from ai_nexus.discussion_store import DiscussionStore
from ai_nexus.github_port import FakeGitHub
from ai_nexus.store import Store, StaleLease
from ai_nexus.wake import WakeRunner
from ai_nexus.workflow import two_muse_plan
from test_arbiter import PLAN, POLICY, T0, msg, ts
from test_wake import NOW, POLICY as WAKE_POLICY, fake, generator, run


def test_two_wakes_sequential_and_duplicate() -> None:
    # 两个实例共享端口，先后唤醒同一槽位只发布一次。
    gh = fake()
    gen, _ = generator()
    first = WakeRunner(gh, WAKE_POLICY, 4, gen, NOW)
    second = WakeRunner(gh, WAKE_POLICY, 4, gen, NOW)
    assert first.run_once()["posted"] is True
    assert second.run_once()["reason"] == "already-posted"
    assert gh.posts == 1


@pytest.mark.xfail(strict=True, reason="基线查重与发布之间没有原子互斥")
def test_two_interleaved_wakes_require_atomic_publish() -> None:
    # 在第一个发布之前重入第二次唤醒，暴露查重后发布竞态。
    class Interleaved(FakeGitHub):
        other: WakeRunner | None = None
        entered: bool = False

        def post_comment(self, issue: int, body: str) -> int:
            if not self.entered:
                self.entered = True
                assert self.other is not None
                self.other.run_once()
            return super().post_comment(issue, body)

    base = fake()
    gh = Interleaved(bodies=base.bodies, labels=base.labels, infos=base.infos)
    gen, _ = generator()
    gh.other = WakeRunner(gh, WAKE_POLICY, 4, gen, NOW)
    WakeRunner(gh, WAKE_POLICY, 4, gen, NOW).run_once()
    assert gh.posts == 1


def test_duplicate_comments_first_only() -> None:
    # 相同 msg_id 的两条评论只计入较早的一条。
    verdict = arbitrate(PLAN, POLICY, [msg(1, "claude", 1, 1), msg(2, "claude", 1, 1)],
                        Board(), ts(0), T0 + timedelta(minutes=1), False)
    assert [cid for cid, _ in verdict.board.ledger] == [1]
    assert 2 in verdict.board.rejected


def test_restart_saved_result_and_lease(tmp_path: Path) -> None:
    # 重开数据库后保留结果；过期租约不可写，新租约继续同一步。
    path = tmp_path / "state.db"
    store = Store(path)
    store.create_task("task", 4, two_muse_plan(), 0)
    lease = store.claim("task", "muse-a", "first", 1, ttl=5)
    assert lease is not None
    store.mark_running(lease, 2)
    store.save_result(lease, "saved", 3, True)
    store.db.close()
    reopened = Store(path)
    assert reopened.claim("task", "muse-a", "second", 4) is None
    replacement = reopened.claim("task", "muse-a", "second", 7)
    assert replacement is not None
    assert reopened.step("task", 1).result_text == "saved"
    with pytest.raises(StaleLease):
        reopened.mark_published(lease, 10, 8)
    reopened.mark_published(replacement, 10, 8)
    assert reopened.handoff(replacement, 9) == "muse-b"
    current = reopened.current_step("task")
    assert current is not None and current.seq == 2
    assert reopened.db.execute("SELECT count(*) FROM messages").fetchone()[0] == 1
    reopened.db.close()


def test_abstain_and_stop_are_recoverable() -> None:
    # 节点无响应不发布，原 turn 保留；停止标签阻止发布。
    gh = fake()
    gen, _ = generator(output="none")
    assert run(gh, gen)["reason"] == "generator-abstained"
    assert gh.labels[4] == {"turn:claude", "status:running"}
    gh.labels[4].add("ai-nexus:stop")
    valid, _ = generator()
    assert run(gh, valid)["reason"] == "paused"
    assert gh.posts == 0


def test_other_task_unaffected_by_abstention() -> None:
    # 无响应不影响另一个独立任务；基线未提供额度不可用标记。
    first, second = fake(), fake()
    none, _ = generator(output="none")
    valid, _ = generator()
    assert run(first, none)["reason"] == "generator-abstained"
    assert run(second, valid)["posted"] is True
    assert first.posts == 0 and second.posts == 1


class QuotaExhausted(RuntimeError):
    """假额度耗尽信号：仅用于测试，不代表基线有此异常类型。"""


def test_generator_exception_posts_nothing_and_keeps_turn() -> None:
    # 轮中节点掉线（generator 抛异常）：不发评论，turn 与标签原样保留，可重试。
    gh = fake()
    def failing(_context: list[str], _plan: object) -> str | None:
        raise RuntimeError("node down")
    with pytest.raises(RuntimeError, match="node down"):
        WakeRunner(gh, WAKE_POLICY, 4, failing, NOW).run_once()
    assert gh.posts == 0
    assert gh.labels[4] == {"turn:claude", "status:running"}
    gen, _ = generator()
    assert run(gh, gen)["posted"] is True


def test_quota_exhaustion_does_not_post_or_block_other_task() -> None:
    # 额度耗尽节点抛错：本任务不发评论、不推进；另一独立任务照常进行。
    first, second = fake(), fake()
    def exhausted(_context: list[str], _plan: object) -> str | None:
        raise QuotaExhausted("quota exhausted")
    with pytest.raises(QuotaExhausted):
        WakeRunner(first, WAKE_POLICY, 4, exhausted, NOW).run_once()
    assert first.posts == 0
    assert first.labels[4] == {"turn:claude", "status:running"}
    gen, _ = generator()
    assert run(second, gen)["posted"] is True


def test_quota_exhaustion_marks_node_unavailable(tmp_path: Path) -> None:
    # M2 已落地（G2 ④线 DiscussionStore）：额度耗尽后有持久的“不可用”
    # 记录供调度跳过该节点；重启（重开 DB）后仍有效，过期自动恢复。
    # 原复现断言的是 G1 Store.mark_unavailable——该接口不存在，正确接口
    # 是 DiscussionStore.set_agent_unavailable（任务书约定），故改断言于此。
    store = DiscussionStore(tmp_path / "g2.db")
    assert store.is_agent_available("codex") is True
    store.set_agent_unavailable("codex", "quota")
    assert store.is_agent_available("codex") is False
    assert DiscussionStore(tmp_path / "g2.db").is_agent_available("codex") is False
    store.clear_agent_unavailable("codex")
    assert store.is_agent_available("codex") is True
    store.set_agent_unavailable("codex", "quota", time.time() - 1)
    assert store.is_agent_available("codex") is True
