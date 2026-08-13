# Architecture

## System boundary

Longtask Studio is a local control and evidence layer. A task packet can select only named built-in actions; it cannot supply source code, a shell command, a module name, a URL, or environment variables.

```text
task.json
   |
   v
strict schema -> engine state machine -> safe built-in executor -> workspace artifact
                      |                         |
                      v                         v
          locked atomic state.json      content hash receipt
                      |
                      v
        bounded append-only ledger.jsonl -> Host-checked loopback dashboard
```

## Components

- `model.py` fails closed on unknown task, step, parameter, and acceptance fields.
- `storage.py` holds a workspace-wide writer lock, walks artifact paths through no-follow directory descriptors, fixes private permissions, writes snapshots atomically, caps ledger growth, and chains ledger receipt hashes.
- `engine.py` owns all transitions. It checks budgets and approvals before work, checks the deadline again before committing completion and during acceptance, records attempts, and never repeats a completed step.
- `cli.py` makes state changes explicit and returns `2` for a valid but non-complete run.
- `web.py` serves GET-only APIs and static assets on loopback, rejects non-loopback `Host` headers, and sends restrictive browser security headers.

## State machine

`pending -> running -> completed`

`running` may instead stop as `awaiting_approval`, `failed`, `budget_exhausted`, or `acceptance_failed`. Approval returns the run to `pending`. `run` and `resume` both re-enter at `current_step`; completed step receipts remain unchanged.

## Evidence model

The snapshot is optimized for current state. The ledger is optimized for history. Each ledger event includes the prior event's receipt hash before its own canonical JSON is hashed. This makes accidental reorder or mutation detectable, but it is not a digital signature and does not protect against an attacker who can rewrite the whole local workspace.

Only one writer may transition a workspace at a time. A competing CLI process fails immediately with a machine-readable error instead of waiting or overwriting newer state. The ledger maintains a checked tail summary so normal appends and dashboard reads do not repeatedly load unbounded history.

## Extension rule

New executors require a closed parameter schema, path and side-effect analysis, TDD coverage, explicit risk classification, and a human approval policy. Do not add a generic `command`, `python`, `url`, or `plugin` executor as a shortcut.
