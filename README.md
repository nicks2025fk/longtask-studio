# Longtask Studio

Longtask Studio is a local-first workbench for long research and coding tasks that need finite plans, hard budgets, human approvals, deterministic recovery, and evidence-backed acceptance.

It is intentionally not another unrestricted autonomous agent. The MVP provides no task-controlled shell, subprocess, Python evaluation, model provider, or network executor. Every action comes from a closed simulation-only allowlist and every artifact write is contained to the selected workspace.

![Longtask Studio completed synthetic run](docs/screenshots/dashboard-desktop-final.png)

## Why it exists

Long-running agents often expose implementation mechanics while hiding the buyer's real questions: what outcome is being delivered, what remains, what will it cost, what needs approval, and what evidence proves completion? Longtask Studio makes those questions the data model.

## What the MVP includes

- Versioned JSON task packets with user, outcome, plan, budgets, and acceptance rules
- Closed safe executors for synthetic research, coding summaries, file writes, appends, and a deterministic recovery drill
- Explicit approval receipts for gated steps
- Step, unit, and elapsed-time limits checked around execution and acceptance
- One-writer workspace locking with explicit busy errors
- Bounded evidence storage and private file permissions
- Atomic state plus an append-only, hash-chained evidence ledger
- Resume from the exact failed or pending step without replaying completed work
- Artifact existence, content, and size acceptance checks
- A read-only dashboard bound to loopback only
- Python standard library runtime with no install-time dependencies

## Quickstart

Requires Python 3.9 or newer on macOS or Linux. The security boundary uses POSIX file locking and descriptor-relative, no-follow filesystem operations; unsupported platforms fail closed instead of running without those controls.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Create a temporary demo workspace outside the repository:

```bash
DEMO_WORKSPACE="$(mktemp -d)"
longtask-studio validate examples/synthetic_research/task.json
longtask-studio start examples/synthetic_research/task.json --workspace "$DEMO_WORKSPACE"
```

The first run completes the research step and stops before the gated scope step. A non-complete run returns exit code `2` so automation cannot confuse a pause with success.

```bash
longtask-studio run --workspace "$DEMO_WORKSPACE" || test $? -eq 2
longtask-studio status --workspace "$DEMO_WORKSPACE"
```

Record the explicit approval, then continue. The next run intentionally fails once to prove recovery; `resume` completes from that same step.

```bash
longtask-studio approve scope-approval \
  --workspace "$DEMO_WORKSPACE" \
  --actor local-reviewer \
  --note "Synthetic scope reviewed"

longtask-studio run --workspace "$DEMO_WORKSPACE" || test $? -eq 2
longtask-studio resume --workspace "$DEMO_WORKSPACE"
longtask-studio report --workspace "$DEMO_WORKSPACE"
```

Open the read-only workbench:

```bash
longtask-studio serve --workspace "$DEMO_WORKSPACE" --port 8765
```

Then visit `http://127.0.0.1:8765`. The server rejects non-loopback bind addresses and does not implement state-changing HTTP methods.

The dashboard also rejects non-loopback `Host` headers, preventing an unrelated website from using DNS rebinding to read local task data.

## Task packet shape

```json
{
  "schema_version": 1,
  "id": "research-brief",
  "title": "Research brief",
  "target_user": "Research lead",
  "outcome": "A reviewed brief",
  "budgets": {"max_steps": 3, "max_units": 10, "max_seconds": 600},
  "steps": [
    {
      "id": "draft",
      "title": "Draft from synthetic notes",
      "kind": "write_artifact",
      "units": 2,
      "requires_approval": true,
      "params": {"path": "artifacts/brief.md", "content": "Synthetic content"}
    }
  ],
  "acceptance": [
    {"id": "brief-exists", "type": "artifact_exists", "path": "artifacts/brief.md"}
  ]
}
```

Unknown fields and executor kinds are rejected. This is deliberate: task data cannot smuggle an executable command into an ignored or loosely interpreted field.

## Commands

| Command | Purpose |
|---|---|
| `validate TASK` | Validate the closed task schema without writing state |
| `start TASK --workspace DIR` | Initialize a workspace-local run |
| `run --workspace DIR` | Execute until completion, approval, budget, or failure |
| `resume --workspace DIR` | Same state-machine entrypoint, named for recovery workflows |
| `approve STEP --actor NAME --workspace DIR` | Record an explicit approval receipt |
| `status --workspace DIR` | Print current machine-readable state |
| `report --workspace DIR` | Write `LONGTASK_REPORT.md` |
| `serve --workspace DIR` | Serve the read-only loopback dashboard |

## Product status

This is a safe local MVP for product validation, not a hardened sandbox or multi-user orchestration service. Read [SECURITY.md](SECURITY.md), [ARCHITECTURE.md](ARCHITECTURE.md), [COMMERCIAL_BOUNDARY.md](COMMERCIAL_BOUNDARY.md), and [AUDIT.md](AUDIT.md) before extending the executor surface.

## Upstream inspiration and license

The product concept was informed by the MIT-licensed Prime Agent project. Longtask Studio is a clean-room implementation and does not copy its runtime source, Git history, caches, weights, credentials, or dependency tree. Attribution is preserved in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [licenses/PRIME_AGENT_MIT.txt](licenses/PRIME_AGENT_MIT.txt).

Longtask Studio is released under the MIT License.
