# Longtask Studio MVP Design

## Product promise

Longtask Studio turns an opaque long-running research or coding loop into a finite local task with an outcome, plan, budgets, approval gates, recovery state, artifacts, and acceptance evidence.

## Users and job

Primary users are research leads, developers, and AI-operations owners who need a repeatable task packet they can inspect before execution and audit afterward. Their job is not “run an autonomous agent”; it is “deliver a reviewed artifact without losing control of cost, side effects, or completion criteria.”

## End-to-end workflow

1. Validate a versioned JSON task specification.
2. Start a workspace-local run and persist its initial state.
3. Execute only allowlisted simulation actions.
4. Stop before an approval-gated step.
5. Record a human approval receipt locally.
6. Resume from the exact pending or failed step.
7. Enforce step, unit, and elapsed-time budgets before each action.
8. Run explicit artifact acceptance checks.
9. Produce a Markdown outcome report plus an append-only evidence ledger.
10. Inspect the run through a read-only loopback dashboard.

## Architecture

- `model.py`: strict task schema and validation.
- `storage.py`: workspace containment, atomic snapshots, and append-only ledger.
- `engine.py`: state machine, budgets, approvals, safe executors, recovery, and acceptance.
- `cli.py`: validate, start, run/resume, approve, status, report, and serve commands.
- `web.py`: loopback-only read API and static dashboard.
- `web_assets/`: code-native HTML, CSS, and JavaScript with no external assets.

The implementation uses Python's standard library only. Task specifications are declarative JSON. No field can contain executable code.

## Safe executor contract

Allowed actions are `write_artifact`, `append_artifact`, `simulate_research`, `simulate_coding`, and `fail_once`. Each action accepts a bounded, validated parameter set. Artifact paths must remain under the selected workspace and cannot target `.git` or `.longtask`. `fail_once` exists only to prove deterministic recovery with synthetic data.

## State and evidence

`.longtask/state.json` is an atomic current snapshot. `.longtask/ledger.jsonl` is an append-only sequence of timestamped events with event IDs and receipt hashes. State records step status, attempts, approvals, used budgets, and acceptance results. Resume never repeats a completed step.

## Dashboard design specification

The complete primary screen uses an off-white background, charcoal text, and one safety-orange accent. A narrow left rail shows the selected task and local-only status. The center shows outcome and a vertical step plan. The right rail shows exact budget values, the active approval, and acceptance checks. A compact evidence table spans the lower area. The interface has no arbitrary command field and labels the runtime “No shell or network access.”

The dashboard is read-only. State-changing actions remain explicit CLI commands in the MVP. This reduces browser-origin and CSRF risk while still making progress understandable.

## Failure behavior

Validation, budget, approval, path, and executor failures are fail-closed. A simulated action failure records the error and stops with status `failed`; `resume` retries the same step. An exhausted budget stops before executing the next action. Acceptance failure is distinct from execution failure and never reports completion.

## Test strategy

Unit and integration tests cover schema rejection, path traversal, approval blocking, approval receipt flow, hard unit limits, fail-once recovery, acceptance failure, completed-step idempotency, receipt hashes, loopback enforcement, and security headers. A synthetic research task exercises the full workflow without external data or paid APIs.

## Intentional design deviation

The visual concept service failed twice on 2026-08-11, once with a network error and once by exceeding the bounded wait. The implementation therefore follows this written design specification and is verified through rendered browser screenshots, but has no generated concept image for pixel-level comparison.
