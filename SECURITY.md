# Security

## Supported safety posture

The MVP is simulation-only and local-first. It does not claim to be an operating-system sandbox. Its protection comes from having no arbitrary execution capability in the task model.

## Default controls

- No `subprocess`, shell, `eval`, `exec`, dynamic import, sockets, HTTP client, model provider, or environment capture in the execution path
- Strict allowlist for step and acceptance kinds
- Unknown JSON fields rejected
- Absolute paths, traversal, `.git`, `.longtask`, and resolved symlink escapes rejected
- Budgets checked before each step
- Approval-gated steps fail closed
- Dashboard binds only to `127.0.0.1`, `localhost`, or `::1`
- Dashboard exposes GET only and sends CSP, anti-framing, no-sniff, no-referrer, and no-store headers
- Example data is synthetic

## Threat model

The MVP defends against a malformed task packet trying to select an unknown executor, write outside the workspace, bypass approval, or exceed declared units. It does not defend against a malicious local user who already controls the workspace, Python interpreter, or process. Ledger hashes are tamper-evident receipts, not signatures.

## Secrets

Do not put credentials, private source material, tokens, cookies, wallet data, or personal data in task packets, approval notes, artifact content, or workspaces. The project neither needs nor reads them.

## Reporting a vulnerability

Open a GitHub security advisory for sensitive findings. Do not include real secrets or exploit data in a public issue.

## Adding capabilities

Network access, model calls, organization users, remote runners, and executable tools are outside this MVP. Each requires a separate threat model, authentication and authorization design, egress policy, cost controls, audit retention, and isolation boundary.
