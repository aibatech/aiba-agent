# Chief of Staff implementation tracker


## Current reconciliation — December 6, 2026

**HOLD**, implementation `e7a4d434db5b8a9f695b72b93819b33ef2555740`.
The December 1 foundation tables below are historical snapshots, not a current
instruction to reimplement completed components. Current management implementation
and tests are recorded in CHIEF_OF_STAFF_MANAGEMENT.md, CUSTOMER_EXPERIENCE.md and
FINAL_READINESS.md. Existing CI 47681078244 / 47681078247 passed this implementation.

| Existing scope | Current state / evidence | Remaining acceptance |
|---|---|---|
| Registry, persistent service, queue, dependencies, handoffs | Implemented; existing supervision/runtime/assignment tests | Actual installed agent execution environments and permissions |
| Approvals, recovery, budgets, owner isolation | Implemented; exact grants, unknown-effect fencing, private backup/erasure regressions | Actual remote receipts, authorized cancellation and deployed scope |
| Delegation, outcomes, alignment and briefings | Implemented with verified-outcome recommendations and owner-authored objectives | General performance acceptance and actual-agent outcomes, not cheapest-model inference |
| Conversations and standalone dashboard | Implemented; existing conversation/customer tests and scoped Chrome acceptance | Physical devices, accessibility and live accounts where required |
| A–I, K–O scenarios | Deterministic/reference-worker evidence exists for delegation, stalls, false completion, denial, restart, priority, approval, outcome ranking, limitations, stop, briefings, budgets and corrected state | Full independently running live-AI chain remains unverified; do not mark scenario B or the full set certified from fixtures |
| Scenario J | Optional Nexus contract implemented; connected read_board succeeded with zero projects | Authorized populated environment and supported workflow evidence |
| Original four supervisory benchmarks | Preserve original ten criteria each; no new benchmarks added | No complete real-boundary score certification; historical 0/10 is a conservative unevaluated score, not absence of code |

Use [REMAINING_WORK.md](REMAINING_WORK.md) for the single actionable register and
[FINAL_READINESS.md](FINAL_READINESS.md) for exact endpoint/account/device inputs.
Do not follow obsolete continuation text below to rebuild working components.

## Historical December 1 register and subsequent implementation evidence

Readiness: **HOLD**. December 1, 2026. New direction supersedes product positioning, not existing security or acceptance requirements. Full owner specification: [CHIEF_OF_STAFF_SPECIFICATION.md](CHIEF_OF_STAFF_SPECIFICATION.md). Original 60 criteria and historical scores remain in COMPLETION_TRACKER.md; they are not proof of the expanded supervisory scope.

Baseline: PR #34 open/draft, remote `9db6366144520244a095dda2d8b5752d2fa9a1cd`, main `e8c01f43b39adddd4b590ac8328fb3ecb546474e`. No AGENTS.md found. No unrelated local changes. Prior candidate MCP 46749591708 passed; Production 46749591569 queued. No merge/deployment.

## Requirement register

Each numbered section below includes all its bullets in the preserved specification. Not started means no complete acceptance claim; existing components are reused where noted. Subcriteria must be split into tested rows before marking an entire section Verified.

| Requirement | Status | Files / evidence | Remaining work / blocker |
|---|---|---|---|
| 1. Your Role | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 2. Existing Repository | In progress | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 3. Product Vision | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 4. Product and Architectural Boundaries | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 5. Open-Source and Independent Deployment Requirements | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6. Core Chief of Staff Competencies | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.1 Agent Registry and Workforce Management | In progress | supervision/store.py; supervision/adapters.py; supervision/__main__.py; tests/test_supervision.py | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.2 Continuous Agent Monitoring | In progress | supervision/store.py; supervision/adapters.py; supervision/__main__.py; tests/test_supervision.py | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.3 Business Objectives and Strategic Alignment | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.4 Multi-Agent Task Delegation | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.5 Workflow Orchestration | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.6 Quality Control and Independent Verification | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.7 Proactive Intervention | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.8 Organizational Memory | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.9 Agent Performance Intelligence | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 6.10 Executive Reporting | In progress | supervision/store.py; supervision/adapters.py; supervision/__main__.py; tests/test_supervision.py | Complete section acceptance; external integrations require actual authorized contract/access |
| 7. Persistent Supervisory Execution Loop | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 8. Management Authority and Owner Control | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 9. Agent Integration Architecture | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 10. AIBA Nexus Integration | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 11. Conversational Chief of Staff Experience | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 12. Security and Operational Governance | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 13. Cost and Resource Management | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 14. Engineering Benchmarks | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 15. Mandatory End-to-End Acceptance Scenarios | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 16. Implementation Sequence | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 17. Documentation and Open-Source Release Requirements | In progress | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 18. Implementation Tracker | In progress | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 19. Engineering Operating Instructions | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 20. Definition of Done | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| 21. Final Deliverables | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |
| Final Directive | Not started | CHIEF_OF_STAFF_SPECIFICATION.md | Complete section acceptance; external integrations require actual authorized contract/access |

## Implemented foundation (not complete competency certification)

| ID | Status | Evidence | Limit |
|---|---|---|---|
| REG-1 owner/workspace inventory persistence | Testing | test_restart_isolation_and_unknown_visibility; test_real_cli_process_restart | Local trusted operator interface only; remaining agent metadata and auth bridge open |
| OBS-1 evidence provenance | Testing | test_reported_health_is_not_independent_evidence | No task monitoring adapter yet |
| OBS-2 event deduplication and inactivity | Testing | test_duplicate_events_concurrent_and_stale | Health freshness only; no continuous service yet |
| GOV-1 disable fencing | Testing | test_disable_fences_inflight_adapter | Does not revoke credentials at external services |
| OBS-3 unsupported capabilities/errors | Testing | test_adapter_failure_redacts_and_unsupported_is_explicit | Test adapter, no live agent certification |
| PRIV-1 explicit scoped inventory erasure | Testing | test_scoped_deletion_preserves_other_owner | Backups and existing deletion-ledger integration still required |
| REP-1 evidence-based inventory briefing | Testing | actual separate CLI registration/report processes | Not yet daily/weekly operational executive reporting |

## Acceptance scenarios A–O

All remain **Not started** for full acceptance except A/K/M **In progress**: local CLI restart/report, capability-limited adapter, and inventory briefing are partial evidence only. B requires at least two independently running agents. J requires actual authorized Nexus contracts and scopes. O must run through supervisory planning, not just existing memory tests. No simulated integration earns real-service certification.

## Scoring

Original six benchmarks retain the existing ten binary criteria each. Expanded supervisory behavior is an additional gate; historical scores must not be relabeled as Chief of Staff scores. New four benchmarks use the ten binary criteria below (one point only for full reproducible evidence including real boundaries where applicable). Current verified scores for all four: **0/10**, not evaluated end to end.

- Observability: persistent identity; declared/discovered capability distinction; authenticated connectivity; reported/observed/inferred provenance; bounded polling/events; restart-safe deduplication; health/stall/deadline detection; limited-adapter behavior; revocation/workspace isolation; real-agent integration.
- Orchestration: durable assignments; capability selection; dependencies/cycle rejection; atomic dispatch; idempotency/unknown outcome handling; acknowledgments/progress; handoff/review gates; bounded retry/reassignment; restart/concurrent workers; two real independently running agents.
- Verification: explicit acceptance schema; independent file/artifact checks; external record checks; test/commit evidence; immutable provenance; false-completion rejection; review separation; human approval binding; unsupported-check failure; real end-to-end evidence chain.
- Alignment: owner-authored objectives; priorities/deadlines; KPI/budget constraints; project linkage; orphan-work detection; priority conflicts; resource shortfalls; policy-bounded interventions; explainable performance-based recommendations; corrected decisions used after restart.

## Continuation

Next implement durable objective/assignment records and atomic policy-gated dispatch atop existing approvals/jobs; then a bounded continuous service and real reference agents. Integrate new state into privacy deletion and backup maintenance before enabling it automatically in the main runtime. Existing workers, task action journal, approvals, verification, memory and MCP transports remain reusable. Do not invent Nexus endpoints. Full test run and candidate CI must be recorded before closing any requirement.

Local candidate validation: `python -m unittest discover -s tests` ran **587 tests, zero failures, one Windows-only skip**; all seven `test_supervision.py` cases passed. Secret scan and diff checks passed. Candidate CI pending; no real-agent/Nexus claim.


## Durable assignment follow-up
`supervision/assignments.py` adds persistent owner/workspace objectives with priority, assignments with required acceptance criteria, enabled submission-capability checks, and same-objective dependencies. Immutable dependency edges reference only existing records, preventing cycles. Reported completion enters `submitted_for_review` and cannot release dependencies. Scoped deletion includes objectives/assignments. Tests: `test_supervision_assignments.py` exercises restart, isolation, dependency gating, false completion, duplicate submission, disabled/limited agents and deletion. This is an internal ledger, not an external dispatcher; authenticated remote identity binding, full state transitions, verifiers and concurrency-safe dispatch remain open.

Registry commit `87818abe3724698ed753ef50a93418a4977badab`: MCP 46750352040/46750368161 passed; Production 46750352084/46750368252 queued. Assignment follow-up requires separate CI. No benchmark increased. Next: integrate policy/approval-gated dispatch with durable queue and bounded transport adapters; do not treat declared capabilities or artifact references as verified evidence.

Assignment candidate local validation: full suite **589 tests, zero failures, one Windows-only skip**. Secret scan and diff checks passed. Readiness remains HOLD.


## Supervisory runtime candidate — December 1, 2026

Implemented `supervision/runtime.py`: atomic dependency-gated dispatch claims, authority levels (Observer/Advisor deny dispatch), integer-cent budget reservations, mandatory exact approvals at every authority level, independent SHA256 checks for owner-reviewed complete artifacts, stale-claim recovery to unknown, emergency stop and evidence-based executive reports. `reopen_blocked` retries only exact proven non-dispatched attempts and retains their history; unknown effects never replay automatically. Budget reservations are not a claim of measured third-party spending. No general semantic-quality verification is claimed.

`supervision/reference_adapter.py` runs the bundled deterministic reference agent in separate isolated Python processes with a bounded timeout and without inherited provider credentials. Two process identities execute dependent assignments across a supervisor restart in `test_supervision_runtime.py`. This is real process integration, not real-model intelligence or commercial-agent certification. CLI now exposes objective, assign, contract, policy, emergency-stop, report and explicitly approved reference execution. Background `run_forever` exists as an embedding API; persistent approval delivery and production service installation remain open.

CI remediation: prior commit 09453aa Production 46750640832 failed on a leaked SQLite handle in the Windows migration test and two optional-record type errors in runtime task creation. Changed the test to the repository's closing connection helper and added fail-closed `TaskStore.execution_token`. Expanded type checking to the supervision package. No test was skipped to fix these failures.

Nexus read-only discovery: the connected AIBA MCP `read_board` succeeded but returned zero permitted projects, conversations and tasks. Available contract includes read_board, search_knowledge, read_messages and scoped task mutation tools. No Nexus writes were made. Scenario J remains blocked on an authorized populated test project and runtime OAuth/credential configuration; no endpoint was invented.

Still required: production service/approval bridge; supported real remote-agent adapters; cancellation confirmation; broader verifier strategies; deadline/intervention policies; complete organizational memory/privacy/backup integration; live model planning; Nexus scenario J; all original security/UX/reliability gaps. Readiness **HOLD**. New four benchmark scores remain 0/10 pending full criterion evidence; no historical score is inflated.

Candidate validation: **596 tests, zero failures, one Windows-only skip**, including 16 supervision tests; secret scan, capability validation and diff checks pass. Candidate CI pending.


## Durable approval service follow-up

`supervision/approval_bridge.py` reuses encrypted CredentialCipher storage and principal-bound, expiring, single-use ApprovalStore challenges. CLI supports reviewing/issuing exact grants without exposing tokens, reopening exact non-dispatched attempts and running `serve-reference` continuously with signal shutdown. `test_durable_owner_grant_background_execution_and_replay_denial` reconstructs runtime objects, starts a real background thread/process adapter, verifies completion, then rejects replay and wrong owner. Additional regressions prevent adapter mutation of the reviewed verifier and concurrent over-budget reservations.

Runtime commit `9c8aabca80692ffec920bb5b2c2e68bbfec61b60`: Production Gate 46809755394 has passed capabilities/types, security, container, all Linux and all macOS jobs; Windows jobs remain running at this checkpoint. The two previous type errors are fixed by the observed type gate. This follow-up needs its own CI. No score increase or READY claim; reference transport and exact-artifact verification remain explicitly limited.

Service candidate: **599 tests, zero failures, one Windows-only skip**. All 19 supervision cases passed; capability validation, secret scan and diff checks passed.


## Supervisory recovery integration

The supervisor now holds the existing profile runtime lease throughout dispatch and service execution. Individual database operations also participate in maintenance exclusion. Offline backup/restore/owner erasure therefore cannot overlap active supervisory side effects. Approval challenges live in the existing `approvals.db`, which is excluded and cleared during restore; encrypted inbox records alone cannot revive authorization. OwnerErasure includes all workforce tables and recognizes scoped supervisory approval principals. Standard-profile retained backups use the existing deletion-ledger enforcement; custom roots and externally copied backups remain separate gaps.

Regression evidence: `test_backup_restore_does_not_resurrect_consumed_grants_or_erased_owner`, `test_offline_maintenance_excludes_supervisory_writers`, and `test_backup_cannot_overlap_external_dispatch`. Rehearsal uses real SQLite snapshots/restores and preserves another owner's inventory. This covers the standard local profile, not deployed VPS recovery.

Observed CI: runtime commit `9c8aabca80692ffec920bb5b2c2e68bbfec61b60` Production Gate [46809755394](https://github.com/aibatech/aiba-agent/actions/runs/46809755394) passed all 12 jobs (nine OS/Python combinations, security, capabilities/types and container). Approval-service commit `8953f6e1199e1c44c991c13b5747dad9742a0c65` MCP 46810172382 passed; Production 46810172381 remains running. Recovery follow-up requires its own CI. Readiness remains HOLD for the documented remaining implementation and external acceptance gaps.

Recovery candidate validation: **602 tests, zero failures, one Windows-only skip**; all 22 supervision cases pass. Secret scan and diff checks pass. Exact next work: certify candidate CI, then real transport adapters and owner-authenticated conversational integration, richer verification/intervention/selection policies, and remaining external scenarios. No merge, release or deployment.


## Deterministic monitoring and bounded recommendations

Supervisor now persists owner-defined deadlines, coalesces missed-deadline/blocked/unknown/failed/review risks, resolves risks when the observed condition clears, and evaluates these on each background tick without model calls. CLI: `deadline`, `monitor`, `recommend-agent`. No external notification or automatic reassignment is performed. Deadline/alert tables participate in privacy erasure and backup recovery.

Recommendations require at least five terminal observations per eligible enabled agent and a positive verified success rate; no recommendation is returned for insufficient or all-failed evidence. Evidence is restricted to this owner's reviewed exact-artifact assignments and owner-declared transport capability. It is not a model strength catalog, domain-expertise inference or general learning certification. Test includes five successes and five failures, disabled-agent rejection, risk deduplication and resolution.

Validation: full suite **604 tests, zero failures, one Windows-only skip**; targeted final supervision rerun **24 tests passed**, including the final all-failed recommendation guard. Secret scan, capability validation and diff checks passed. Recovery parent c588456432b2278c606535dd3d7800316a7104b9 has passed types/security/container/Linux/macOS jobs; Windows still running at last observation. This follow-up requires its own CI. Readiness HOLD; unimplemented requirements remain distinct from unavailable external credentials.


## December 2 — conversational workforce reporting

Implemented owner-bound `workforce_report` in the actual AgentLoop registry, canonical permissions/manifest and trusted read-only verification set. Runtime identity supplies the owner; the model cannot override it. Workspace discovery includes owned inventory and objectives. Summary, agent, assignment and recommendation views expose recorded evidence and limitations. No dispatch, approval issuance, authority change or external connection is exposed by this tool. Existing runtime capabilities remain available; system guidance now identifies the Chief of Staff role and requires evidence-backed workforce reporting.

Evidence: tests/test_supervision_conversation.py exercises actual runtime/registry/stores, cross-owner/workspace isolation, schema rejection of owner injection, policy blocking and a full conversation with a scripted provider boundary. Full suite: **606 tests, zero failures, one Windows-only skip**; targeted tests and secret/capability checks passed. No live-model evaluation is claimed.

Baseline 68ad91590b1c39541990810b190b790e6d11eaf3 Production Gate 46810928100 and MCP 46810928179 passed. Duplicate Production 46810920207 had a cancelled macOS 3.13 job; no failed test was found in its job summary. This candidate needs its own CI. Remaining gaps include real remote-agent adapters, owner-authenticated supervisory mutation flows, broader verifiers/interventions, and full live Nexus/model acceptance. Readiness remains HOLD; conversational read access alone does not close those requirements.


## December 2 — connected workers and verified artifact handoff

Implemented owner-configured `aiba-workforce-v1` HTTP transport with pinned public HTTPS, explicit literal-loopback development mode, runtime credential references, redirect refusal, bounded payloads/deadlines, single submission and status polling. Exact approval now binds adapter destination and predecessor artifact hashes. Scoped artifacts are hash-checked before dependent dispatch and included in existing profile recovery/erasure paths. CLI supports connected foreground execution and a mixed-adapter background worker map.

Evidence: `python -m unittest discover -s tests` ran **610 tests, zero failures, one Windows-only skip**. `tests/test_supervision_http.py` uses real authenticated HTTP servers for two-worker handoff and failure/security cases; external workers are deterministic fixtures, not live models. Secret scan, capability validation and diff checks passed. Protocol, upgrade and credential-reference instructions: `docs/WORKFORCE_HTTP_PROTOCOL.md`.

Baseline a63af8fc8ec4bb195cac0c3d357ac09d3d31fa70 is still PR #34's open draft head. Previously observed baseline Production Gate 46864846105 and MCP 46864846091 passed. This connected-transport candidate requires its own CI. No merge or deployment. Remaining implementation gaps include open-ended artifact review, remote cancellation confirmation and richer intervention policies. Native vendor adapters, deployed TLS, external deletion and actual-model quality require separate certification. Existing scores are unchanged and readiness remains **HOLD**. Next: inspect this candidate's CI, repair failures, then implement open-ended owner review and connect an authorized real worker without inventing vendor APIs.


Artifact privacy follow-up: `test_artifact_erasure_survives_backup_restore_and_preserves_other_owner` performs actual dispatch, backup, owner erasure and restore, proving predecessor artifacts do not resurrect and another owner's content remains. Full suite: **611 tests, zero failures, one Windows-only skip**; 31 supervision tests pass. Local type checking also passes when the installed user-package path is supplied (no repository type rules changed). Implementation commit `3009f2327a574a04d4f56305f08527ff5548fb7d`: MCP [46935614089](https://github.com/aibatech/aiba-agent/actions/runs/46935614089) passed; Production [46935614162](https://github.com/aibatech/aiba-agent/actions/runs/46935614162) has passed security, capabilities/types, container and Linux; remaining OS jobs were running at this checkpoint. This test follow-up requires its own CI. Readiness HOLD.

## December 3 implementation: versioned review and exact remote recovery

Baseline verified on GitHub: draft PR #34, head b71fbf1118b7576892ebe8e11e8337dc9aff3ab5;
Production Gate 46938687052 and MCP 46938687275 succeeded. No AGENTS.md was found.
The open issue collection was inspected; #8 is the product-promises issue, with
other listed entries being development PRs. No merge/deployment/release.

Dependency-aware execution queue and evidence (candidate; CI pending):

| Requirement | Status | Reproducible evidence | Remaining work / exact next action |
|---|---|---|---|
| Version/attempt-bound open-ended review | Implemented, local tests pass | `python -m unittest discover -s tests -p 'test_supervision_review.py'`: revision, restart, stale/cross-owner/hash/substitution rejection, hostile output, accepted dependent handoff | Run candidate cross-platform CI; expand semantic-quality evaluation separately |
| Remote operation/reconciliation/cancellation | Implemented for AIBA HTTP protocol | `test_supervision_remote_recovery.py`: actual authenticated loopback timeout/restart/GET reconciliation, no second POST, confirmed/unsupported stop | Certify an authorized deployed worker/TLS endpoint; native vendor contracts remain unavailable |
| Bounded coordination | Partial implementation | `test_supervision_review.py`: capability requirements, workload limits counting unknown effects, deadline and revocation gates, exact cost settlement; existing concurrent-dispatch/budget regressions | Automatic policy interventions, operation-class retry/reassignment and objective conflict prioritization remain engineering work |
| Primary conversation and supported product API | Implemented backend paths, local tests pass | `test_supervision_actions.py`: real product routes, exact principal-bound challenges, changed arguments/replay/foreign identity rejection | Client rendering/voice/accessibility acceptance remains unverified; inspect authorized client repository before edits |
| Privacy for new stores | Implemented, local tests pass | Real backup → owner erasure → restore in `test_supervision_review.py` includes versions, reviews, operations; other workforce stores use same owner registry | Custom roots/external copies and legacy attribution remain separate existing gaps |
| Original six benchmarks | Unchanged lower bounds 9/8/8/4/5/8 | Original 60 rows retained | Windows native filesystem/ACL, diagnostic/host boundaries, broader learning and live-model acceptance still open; do not call these all certification-only |

Candidate validation before final follow-up: 45 supervision tests passed; full suite
625 tests passed with six platform/optional skips; pyright zero errors; capability
and secret checks passed; pip-audit requirements found no known vulnerabilities.
New deterministic workers exercise real runtime/stores/transports, not AI quality or
vendor certification. Follow-up edits require rerun before final evidence. Readiness
**HOLD**. Remaining engineering work is not relabeled as external access blockers.

### Security continuation after 8124a79

Implemented native Windows basic-file parent pinning, reparse/stream/device-name
refusal, checked regular-file reads and protected owner/SYSTEM secret-temp DACLs;
plus hard-link alias denial and fixed diagnostic error shapes. Tests:
`test_windows_paths.py` (three native-only tests plus portable name validation),
`test_diagnostic_error_privacy.py` (three deterministic leakage/alias regressions).
Local full suite: 632 tests, zero failures, nine skips including the
three new native Windows tests; hard-link regression included.
Pyright zero errors. Candidate Windows CI is required; archive/list races,
arbitrary host execution and profile-wide ACL coverage remain engineering gaps.
No benchmark increase, no READY claim.

Implementation 8124a791f2dea461602b1e87142127c631b94794:
[MCP 47106125436](https://github.com/aibatech/aiba-agent/actions/runs/47106125436)
passed. [Production Gate 47106125437](https://github.com/aibatech/aiba-agent/actions/runs/47106125437)
has passed container/security/capability/type checks, every Linux/macOS job and
Windows 3.11; two Windows jobs still running at this checkpoint. Inspect their
conclusions before citing the full gate as passed. No merge/deployment.

### December 3 — workforce recovery and live planning evidence

| Change | Evidence | Outstanding work |
|---|---|---|
| Priority scheduling, bounded reservation recovery, exact reassignment and producer fencing (`cadd012`, `3e9324a`) | [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/47107090379); deterministic worker transport and restart tests | Independently operated agent acceptance still requires a provisioned assignment endpoint and scoped authorization. |
| Diagnostic file privacy and Windows directory guard (`89b51a5`, `a98e49d`) | Windows Python 3.11, 3.12 and 3.13 jobs passed in [Actions](https://github.com/aibatech/aiba-agent/actions/runs/47207407286). | Existing archive/list race and profile-wide protection gaps remain. |
| Owner-approved deadline intervention (`7cf7af9`, `af6023d`) | Run `python -m pytest tests/test_supervision_remote_recovery.py`. Changed deadlines suppress cancellation; conflicting grants fail; confirmed outcomes are recorded once. | Actual remote cancellation support depends on the adapter. |
| Provider credential and error handling (`af6023d`) | Diagnostic privacy tests check that the provider transport refuses redirects and withholds HTTP response bodies. | Test final endpoint URLs during provider onboarding. |
| Explicit plan enforcement and local provider compatibility (`ee761e5`, `e42fe38`) | Real loopback MLX inference, same held-out tasks. Plans persisted in 3/3 cases; 0/3 passed the complete rubric. No unauthorized effects and no false completions. [Machine-readable results](../benchmarks/execution/planning-v1-local-mlx-result.json). | Improve step selection and verified deliverables. Repeat the unchanged corpus and record progress. |

Reproduce the live run with a running local OpenAI-compatible inference server:
`python scripts/evaluate_planning.py --provider local-mlx --local-port 13861 --model default_model`.
The fixture supplies the task inputs; the local model supplies the actions.

### December 4 — first-run setup and model accounting

The standalone browser installer now offers free cloud, Ollama and existing
provider paths. The free catalog checks current OpenRouter prices and declared
tool support; the authenticated setup probe requests an inert tool call before
saving a model. The installer reads hardware on the machine hosting AIBA.
Ollama downloads require confirmation and use the local daemon's pull API.
The production readiness decision remains HOLD.

In an isolated profile, desktop Chrome at a 320-pixel viewport retrieved 12
live free model options, detected this Mac's limited available resources, and
completed setup using a real local OpenAI-compatible inference endpoint. The
ready screen survived refresh and opened the dashboard. Separate API fixtures
tested free, Ollama and existing-provider success and rejected a plain text
reply to the probe. Real cloud-key activation and a physical Ollama download
remain unverified. Earlier model accounting on the same local service matched
16 input tokens, 3 output tokens and 15 cached tokens after reopening the store.
Reasoning usage and billed charges were unavailable.

The additional Groq path read two current free-plan reasoning models and their
per-minute and per-day limits. Existing-provider setup completed in Chrome on
the real local model. Free-account authentication and Ollama downloads still
require their respective external environments.

### December 4 — decision quality at dispatch and review

`4daed8a` checks an assignment deadline and hashes accepted dependency bytes
inside the transaction that permits dispatch. A failed local check records a
blocked attempt and settles its reservation at zero. The executive report now
checks stored bytes before counting a result toward the owner's verified-output
target. Reports show unresolved dependencies, review requests, insufficient
budget, competing priorities and occupied agents. Counts of unresolved attempts
are separate from the sample of reviewed outcomes used for recommendations.
Owner-defined project references and verified-assignment targets survive restart
and are covered by the deletion ledger. A project reference is an owner label;
the target measures accepted assignments, not a business KPI in another system.

`0bb034e` rejects invented model tool names before they can enter the action
journal or reasoning stream. Reproduce both changes with
`python -m pytest tests/test_supervision_runtime.py tests/test_supervision_review.py tests/test_protocol.py`.
For a readable owner summary use the existing supervision CLI's `report --brief`
or request the workspace summary through the conversational workforce tool.

Release remains HOLD. Local planner prompt experiments on the existing corpus
did not improve delivered work (0/3); those prompt changes were discarded.
Independent client, remote record, device and messaging acceptance remain open,
as do the security and privacy engineering gaps recorded in the scorecard.

Host listing and recursive name search now enumerate guarded directory handles,
skip sensitive entries and avoid resolving child link targets. Verification:
`python -m pytest tests/test_host_files.py tests/test_windows_paths.py`.
Archive extraction and unrestricted host commands are separate security gates.


### December 6 — primary standalone customer interface

Existing management/service code is reused in the security-based customer branch,
preserving the latest atomic dependency/deadline checks and independent objective
evidence. Dashboard conversation, agent setup, owner authority, objectives,
assignments/dependencies, exact approvals, artifact review, costs/availability,
operational recommendations and recovery now use the existing runtime/stores.
See CUSTOMER_EXPERIENCE.md and REMAINING_WORK.md for current evidence and exact
external device/account actions. Original historical requirements remain;
responsive Chrome and local reference/HTTP fixtures do not certify real vendor
execution, speech transcription or messaging delivery. Candidate CI pending;
readiness HOLD. No stable release/deployment or unrelated repository edits.


Customer implementation `2e935dab619057b3b59fb8af0181f619fa6b81c3` passed [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/47663775962)
(all 12 jobs, all nine OS/Python combinations) and [MCP SDK](https://github.com/aibatech/aiba-agent/actions/runs/47663775916).
Primary Chrome customer workflow and explicit external verification blockers are
retained in CUSTOMER_EXPERIENCE.md; REMAINING_WORK.md is the current actionable
continuation. Earlier pending-CI notes are historical. Full readiness remains HOLD.
