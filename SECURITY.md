# Security

## Supported safety posture

The MVP is simulation-only and local-first. It does not claim to be an operating-system sandbox. Its protection comes from having no arbitrary execution capability in the task model.

## Default controls

- No `subprocess`, shell, `eval`, `exec`, dynamic import, sockets, HTTP client, model provider, or environment capture in the execution path
- Strict allowlist for step and acceptance kinds
- Unknown JSON fields rejected
- Absolute paths, traversal, `.git`, `.longtask`, and symlink components rejected
- Descriptor-relative, no-follow artifact reads and writes on supported POSIX filesystems
- Workspace-wide non-blocking writer lock for state transitions, approvals, artifacts, and ledger updates
- State, ledger, lock, report, and created artifact files forced to mode `0600`; private directories forced to `0700`
- Ledger capped at 10,000 events, 10 MB total, and 256 KB per event; recent dashboard reads are tail-bounded
- Budgets checked before and after each step and during acceptance; expired work cannot be marked complete
- Approval-gated steps fail closed
- Dashboard binds only to `127.0.0.1`, `localhost`, or `::1`
- Dashboard rejects non-loopback `Host` headers and exposes GET only with CSP, anti-framing, no-sniff, no-referrer, no-store, and same-origin resource headers
- Example data is synthetic

## Threat model

The MVP defends against a malformed task packet trying to select an unknown executor, write outside the workspace, bypass approval, race another normal writer, grow the ledger without limit, or claim success after a declared deadline. It does not defend against a malicious local user who already controls the workspace, Python interpreter, or process. Ledger hashes are tamper-evident receipts, not signatures.

The current filesystem safety boundary requires POSIX `flock`, descriptor-relative file operations, and no-follow flags as provided by macOS and Linux. Unsupported platforms fail closed when acquiring the workspace lock. The built-in executors are bounded local operations, so deadline checks run before and after them; future blocking or external executors would require cancellable process isolation to provide mid-operation termination.

## Secrets

Do not put credentials, private source material, tokens, cookies, wallet data, or personal data in task packets, approval notes, artifact content, or workspaces. The project neither needs nor reads them.

## Reporting a vulnerability

Open a GitHub security advisory for sensitive findings. Do not include real secrets or exploit data in a public issue.

## Adding capabilities

Network access, model calls, organization users, remote runners, and executable tools are outside this MVP. Each requires a separate threat model, authentication and authorization design, egress policy, cost controls, audit retention, and isolation boundary.
