# AIBA Agent — Permanent Development Instructions

Our objective is to complete the full AIBA Agent product vision as a competitive, secure, reliable, open-source AI Chief of Staff.

Do not reduce product functionality to accelerate release.

## Development rules

- Resume from the latest committed implementation.
- Read the relevant tracker entries and source files only.
- Reuse existing working functionality.
- Do not repeatedly audit the entire repository.
- Do not rewrite working components without a demonstrated reason.
- Implement requested functionality before producing extensive reports.
- Do not introduce new benchmarks, requirements, or unrelated architectural changes.
- Preserve all existing security and authorization controls.
- Run focused tests for affected functionality.
- Reuse existing tests and fixtures wherever possible.
- Add tests only when necessary to validate important new behavior or prevent regressions.
- Avoid repeated full-suite testing during development.
- Use existing CI for comprehensive cross-platform validation.
- Avoid repeated expensive live-model evaluations.
- Keep terminal output and development summaries concise.
- Commit completed implementation incrementally.

## Remaining-work register

Reconcile existing implementation trackers into one actionable remaining-work register without deleting historical evidence or reducing requirements.

Distinguish implemented functionality, unfinished engineering, verification requirements, and external owner-dependent blockers.

Do not repeatedly revisit completed requirements unless a defect or affected dependency requires it.

## Session continuity

When approaching a usage limit, commit safe completed work and record the exact next implementation step.

Every session must prioritize tangible engineering progress.

## Release authorization

Do not merge, publish, or deploy a stable release without owner authorization.
