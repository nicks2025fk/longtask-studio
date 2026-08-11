# Commercial Boundary

## Open-source MVP

The public repository proves the core paid outcome: a long task can be expressed as a finite, budgeted, approval-gated, recoverable workflow with acceptance evidence. It includes the local schema, simulation engine, CLI, read-only dashboard, synthetic example, and receipt report.

## Plausible paid product

A commercial edition could add:

- Team workspaces with SSO, RBAC, and reviewer assignment
- Signed and timestamped approval receipts
- Organization policy packs for executor and budget rules
- Encrypted, isolated remote runners
- Model-provider cost adapters and preflight estimates
- Retention, redaction, export, and audit controls
- Portfolio views across runs, failure classes, and acceptance lead time
- Support, deployment, and compliance evidence

## Non-negotiable boundary

Paid features must not turn task JSON into executable code or silently weaken approval and budget controls. Remote execution needs a real isolation and authorization design; adding a subprocess wrapper is not a product architecture.

## Initial buyer hypothesis

The first buyer is a small AI engineering or research team whose current long tasks are supervised through chat transcripts and ad hoc scripts. The willingness-to-pay hypothesis is reduced review time, fewer uncontrolled retries, reproducible recovery, and an evidence packet suitable for internal sign-off.
