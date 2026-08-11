# Verification Receipt

Date: 2026-08-11

## Functional checks

- `PYTHONPATH=src python3 -m unittest discover -s tests -v`: 15 tests passed, 0 failures.
- `PYTHONPATH=src python3 -m compileall -q src tests`: passed.
- Synthetic end-to-end workflow: first run stopped at approval with exit code 2; second run stopped at the deliberate first-attempt failure with exit code 2; resume completed.
- Recovery evidence: research step attempts remained 1; recovery drill attempts reached 2; all four acceptance checks passed; the demo ledger contained 16 events.
- `python3 -m pip wheel . --no-deps --no-build-isolation -w dist`: built `longtask_studio-0.1.0-py3-none-any.whl`; package inspection confirmed all Python modules and three dashboard assets were included.

## Browser checks

- Playwright Chromium, desktop viewport 1440 x 1000: loaded the completed synthetic run, all required task sections visible, 0 console errors, 0 warnings.
- Playwright Chromium, mobile viewport 390 x 844: responsive single-column layout, no snapshot-visible horizontal overflow, 0 console errors, 0 warnings.
- Core read-only path verified: task, state, budget, plan attempts, approval state, acceptance results, and newest ledger receipts rendered from local APIs.
- Final screenshot inspected at original resolution: `docs/screenshots/dashboard-desktop-final.png`.
- Generated visual concept was unavailable: the image service failed once with a network error and the bounded retry did not complete. Visual QA therefore used the frozen written design specification plus rendered desktop and mobile screenshots.

## Security and release scan

- Forbidden runtime imports/calls in `src/longtask_studio`: 0 matches for subprocess, socket, HTTP clients, shell execution, `eval`, `exec`, dynamic import, or built-in compile.
- Known secret signatures: 0 files.
- Sensitive filenames: 0.
- External symbolic links: 0.
- Upstream exact duplicate hashes: 1, the intentionally preserved MIT license only.
- Upstream license copy: byte-for-byte match.
- Task example: valid JSON.
- Release tree before this receipt: 29 files; this receipt brings the final intended release tree to 30 files.

The scanner is pattern-based and complements, rather than replaces, a future independent security review.
