import pytest

from ai_nexus.adapters import (
    AgentAdapter,
    AdapterRegistry,
    GeminiAdapter,
    GrokAdapter,
    MockAdapter,
)
from ai_nexus.github_port import Comment, FakeGitHub


def test_registry_register_and_get() -> None:
    registry = AdapterRegistry()
    adapter = MockAdapter(FakeGitHub())
    registry.register("mock", adapter)
    assert registry.get("mock") is adapter


def test_registry_get_unknown_raises_keyerror() -> None:
    with pytest.raises(KeyError):
        AdapterRegistry().get("nope")


def test_registry_duplicate_registration_raises() -> None:
    registry = AdapterRegistry()
    first = MockAdapter(FakeGitHub())
    registry.register("mock", first)
    with pytest.raises(ValueError):
        registry.register("mock", MockAdapter(FakeGitHub()))
    assert registry.get("mock") is first


def test_registry_contains_and_list_names() -> None:
    registry = AdapterRegistry()
    registry.register("mock", MockAdapter(FakeGitHub()))
    assert "mock" in registry
    ordered = AdapterRegistry()
    ordered.register("zeta", MockAdapter(FakeGitHub()))
    ordered.register("alpha", MockAdapter(FakeGitHub()))
    assert ordered.list_names() == ["alpha", "zeta"]


def test_mock_adapter_read_issue() -> None:
    adapter = MockAdapter(FakeGitHub(bodies={7: "hello body"}))
    assert adapter.read_issue(7) == "hello body"


def test_mock_adapter_read_labels() -> None:
    labels = {"turn:claude", "status:open", "other:x"}
    adapter = MockAdapter(FakeGitHub(labels={7: labels}))
    assert adapter.read_labels(7) == labels


def test_mock_adapter_read_comments_and_post() -> None:
    seed = Comment(10, "seed")
    adapter = MockAdapter(FakeGitHub(store={7: [seed]}))
    assert adapter.read_comments(7) == [seed]
    comment_id = adapter.post_comment(7, "reply")
    assert isinstance(comment_id, int)
    assert comment_id > seed.id
    assert any(c.id == comment_id and c.body == "reply" for c in adapter.read_comments(7))


def test_mock_adapter_identity_stable() -> None:
    adapter = MockAdapter(FakeGitHub(), "mock:42")
    assert adapter.identity() == adapter.identity() == "mock:42"
    assert MockAdapter(FakeGitHub()).identity()


def test_mock_adapter_full_flow() -> None:
    adapter = MockAdapter(FakeGitHub(bodies={7: "body"}, labels={7: {"status:open"}}))
    assert adapter.read_issue(7) == "body"
    assert adapter.read_labels(7) == {"status:open"}
    assert adapter.read_comments(7) == []
    adapter.post_comment(7, "first")
    adapter.post_comment(7, "second")
    assert [c.body for c in adapter.read_comments(7)] == ["first", "second"]


def test_gemini_adapter_all_methods_raise() -> None:
    adapter = GeminiAdapter()
    for call in (lambda: adapter.read_issue(7), lambda: adapter.read_labels(7),
                 lambda: adapter.read_comments(7), lambda: adapter.post_comment(7, "x"),
                 lambda: adapter.identity()):
        with pytest.raises(NotImplementedError, match="not verified: platform not connected"):
            call()


def test_grok_adapter_all_methods_raise() -> None:
    adapter = GrokAdapter()
    for call in (lambda: adapter.read_issue(7), lambda: adapter.read_labels(7),
                 lambda: adapter.read_comments(7), lambda: adapter.post_comment(7, "x"),
                 lambda: adapter.identity()):
        with pytest.raises(NotImplementedError, match="not verified: platform not connected"):
            call()


def test_registry_rejects_placeholder_as_default() -> None:
    registry = AdapterRegistry()
    registry.register("gemini", GeminiAdapter())
    with pytest.raises(KeyError):
        registry.get("chatgpt")


def test_adapter_is_abstract() -> None:
    with pytest.raises(TypeError):
        AgentAdapter()  # type: ignore[abstract]
