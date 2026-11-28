#!/usr/bin/env bash
# Run one CLI step and append it to state/run-log.jsonl (the wake-up log).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p state
out=$(PYTHONPATH=src python3 -m ai_nexus.cli "$@")
printf '%s\n' "$out"
python3 - "$out" "$@" <<'PY' >> state/run-log.jsonl
import json, sys, datetime
print(json.dumps({"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "args": sys.argv[2:], "out": sys.argv[1][:400]}, ensure_ascii=False))
PY
