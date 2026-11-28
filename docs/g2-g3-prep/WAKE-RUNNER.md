# Wake runner (G2 preparation)

`WakeRunner(port, policy, issue, generator, now)` uses an `ArbiterPort`, arbiter `Policy`,
issue number, caller-supplied generator and timezone-aware `datetime`. `run_once()` returns
`stopped` and `posted` booleans, a machine-readable `reason`, `comment_id` and `msg_id`
(or null), `agent`, `round` and `step` (or null when not yet determined), and `now` as an
ISO-format string. Success has reason `posted` and the returned comment ID.

The bounded sequence fails closed at every check, with no label changes:

1. Read issue and comments; require an open issue, valid plan, trusted author and valid,
   unique bot board. An absent board is an empty ledger.
2. Require exactly one known turn matching the next ledger slot and a single running status;
   stop for completed, paused, stalled or otherwise non-running state, including the stop label.
3. Only the matching running turn proceeds.
4. For round one provide only the issue body. For later rounds provide only parsed round-one
   ledger comments, stripped of metadata and sorted by comment ID.
5. Call `generator(allowed_context, plan)`. It returns a full comment including a metadata
   block built with `render_comment` and deterministic `make_msg_id`, or `None` to abstain.
   The runner validates the expected ID, task, issue, agent, round and step.
6. Re-read comments and stop if the expected message ID already exists.
7. Re-read labels and require the same unique turn, running status and no stop label.
8. Post once through the supplied port. On any post exception, look for the ID; if absent,
   retry exactly once. On another exception, look once more and stop if still absent.
9. Return immediately; do not poll, alter labels or update comments.

This preparation has no real model, real platform integration, schedule test or production
Issue activity. The token re-check is label-only. Paused and stalled turns never speak directly.
The caller is responsible for using the proper platform identity and complete protocol metadata.
