# Longtask Studio Productization Audit

Date: 2026-08-11

Source snapshot: `AI商业化改造/snapshots/prime-agent`

Decision: **GO, with a clean-room, simulation-first product boundary.**

## Executive conclusion

Prime Agent proves that persistent sessions, recursive workers, goals, budgets, quality gates, and recovery can support long-running research and coding work. It does not yet present those mechanisms as a buyer-facing workflow, and its own documentation warns that model-generated Python and shell commands run with the user's operating-system permissions. Shipping a thin wrapper around that runtime would therefore preserve the most important safety and cost risks.

Longtask Studio takes the narrower, commercially legible slice: a local workbench where a research lead, developer, or AI-operations owner can define an outcome, inspect a finite plan, cap units and elapsed time, approve gated steps, resume a failed run, and accept evidence-backed artifacts. The MVP deliberately omits model providers, arbitrary shell, arbitrary Python, network access, background daemons, recursive agents, and paid inference.

## Go / No-Go scorecard

| Criterion | Finding | Decision |
|---|---|---|
| Clear target user | Research leads, developers, and AI-operations owners running multi-step work that needs reviewable controls | Go |
| End-to-end task | Task spec -> plan -> budget -> approval -> safe execution -> failure recovery -> acceptance -> evidence report | Go |
| Chargeable result | Audit-ready task completion and recovery controls; buyers pay for reduced supervision and safer repeatability, not raw model access | Go |
| Independent operation | Python standard library only; local files and synthetic data; no upstream daemon or provider required | Go |
| Technical risk | Controllable only by excluding arbitrary code and network execution from the MVP | Conditional Go |
| Compliance risk | MIT-compatible clean-room implementation with retained attribution and no secrets, weights, caches, or upstream Git history | Go |

## Upstream evidence

- `README.md` describes a persistent IPython control environment, recursive subagents, background sessions, goals, schedules, compaction, and bounded autonomous mode.
- `packages/coding-agent/src/core/autonomous.ts` implements turn, token, continuation, elapsed-time, retry, and gate controls, but gate commands are executed through a shell.
- `packages/coding-agent/src/core/tools/bash.ts` exposes command execution in the current working directory.
- `packages/coding-agent/docs/long-running-agents.md` states that worker isolation is for lifecycle containment, not security, and workers normally use the client's OS permissions.
- `README.md` carries the same warning for model-generated Python and project commands.

## Product gap

The upstream primitives are technically strong but remain operator- and benchmark-oriented. A non-expert buyer cannot easily answer five questions from a session transcript alone:

1. What outcome was purchased?
2. What finite plan is being executed?
3. What budget remains?
4. What needs a human decision?
5. What evidence proves the result?

Longtask Studio makes those five questions first-class state.

## Risk audit and controls

| Risk | Upstream exposure | MVP control |
|---|---|---|
| Arbitrary command execution | Shell gates and model-driven project commands | No shell, subprocess, eval, exec, dynamic import, or network executor |
| Tool permission ambiguity | Powerful IPython surface and extensions | Closed executor allowlist with strict schema validation |
| Loop and cost runaway | Multiple autonomous counters are required | Hard step and unit limits plus wall-clock checks before and after steps and during acceptance |
| Unreviewed side effects | Agent can modify files with user permissions | Writes restricted to the selected workspace; `.git` and internal state paths denied |
| Path traversal / symlink escape | General project access | Descriptor-relative, no-follow file access with protected-path denial |
| False completion | Limit exhaustion is not success | Separate acceptance checks and explicit `acceptance_failed` state |
| Failure ambiguity | Long-running sessions can detach and recover | Bounded append-only evidence ledger, atomic state snapshot, one-writer lock, per-step attempts, deterministic resume |
| Approval bypass | General agent autonomy | Gated steps stop fail-closed until an explicit local approval receipt exists |
| Secret leakage | Provider credentials and environment may be present upstream | No provider integration, no environment capture, synthetic example data only |

## Commercial boundary

The open-source MVP is a safe local control and evidence layer. A paid edition could add organization policy packs, signed approval receipts, multi-user review queues, SSO/RBAC, encrypted remote runners, model-cost adapters, retention controls, and compliance exports. Those features must not weaken the default deny posture.

## License and provenance

This repository is a clean-room implementation inspired by product concepts observed in Prime Agent. No upstream `.git`, cache, dependency directory, credential, model weight, or source file is copied. Prime Agent is MIT licensed; its copyright and license are preserved in `THIRD_PARTY_NOTICES.md` and `licenses/PRIME_AGENT_MIT.txt` for attribution and transparency.
