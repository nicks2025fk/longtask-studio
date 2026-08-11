# Longtask Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a safe local MVP that turns synthetic long-running research and coding tasks into budgeted, approval-gated, recoverable, evidence-backed runs.

**Architecture:** A Python standard-library state machine consumes strict JSON task packets, persists atomic snapshots plus an append-only ledger, and exposes a CLI and read-only loopback dashboard. Executors are closed, simulation-only capabilities; arbitrary commands and network access do not exist.

**Tech Stack:** Python 3.11+, `unittest`, HTML, CSS, vanilla JavaScript.

## Global Constraints

- Operate only inside the product directory after reading the source snapshot.
- Do not copy upstream Git history, cache, weights, credentials, or source files.
- Do not execute arbitrary shell, Python, network, or provider actions from task data.
- Preserve MIT attribution and document clean-room modifications.
- Use synthetic data only.

---

### Task 1: Task contract and contained storage

**Files:** `src/longtask_studio/model.py`, `src/longtask_studio/storage.py`, `tests/test_model_and_storage.py`

**Interfaces:** `TaskSpec.from_dict(data) -> TaskSpec`; `Workspace(root)` with atomic state and ledger methods.

- [ ] Write failing tests for strict task validation, absolute paths, traversal, and symlink escape.
- [ ] Run the focused test and confirm missing-module failure.
- [ ] Implement the minimal data model and contained workspace operations.
- [ ] Run the focused test to green.

### Task 2: Budgeted, gated, recoverable execution

**Files:** `src/longtask_studio/engine.py`, `tests/test_engine.py`

**Interfaces:** `Engine.start()`, `Engine.run()`, `Engine.approve()`, `Engine.report()`.

- [ ] Write failing behavior tests for approval blocking, unit limits, fail-once resume, acceptance failure, and completed-step idempotency.
- [ ] Run the focused test and confirm expected import or behavior failure.
- [ ] Implement the state machine and allowlisted executors.
- [ ] Run the focused test to green.

### Task 3: CLI and read-only dashboard

**Files:** `src/longtask_studio/cli.py`, `src/longtask_studio/web.py`, `src/longtask_studio/web_assets/*`, `tests/test_cli_and_web.py`

**Interfaces:** `longtask-studio <validate|start|run|resume|approve|status|report|serve>` and loopback HTTP GET endpoints.

- [ ] Write failing CLI and HTTP security tests.
- [ ] Run the focused test and confirm expected failure.
- [ ] Implement commands, loopback enforcement, security headers, and the complete dashboard.
- [ ] Run the focused test to green.

### Task 4: Synthetic demo and product documentation

**Files:** `examples/synthetic_research/task.json`, `README.md`, `ARCHITECTURE.md`, `SECURITY.md`, `COMMERCIAL_BOUNDARY.md`, license and notice files.

- [ ] Add a fully synthetic task that exercises approval and failure recovery.
- [ ] Run the complete demo into a temporary workspace and capture its report.
- [ ] Document install, workflow, architecture, threats, limitations, attribution, and paid boundary.

### Task 5: Verification and publication

**Files:** repository-wide verification receipts and Git metadata.

- [ ] Run all tests, compile checks, demo workflow, and browser QA.
- [ ] Scan content, filenames, symlinks, and Git diff for secrets and unsafe constructs.
- [ ] Verify the exact remote, public repository target, and staged file list.
- [ ] Commit only product files, create `nicks2025fk/longtask-studio`, push `main`, and verify the public URL.
