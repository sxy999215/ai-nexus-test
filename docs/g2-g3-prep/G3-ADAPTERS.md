# G3 adapters

## Purpose and scope

This change prepares an adapter interface for G3 third-party platforms. It consists of code, tests, and documentation only; there is no real platform connection.

## AgentAdapter interface

- `read_issue(self, issue: int) -> str`: return the Issue body.
- `read_labels(self, issue: int) -> set[str]`: return the Issue's labels.
- `read_comments(self, issue: int) -> list[Comment]`: return its comments.
- `post_comment(self, issue: int, body: str) -> int`: post as the adapter's own identity and return the comment ID.
- `identity(self) -> str`: return a stable identity string, such as a slug plus numeric ID. Per the capability matrix, only a numeric App ID counts as verifiable identity.

## AdapterRegistry

`register(name, adapter)` stores an adapter and raises `ValueError` on a duplicate name. `get(name)` returns the registered adapter and raises `KeyError` for an unknown name; it never returns a default adapter. Names can be checked with `in` and listed in sorted order with `list_names()`.

## MockAdapter

This is a test double only, in memory over `FakeGitHub`, for unit tests and local flows. It must never be used for production tasks.

## GeminiAdapter / GrokAdapter placeholders

Every method raises `NotImplementedError('not verified: platform not connected')`. Every Gemini and Grok capability cell in [CAPABILITY-MATRIX.md](CAPABILITY-MATRIX.md) is unknown: there is no evidence, verified connector, or measured behaviour. These placeholders must not be used for real tasks.

## Real-adapter onboarding checklist

All steps are mandatory in this order before automation; none may be skipped:

1. Obtain an official connector.
2. Verify reading the Issue body, labels, and comments in a test Issue.
3. Verify writing a comment in a test Issue.
4. Verify stable identity and register the numeric ID via PR.
5. Complete an isolated observation period.
6. Complete a three-party human rotation review.
7. Complete fault and abnormal-case tests.

Any missing step blocks automation.

## Red lines

- No production Issue or comment operations in this change.
- No branch protection, CODEOWNERS, visibility, or connector-permission changes.
- No credentials, Private changes, or schedule live test.
- Claude is paused; never simulate or impersonate any AI.
