# Verification Receipt

Date: 2026-08-13

## Functional checks

- `PYTHONPATH=src python3 -m unittest discover -s tests -v`: 31 tests passed, 0 failures. This includes 16 focused security and bypass regression tests added after the independent review.
- `PYTHONPATH=src python3 -m compileall -q src tests`: passed.
- Synthetic end-to-end workflow: first run stopped at approval with exit code 2; second run stopped at the deliberate first-attempt failure with exit code 2; resume completed.
- Recovery evidence: research step attempts remained 1; recovery drill attempts reached 2; all four acceptance checks passed; the demo ledger contained 16 events.
- Runtime privacy evidence: state, task, ledger, ledger metadata, workspace lock, and generated report were all created with mode `0600`.
- `python3 -m pip wheel . --no-deps --no-build-isolation -w dist`: built `longtask_studio-0.1.0-py3-none-any.whl`.
- Wheel inspection: 16 entries; all 10 required runtime modules/assets present; no sensitive extension names; SHA-256 `53724b2a782c7540fbc0e36aad70eaf820eae4a1a21087130194dea0ba9397da`.

## Security finding closure

- Loopback dashboard rejects non-loopback `Host` headers with HTTP 421 and sends `Cross-Origin-Resource-Policy: same-origin`; legitimate loopback access remains HTTP 200.
- Workspace transitions now hold a non-blocking POSIX writer lock. Competing processes and threads fail closed with a machine-readable busy error; repeated contention does not leak descriptors.
- Ledger growth is capped at 10,000 events, 10 MB total, and 256 KB per event. Appends use a checked tail summary, short writes are completed safely, duplicate approvals are rejected, and the dashboard reads at most the newest 100 events from the tail.
- Internal files and artifacts are forced to private permissions. Internal and artifact reads/writes reject symlink components, including a deterministic parent-swap regression case.
- Wall-clock expiry is checked after each built-in step and throughout acceptance, so an over-deadline result cannot be committed as completed.
- Full change-aware review found no remaining path from task data to shell, subprocess, dynamic evaluation, environment capture, or outbound network access.

## Browser checks retained from the MVP baseline

- Playwright Chromium, desktop viewport 1440 x 1000: completed synthetic run rendered with all required sections and no console errors or warnings.
- Playwright Chromium, mobile viewport 390 x 844: responsive single-column layout with no snapshot-visible horizontal overflow and no console errors or warnings.
- Screenshots remain synthetic and contain no credentials or private business data.

## Release safety scan

- Scanned all 47 non-Git files currently present in the product directory, including ignored build output; known secret signatures: 0.
- Sensitive filenames: 0; absolute-path references: 0; references to Web3 or another product directory: 0.
- External symbolic links: 0; tracked symbolic links: 0; Git submodules/gitlinks: 0.
- Forbidden runtime imports/calls in `src/longtask_studio`: 0 matches for subprocess, sockets, HTTP clients, shell execution, `eval`, `exec`, or dynamic import.
- Upstream attribution copy remains byte-for-byte identical to the specified Prime Agent MIT license.

The release scanner is pattern-based and complements the focused regression suite and manual source-to-sink review. The supported security boundary is macOS/Linux POSIX; unsupported platforms fail closed at workspace locking.
