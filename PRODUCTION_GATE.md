# AIBA Agent production gate

## Current release decision — December 6, 2026

**HOLD — NOT PRODUCTION CERTIFIED.** Exact implementation:
`e7a4d434db5b8a9f695b72b93819b33ef2555740`.
[FINAL_READINESS.md](docs/FINAL_READINESS.md) reconciles the gate with retained
machine reports in `docs/certification/readiness-e7a4d43/` and the single actionable
[remaining-work register](docs/REMAINING_WORK.md).
Production 47681078244 passed all 12 jobs; MCP 47681078247 passed. The existing
one-hour health soak 47680320443 passed with zero errors; updater-only subsequent
changes do not invalidate that scoped workload evidence. Unsigned isolated upgrade,
erasure-preserving restore and compatible fresh-root rollback passed.

Remaining requirements include unfinished outcome verification/learning acceptance,
actual owner native signing/notarization and publisher trust provisioning (R10
engineering is implemented in 20354fe; see docs/R10_RELEASE.md),
specific clean OS targets, live providers/agents, physical client/messaging evidence,
and deployed restore/monitoring/alert delivery. These are separated into engineering,
verification and exact owner dependencies in the readiness record. Current source
ZIP/checksums are review artifacts, not signed production installers. No stable
merge, tag, publication or deployment has occurred or is authorized.

Earlier gate entries below remain historical evidence; stale pending jobs or older
repair lists are not current instructions to rerun/rewrite completed requirements.

Latest verified scores (December 1): **9 / 8 / 8 / 4 / 5 / 8**, in benchmark order. See the current checkpoint at the end; earlier dated entries are historical.

No item may be marked passed without retained machine-readable evidence. “Automated” means the gate exists; it does not mean an unexecuted external test passed.

| Gate | Command or evidence | Release requirement |
|---|---|---|
| Unit and concurrency | `python -m unittest discover -s tests` | All pass |
| Clean OS installation | `python scripts/certify_install.py` on Windows 11 x86-64, macOS Apple silicon, Ubuntu LTS x86-64 | Certification JSON from every target |
| Docker/VPS | CI container job and deployed `/ready` | Pass |
| Live providers | Manually authorized `live-providers.yml` | Every advertised provider passes; API spend approved |
| Load | `python tests/load_test.py --requests 1000 --concurrency 25` | Zero errors, p95 at most 500 ms on `/health` |
| Soak | `python tests/load_test.py --duration 3600 --concurrency 10` | Zero errors or leaks |
| Security | dependency audit, Bandit, secret scan, container scan | No unresolved high or critical finding |
| Database upgrade | migration tests and `python main.py --migrate` | Target versions and integrity pass |
| Backup/restore | v1.3 round-trip tests plus deployment restore drill | Verified restore and safety backup |
| Observability | `/ready`, authenticated `/metrics`, crash ID drill | Metrics scraped and alert receiver tested |
| Signed release | tagged-release workflow | Valid Windows/macOS signatures, provenance, SHA-256 |
| Skills/adapters | Individual compatibility certification | Only certified formats/adapters advertised |

## External evidence still required

Clean Windows/macOS computers or hosted runners must execute the certification workflow. Live API tests require owner-authorized provider secrets and incur provider usage. Authenticode and Apple Developer Installer identities must be supplied by AIBA Technologies. These gates cannot be honestly completed in a Linux development container.

## Release decision

A stable tag is permitted only when every required job passes and `certification/RELEASE_CANDIDATE.json` names the exact commit, artifact SHA-256, target environments, provider test results, open security findings, rollback result, and approver. Missing evidence means Beta or Release Candidate—not Production Certified.

## 2026-10-15 engineering remediation evidence

The inspected PR #34 head was `4f1ea2222dc45682041c711d4ad0d63531349829`; no newer commits existed at inspection. Default branch was `e8c01f43b39adddd4b590ac8328fb3ecb546474e`. PR remains draft and must not be merged or deployed without owner approval.

- Baseline: 428 unit tests, 8 optional-dependency skips on Linux.
- Baseline [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38680119058): Windows 3.11/3.12 failed secret-copy cleanup; the unsupported `fchmod` path left a descriptor open. Fixed with platform-aware permission handling inside the closing file context.
- First implementation commit: `d0d8a94716dbdfd01c7906533aa9a2db564a4470`. [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38681108541): all nine OS/Python jobs, security and container passed. Capability Pyright failed on a new ContextVar annotation; the follow-up explicitly types the outcome context. Earlier green jobs do not certify a later SHA.
- Local Pyright 1.1.411: zero errors. Bandit high-severity scan: passed. `pip-audit --strict -r requirements.txt`: no known vulnerabilities. Capability validator and secret scanner passed.
- Retained local reports: `docs/certification/`. Short real HTTP load: 12,350 successful requests, zero errors, 25 concurrent clients, p95 77.96 ms. **Not** the required one-hour soak or a model/task latency benchmark.
- New deterministic integrated scenarios: `tests/test_mission_e2e.py`, `test_skill_lifecycle.py`, `test_memory_recovery_acceptance.py`, `test_approval_replay.py`, `test_execution_recovery_acceptance.py`. Scripted providers/mocked accounts are labeled; no live-provider certification claimed.

See `BENCHMARK_SCORECARD.md` for all sixty requirements and the scoring rubric; `docs/INSTALL_UPGRADE_RC.md` for installation, the breaking approval contract, migration and rollback. Remaining implementation gaps include semantic retrieval, conflict resolution, full owner erasure, outcome-based learning measurement, scheduler crash/idempotency guarantees, filesystem race protection, and comprehensive log/injection threat tests. External gates include client/voice/accessibility/messaging devices, live providers, deployed VPS restoration, a one-hour leak-monitored soak and signed artifacts.

**Decision: NOT FULLY CERTIFIED.** This work is an engineering candidate, not authorization for a stable release. Do not interpret a local JSON `certified: true` as six-benchmark certification.

## Final observed implementation CI

Implementation `42fcc78fb459d939bf914f1084110c428305f25a`: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38681728084) **passed all 12 jobs**, including nine OS/Python matrix jobs, security, container and capability checks. [MCP Integration](https://github.com/aibatech/aiba-agent/actions/runs/38681728190) **passed**. Retained job identifiers are in `docs/certification/ci-summary.json`. Local optional-dependency run: 442 tests, one platform-specific skip (`test_windows_permissions_not_faked`, intentionally off-POSIX only). No missing dependency was silently counted as live certification. These results do not close the remaining code and external gates.

Final schema follow-up: nested object optional/unknown-property regression and authenticated skill review/install/rate-limit tests pass. Final local run: 444 tests, 3 optional/platform skips. The retained CI snapshot names its exact implementation SHA; it must not be silently interpreted as a later commit result.

## Additional remediation evidence — 2026-10-15

Local suite: **455 tests, 3 skips, zero failures** (`python -m unittest discover -s tests`). Implemented optional local semantic retrieval/cache, bounded hybrid context, explicit owner-scoped fact supersession/history, full-profile backup with verified staging and caught-failure rollback, durable scheduled-occurrence deduplication, worker heartbeat/claim fencing and periodic stale recovery. Removed raw tool errors from registry audit and raw output/response/error previews from reasoning telemetry; nested lists now receive credential-key redaction.

New regression modules: test_memory_semantics.py, test_full_profile_backup.py, test_scheduler_reliability.py; expanded test_protocol.py and test_registry_redaction.py. The semantic fixture is deterministic, not a real-model quality certification. Backup restores do not erase extra files or provide multi-file power-loss atomicity. External action replay still requires reconciliation. Latest code requires new CI evidence; earlier green runs do not certify these changes. Scores: Memory 6, Execution 6, Learning 6, Security 4, UX 5, Reliability 7. **Not fully certified; not approved for production deployment.**

Follow-up: local suite now **458 tests, 3 skips, zero failures**. Added POSIX descriptor-relative host read/write/delete, bounded reads and atomic replacement writes; adversarial ancestor-swap and hard-link regression tests pass. Windows keeps atomic writes and bounded reads, but equivalent descriptor-relative race guarantees are not certified. Fixed backup failure-injection test to compare canonical paths on macOS and Windows; no test was skipped to bypass the failure.

### Verified CI and discovery correction

Implementation `7d659ab8c88d2b51c080c2553547c6095a688360`: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38733650290) passed all 12 jobs (nine OS/Python combinations, security, capabilities/types and container). [MCP SDK integration](https://github.com/aibatech/aiba-agent/actions/runs/38733650315) passed.

Final discovery correction adds eight existing function-style tests to unittest discovery. They previously were not executed by that runner. Their default-permission check exposed enabled host-file defaults; host file tools now require owner opt-in as well as exact approval. The corrected local suite ran **466 tests, zero failures, nine skips** in the base runtime (optional API/MCP dependencies unavailable after environment reset). Earlier 458-test run used API dependencies and skipped three. New CI is required for this final correction; no optional capability is claimed tested merely because its test skipped.

## Continued implementation (post-e034db8)

472 local tests, zero failures, nine optional/platform skips. New tests cover false-positive write claims, read-back/absence postconditions, scoped erasure with restore suppression, confirmation mismatch, confidential reflection retention, skill failure propagation and inherited blocked tools. Earlier final e034db8 CI passed: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38788437418), [MCP](https://github.com/aibatech/aiba-agent/actions/runs/38788437357). New code requires its own CI.

Isolated Runtime Soak workflow now executes 3600 seconds of HTTP load with Linux process RSS sampling and a 64 MiB post-warmup growth budget. Passing it supports only the health-endpoint workload, not live model tasks or a universal absence-of-leaks claim. No result is asserted until the workflow completes.

## Retained one-hour soak and continued learning/privacy work

Commit 68dcd8d passed [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38792898735), [MCP](https://github.com/aibatech/aiba-agent/actions/runs/38792898605), and [Isolated Runtime Soak](https://github.com/aibatech/aiba-agent/actions/runs/38792886989). Retained full RSS samples: docs/certification/runtime-soak-68dcd8d.json. Results: 3600.06 seconds; 4,223,100 successes; zero errors; p95 30 ms; 884,736-byte post-warmup RSS growth. Artifact SHA-256: 63321abeee4e1c59d7bfe585ae3c91071079f05079b44a5a9f1e26eb4644776d. This is an HTTP health-workload gate, not a model throughput claim.

Further implementation adds owner-scoped skill outcome history/comparison and authenticated reporting; real matched-file workflow regression (3/3 baseline and candidate outcomes, tool calls reduced from 3 to 2); attributed profile/reflection/proposal deletion with restored-copy suppression; persisted step plans with incomplete-work gating. No automatic skill promotion or claim of general learning quality. Remaining criteria stay explicitly open in the scorecard.

## Diagnostic privacy, secret transfer and planned delegation

Verified parent c39eff6 passed [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/38850441114) and [MCP SDK integration](https://github.com/aibatech/aiba-agent/actions/runs/38850441123).

Further repairs withhold raw exception messages, source lines, request paths, free-form audit payload fields and unsupported object representations. Audit records retain action fingerprints. Secret transfer recognizes export/whitespace assignments, preserves quoted single-line values, refuses duplicate source assignments, multiline/malformed values and invalid UTF-8 before writing, and omits exception contents from errors. Planned legacy delegation now validates its plan index before dispatch and records progress/results through the same durable plan interface.

Validation: `python -m unittest discover -s tests`: 484 tests, zero failures, 10 optional/platform skips. Capability consistency and repository secret scan passed. Regression coverage includes tests/test_diagnostic_privacy.py, test_secret_admin.py and test_execution_plans.py. Tests use synthetic secrets and a headless screenshot fixture, not physical device certification. New implementation requires its own CI. Benchmark scores remain 6/6/7/4/5/8; arbitrary strings in unknown audit fields, external logs, full dotenv grammar, Windows ACL/race protection, live providers and client/hardware certification remain outside this evidence. No merge or deployment performed.

### Secret transfer descriptor hardening

Secret reads are limited to 1 MiB and regular files. POSIX source reads and destination read/atomic replacement now use pinned ancestor descriptors and no-follow opens; temporary files remain mode 0600. Regression tests reject replacement source symlinks, keep destination-parent swaps from redirecting secrets, and reject FIFOs without blocking. Windows retains the portable path implementation and does not inherit the POSIX race guarantee. Full suite: 488 tests, zero failures, 10 optional/platform skips; repository secret scan and diff checks pass. Scores remain unchanged pending all acceptance criteria.

### Windows CI remediation and installer log privacy

Run 38875036187 caught CRLF double translation in secret-copy output on Windows. The implementation now normalizes input newlines before platform text writes; a byte-level CRLF regression runs on every OS. Headless/redirected setup also withholds the authentication URL instead of copying its bearer token into installer/CI logs; interactive local setup retains the sign-in link. Local suite: 490 tests, zero failures, 10 skips. This supersedes the failed 863c19a Windows result; replacement CI must pass before certification.

## October 26 security implementation pass

Baseline d638b5c was reverified live, PR #34 still open/unmerged, with Production Gate 38875615684 and MCP 38875615644 passing. Implemented incomplete principal/store fail-closed approval handling, immutable operation snapshots, background approval isolation, metadata-only model action events, argument-free registry/visible telemetry and non-echoing HTTP validation. Added tests/test_security_boundaries.py and the full 60-criterion docs/COMPLETION_TRACKER.md; dispatch and diagnostic scope inventory is docs/SECURITY_BOUNDARY_REVIEW.md.

Local validation: 498 tests, zero failures, 11 optional/platform skips; capability consistency, secret scan and diff checks pass. API validation regression requires API dependencies installed by CI; scripted hostile-source tests establish deterministic permission enforcement, not live-model injection resistance. Candidate CI must be verified after push. No scores increased; 6/6/7/4/5/8 remain historical verified lower bounds. NOT FULLY CERTIFIED. Windows native filesystem/ACL parity, broader event/metric schemas and private-history retention remain open implementation work.

Follow-up revocation fix: recheck capability availability and newly required approval immediately before tool dispatch. Regression test revokes the tool during the approval prompt and verifies zero handler calls. Local suite now 499 tests, zero failures, 11 skips. Initial security commit: 0cb28653996b2dcac815ca5cc827e181d1963bf6; initial candidate CI https://github.com/aibatech/aiba-agent/actions/runs/40309758527 (observe status; not presumed passed). Follow-up requires its own CI.

## October 26 memory and recovery implementation

Implemented runtime/profile/skill-root maintenance leases; offline backup/restore/erasure; interrupted-restore startup blocking and recovery; independent individual-memory deletion tombstones; explicit reviewed legacy attribution; full serialized-context budgets; conservative transient/credential retention; attributable conversation-review journal erasure. Added a versioned real-model evaluation corpus/harness. The real-model result is BLOCKED (semantic package and reviewed local model absent), not a synthetic pass.

Local full suite: 511 tests, zero failures, 11 optional/platform skips. Capability, secret-scan and diff checks pass. Recovery rehearsal uses disposable profiles, actual SQLite/files and a child process killed during restore; no customer data or deployment touched. Detailed contract and inventory: docs/MEMORY_PRIVACY_RECOVERY.md. Candidate CI must pass after push.

Memory follow-up: preserve suppression of superseded facts when a deleted current fact is removed from an older restored snapshot. The added regression proves obsolete facts do not become active again and unrelated reused IDs survive. macOS CI 40376069520 exposed a noncanonical test-path comparison that prevented the simulated process crash; the child now resolves its root before comparison. No test was skipped to bypass this failure. Local full suite: 512 tests, zero failures, 11 skips; dedicated memory maintenance suite: 13 tests, zero failures/skips. Initial implementation 87ee5f33c0fc8a11c37f21098ec943263905e06d; replacement candidate requires its own CI.

Windows CI remediation: runtime reader leases now use native LockFileEx shared locks; maintenance uses exclusive locks. The previous CRT lock rejected simultaneous runtime readers. A new cross-platform regression verifies shared reader coexistence and exclusion until the last reader closes. Certification failure output retains 20,000 characters so earlier failures are not hidden. Local full suite: 513 tests, zero failures, 11 skips; dedicated recovery suite: 14 tests, zero failures/skips. Candidate Windows evidence must be verified after push.

### October 28 execution/learning candidate

Implemented conservative job retry and stale-claim review, cooperative cancellation, persisted plan dispatch fencing, owner-bound resume/reconciliation, evidence-linked advisory workflow proposals, and failed-page retrieval handling. Added integrated runtime/registry/store/worker acceptance and matched wrong-content skill regression plus rollback. See `docs/EXECUTION_LEARNING_RECOVERY.md` and `docs/COMPLETION_TRACKER.md`. Verified benchmark lower bounds remain Memory 6, Execution 6, Learning 7, Security 4, UX 5, Reliability 8 out of 10. Live web/model/action-adapter and broader learning certification remain incomplete; release not fully certified.

Local execution/learning suite: `python -m unittest discover -s tests`, 521 tests, zero failures, 11 optional/platform skips. Eight integrated execution/learning acceptance tests pass. Capability consistency and secret scan pass. Candidate CI remains required; local evidence does not certify unavailable API dependencies or remote platforms.

Follow-up adapter/evidence candidate: 523 local tests, zero failures, 11 skips; ten integrated acceptance tests pass. Includes actual persisted adapter postconditions and runtime-generated proposal enrichment. Latest candidate CI must be checked separately from the passing memory prerequisite (Production Gate 40780456627, MCP 40780456617).


## October 31 implementation checkpoint

Current implementation: 755e0e34958600041ae633946932ea3381981d62, following ce6b3c8 (execution/learning), e1d97b8 (adapter postconditions), 46369df (memory-ID validation), and a3d1f87 (resumed progress identity). The Windows newline defect is fixed in the writer, preserving exact UTF-8 bytes rather than relaxing verification. Local full suite: **524 tests, zero failures/errors, 11 optional/platform skips**; targeted execution/learning, owner-isolation and phase-9 suites: 35 tests pass. Capability and secret checks pass.

Required implementation CI: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/41194842493), [MCP integration](https://github.com/aibatech/aiba-agent/actions/runs/41194842521). Consult these runs for their authoritative final outcomes; links identify this exact implementation. Retained local evidence: `docs/certification/execution-learning-755e0e3.json`. The earlier failure is retained at Production Gate 40782342557, and the passing earlier execution gate at 40781341870; those are not substitutes for the replacement candidate.

Continuation: verify both required candidate workflows and inspect any failures before changing scores. Remaining E1/E3/E8/E10 work is real-model planning quality, live web certification, adapter-specific external idempotency/reconciliation and domain verification beyond the supported local adapters. Remaining L1/L3/L10 work is broader matched intent/outcome evaluation and arbitrary host-execution/security-boundary certification. The actual runtime now feeds verified outcome evidence into advisory proposals; owner review still supplies executable arguments and exact installation approval. No general learning improvement is inferred from the three-case corpus. Benchmark lower bounds stay **6/6/7/4/5/8**. Not fully production certified; no merge, release or deployment performed.


## November 4 real memory and web evidence

Real semantic evaluation [41808473216](https://github.com/aibatech/aiba-agent/actions/runs/41808473216) passed on fec18e3a6579f5ddd75c3b341be5656e175ee779. Model: sentence-transformers/all-MiniLM-L6-v2, upstream revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41; sentence-transformers 5.7.0; local artifact fingerprint 50e8343fc190e2d36a0d27eb5e4067337d456554a47f43a0a2b9cca2476f5981. Existing corpus aiba-memory-v1 and original thresholds were unchanged: recall@3 1.0 (minimum 0.8), MRR@3 1.0 (minimum 0.7), zero owner leaks/stale hits/budget violations. Full seven-query report and file hashes: `docs/certification/semantic-memory-v1-real.json`. This is scoped retrieval evidence, not general model intelligence.

Actual public-page retrieval [41195846751](https://github.com/aibatech/aiba-agent/actions/runs/41195846751) passed on ab72b07: HTTP 200, nonempty text containing aiba-agent, actual transport without mocks. Search/research quality remains open. ab72b07 also passed Production Gate 41195850136 and MCP 41195850137. New transport pins validated public IPs and preserves original-host TLS validation; metric labels and product validation no longer duplicate arbitrary private inputs.

Current verified lower bounds: **Memory 9/10, Execution 6/10, Learning 7/10, Security 4/10, UX 5/10, Reliability 8/10**. Memory M3/M4 and M10 now meet their documented acceptance criteria; M7 full deletion contract remains incomplete. Other blockers remain in the requirement tracker. The model-preparation optional-import fix requires replacement candidate CI; semantic evaluation itself passed. Release is **not fully certified**. No merge/deployment/public release.

## November 4 implementation and certification checkpoint

Implementation commit: 269464fce3d0852cb390bf3d3dd468956e82e1d0, PR #34, branch hardening/mission-acceptance-gates. Local full suite: 534 tests run, zero failures/errors, 12 optional/platform skips. Secret scan, capability consistency and diff checks pass. Candidate [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/41809813717) and [MCP integration](https://github.com/aibatech/aiba-agent/actions/runs/41809813889) identify this implementation; final workflow outcomes must be checked directly.

Repairs include public HTTP destination pinning with original-host TLS verification, redirect/body bounds, closed metrics labels, generic product validation errors, and explicit audit metadata with hashed identifiers. Audit EventBus envelopes no longer collide with the positional event name and silently disappear. Audit consumer migration is documented; historical logs are retained unchanged.

Real semantic memory evaluation passed on the pinned all-MiniLM-L6-v2 model: recall@3=1.0, MRR@3=1.0, zero owner leaks/stale hits/budget violations on the unchanged seven-query v1 corpus. Original evidence: CI 41808473216, retained docs/certification/semantic-memory-v1-real.json; repeat CI 41809094413 passed. Actual public-page extraction CI 41195846751 passed; general research quality remains unverified. d9c6d77's capability failure (missing optional import) was fixed by declaring huggingface-hub in semantic/dev extras and installing dev in the type-check environment; replacement capability job 126504817892 passed, with no type-check suppression.

Verified lower bounds: Memory 9/10, Execution 6/10, Learning 7/10, Security 4/10, UX 5/10, Reliability 8/10. No other points added for partial repairs. Release remains NOT FULLY CERTIFIED. No merge, release or deployment performed.

Exact continuation: check candidate workflow outcomes; fix any failure first. Then address M7 owner-attributable source/legacy/backup deletion, S5/S7 Windows ACL and host path-race guarantees, S6/S8/S9 remaining diagnostic surfaces and hostile-content model evaluation, E1/E3/E8/E10 live planning/search and external adapter reconciliation/postconditions, L1/L3/L10 broader outcome-learning and host-security boundaries, and remaining client/device/voice, VPS/soak, live-provider and signed-release evidence. These include implementation gaps as well as unavailable certification; they are not all credential blockers. Preserve the original rubric and criterion rows.

## November 7 diagnostic continuation

Reverified PR34 open/draft at b59e72632cc9c9704bcd2fab2e139804cdccea0a, default baseline e8c01f43. Its Production Gate 41809927003 and MCP integration 41809927156 both passed. The preceding audit implementation gate 41809813717 also passed.

Further S6/S9 repairs: reasoning events discard arbitrary extension metadata, use a fixed public plan summary, validate numeric progress fields, and prevent extras from replacing sanitized fields or event kinds. Crash reports hash source/function names and bucket unknown exception types so dynamically generated names cannot leak private text. Adversarial tests execute a synthetic dynamically named function/exception and exercise every visible reasoning event kind. Task/tool identifiers in owner-visible reasoning remain application metadata; third-party diagnostics, host log permissions/retention and live model injection remain separate unverified scopes. Scores stay 9/6/7/4/5/8; not fully certified.

The November 7 full suite additionally exposed MCP result-status incompatibility in the locally installed SDK 1.29.0: its `isError` field was ignored by the SDK-2-oriented `is_error` reader, falsely reporting a declared failure as success. Both transports now use a shared fail-closed parser: boolean aliases are supported, any true alias means failure, and absent/nonboolean status is an error. The actual stdio fixture exercises success and declared failure; adversarial alias tests cover malformed/conflicting fields. This does not broaden advertised SDK support (the declared extra remains MCP >=2.1,<3); the supported SDK integration gate must also pass.

November 7 runner remediation: candidate 1413b05 passed MCP integration 42423139921 and capability/security/container/Linux jobs, but macOS jobs were cancelled before runner assignment. GitHub retired macos-14 on November 2 (https://github.blog/changelog/2026-10-01-github-actions-macos-14-runner-image-retirement/). Workflows now use the recommended pinned macos-15 image, retaining every Python version and every test. This changes the hosted certification target; historical macOS 14 evidence remains historical. Replacement cross-platform CI must pass before reporting green.

## November 8 privacy and workspace remediation

Baseline e647e03: Production Gate 42423350781 and MCP 42423350772 passed. M7/S3/S10: erasure confirmation now binds the canonical profile, typed row contents and dependent plans/vectors/supersessions, rather than counts alone; previews take the maintenance lease. Shared identities and malformed erasure ledgers are rejected. Explicit file/journal identity takes precedence over task inference; conflicting or malformed attribution is retained for review. Malformed legacy job payloads remain untouched without blocking correctly attributed deletion. Embeddings are explicitly erased even when older schemas lack cleanup triggers. Regression tests preserve other owners and reject stale content/plan/profile approvals.

S7/E4: workspace writes atomically replace entries rather than modifying shared inodes; reads/patches reject hard-linked files. POSIX read/write/patch/delete use no-follow pinned parent descriptors to reject post-validation symlink swaps. Replacement failures preserve the original and remove the temporary. Windows gets hard-link-safe atomic replacement but no new junction/ACL/parent-race guarantee. Archive/extraction/listing, arbitrary approved command execution, host tools and noncooperating filesystem writers still require their own review. These changes do not certify the whole filesystem boundary.

Scores remain Memory 9, Execution 6, Learning 7, Security 4, UX 5, Reliability 8. Complete owner-erasure scope and other original gaps remain in the requirement rows. No customer data modified; tests use disposable profiles. Candidate CI evidence must be checked after push; no merge/release/deployment.

November 8 execution follow-up (E10): actual AgentLoop host_write_file/host_delete_file registrations now carry trusted outcome verifiers. Writes require exact UTF-8 bytes through a bounded read-back; deletes require observed absence, with symlink entries not accepted as deleted. POSIX verification uses pinned parent descriptors. Host writes now use binary output to prevent Windows newline translation from violating exact-content checks. The integrated runtime/registry/approval test executes real host file actions in a disposable profile and rejects no-op success handlers. This does not certify other external action adapters or close Windows host path races.


## November 13 — resumable privacy and backup lifecycle

Implemented explicit content-bound source/export ownership review, attributed diagnostic JSONL deletion, retained-file inventory, owner-scoped retained-backup redaction, and interruption journals that block runtime/restore until recovery. Local format-2 snapshots are verified before and after redaction; other owners and shared skills remain. Unknown legacy/mixed files are never guessed. Independent attribution/deletion catalogs survive restore. Tests include actual child-process death and corrupt replacement rejection, not only mocked interruptions.

Evidence: `tests/test_privacy_backup_lifecycle.py` (9 tests); full suite: 557 tests, zero failures, one Windows-only skip; capability manifest, secret scan and diff checks passed. Local pyright was unavailable; required CI type checking remains mandatory. Scope/CLI/recovery: `docs/MEMORY_PRIVACY_RECOVERY.md`. Baseline remote commit `0f7a65a32e6e664540cb3c0f85a0c24f9a950063`, PR #34 open/draft; baseline Production Gate 42462812478 and MCP 42462812544 passed. New candidate CI is required; baseline green is not candidate certification.

Scores remain Memory 9, Execution 6, Learning 7, Security 4, UX 5, Reliability 8. M7/S10 now have implemented standard-profile sources/logs/local backup controls, but custom roots/external copies, retained unattributed data review and complete recovery scope still prevent full-account certification. No public release, merge or deployment. Next: verify candidate cross-platform CI, retain run links, then complete adapter-specific uncertain-outcome recovery and intent-aware learning cohorts; live provider/client/device/VPS/signing certification remains separately required. Release NOT FULLY CERTIFIED.


### November 13 implementation evidence and next candidate
Privacy implementation `e410b43c77d07d1565445b618ef87df31318291c` passed Production Gate [43346393311](https://github.com/aibatech/aiba-agent/actions/runs/43346393311) and MCP [43346393373](https://github.com/aibatech/aiba-agent/actions/runs/43346393373). Local tree matched the pushed tree.

Next implementation adds persistent authenticated owner feedback, explicit workflow intent cohorts, rejection-aware evidence selection and stale-evidence rejection at review/install after restart. Versioned learning corpus v1 passes locally: 9 verified outcomes, 3 exact cohorts, 0 cross-intent matches, 0 executable auto-proposals. Scripted provider boundary is explicit. Five new regression tests cover feedback, negatives, isolation, restart, erasure and real runtime corpus. L3 is a candidate for closure after required CI; L1 general adaptive performance and L10 host-boundary certification remain open. No score increase before candidate CI.

Learning candidate local verification: 562 tests, zero failures, one Windows-only skip. Capability manifest, secret scan and diff checks passed. Candidate cross-platform/type/security/container/MCP gates remain mandatory.


## Current verified checkpoint — November 13, 2026

**Memory 9/10; Execution 6/10; Learning 8/10; Security 4/10; UX 5/10; Reliability 8/10. NOT FULLY CERTIFIED.** This checkpoint supersedes earlier historical score summaries; the original binary rubric is unchanged. Only L3 changed from GAP to PASS, based on implemented owner-labeled reusable-workflow identification and the versioned actual-runtime acceptance corpus. L1 general adaptive performance and L10 host-boundary safeguards remain GAP.

Code commits: privacy lifecycle `e410b43c77d07d1565445b618ef87df31318291c`; learning cohorts `c233a71c028c057a4b23f763f4c85fd447466130`; attribution/recovery follow-up `087e6dabce29bf9970f785d21216737e050a277c`. All were pushed to `hardening/mission-acceptance-gates` in draft PR #34, without merge or deployment. Local and remote trees were compared for equality.

Learning CI: [Production Gate 43347087635](https://github.com/aibatech/aiba-agent/actions/runs/43347087635) and [MCP 43347087123](https://github.com/aibatech/aiba-agent/actions/runs/43347087123) **passed**. Production Gate includes all nine Windows/macOS/Linux Python 3.11–3.13 jobs plus security, capabilities/types, and container checks. Privacy CI: Production Gate 43346393311 and MCP 43346393373 passed. Attribution follow-up CI 43347334976/43347334847 must be observed separately; current status is recorded in PR #34, not inferred from earlier runs.

Final local implementation suite: **563 tests, zero failures, one Windows-only skip**; capability manifest, secret scan and diff checks passed. New modules: ten privacy lifecycle cases and five owner-feedback/intent cases. These use disposable real stores/files and actual runtime/registry; provider tool selection is the labeled scripted boundary. No live account, physical-device, full host security or general intelligence certification is claimed.

Exact continuation: first inspect current PR head and its CI (including documentation-only successor commits), then complete E8/E10 per-adapter uncertain-outcome reconciliation and verification, L1 broader matched adaptive-performance evidence, S5/S7 Windows ACL/junction and host/command boundaries, and the remaining diagnostic/injection scope. M7/S10 still require custom-root/external-copy lifecycle and reviewed legacy attribution. E1/U3/S8 require live-model evaluation; U5/U6/U7/U9 require the connected client, voice/accessibility devices, messaging accounts and permission UX; R4 requires an authorized deployed recovery rehearsal; R10 requires signing identity and signed-artifact upgrade/rollback certification. These remain scored as gaps. No secrets should be pasted into chat. Do not merge, publish or deploy without owner approval.


## November 13 execution-focused candidate
Implemented mandatory action journaling independent of model plans, conservative replay refusal for uncertain effects, exact owner reconciliation, unplanned-task resume, verified completion gates and nested-skill evidence propagation. Added seven recovery/evidence regressions including actual process death and concurrent claims. Web discovery now enforces destination/domain filters; incomplete query/page coverage cannot report verified success. Live research CI now requires real search discovery and grounded official-document extraction.

E8 is a candidate for closure after cross-platform CI: uncertain external effects require destination inspection and explicit owner review before replay, as permitted by the acceptance contract. E1 still requires actual-model planning evaluation (no provider credentials configured locally); E3 requires the new live research run; E10 still has domain-specific postcondition gaps for arbitrary command/desktop/messaging/extension effects. Existing scores are not increased until complete criterion evidence passes. Current baseline PR head was verified as 2f7f489a85523a4dbd1cea0efe9d72deca34f272, open/draft. No merge or deployment.


Execution follow-up: command `expected_files` postconditions, complete patch read-back and archive-name traversal rejection implemented. Runnable real-provider planning corpus/harness added with fixed thresholds and no synthetic certification fallback. Live search/research run [43498452434](https://github.com/aibatech/aiba-agent/actions/runs/43498452434) passed; retained evidence `docs/certification/live-research-94a62dd.json`. Local full suite: **575 tests, zero failures, one Windows-only skip**, capability/secret/diff checks pass. E3 now has its missing live evidence; E8 candidate has real-process interruption, concurrency, timeout/cancellation and exact reconciliation coverage. Required candidate CI must pass before scoring. E1 remains blocked on a configured real model/key; E10 arbitrary desktop/messaging/extension goals still lack automatic domain-specific postconditions and remain explicitly unverified.


## December 1 execution checkpoint
**Verified scores: Memory 9, Execution 8, Learning 8, Security 4, UX 5, Reliability 8. NOT FULLY CERTIFIED.** E3 is closed by real search-provider discovery/extraction in run 43498452434 and retained source hashes. E8 is closed by the implemented conservative recovery contract: uncertain effects never automatically replay; actual process-death, concurrency, timeout, cancellation and exact owner reconciliation tests pass. This contract explicitly requires destination inspection when no external idempotency/reconciliation API exists; cancellation does not undo an issued effect. Original requirements and binary scoring remain unchanged.

Pushed CI repair `f997f0d4229659965c7a80a5065d18aa5ab4d2e6` preserves the runtime provider interface and adds the opt-in real-model planning workflow. Production Gate 46746803820: capabilities/types, security, container, and eight OS/Python jobs passed; macOS 3.13 is queued at this checkpoint. MCP 46746803808 passed. A queued job is not a passed release gate. The previous 8a5a207 type failure is superseded by this repair, not ignored.

Clipboard follow-up fixes missing xclip/xsel read-direction/selection arguments, checks read exit status, preserves exact UTF-8/newline bytes, and verifies writes by reading back without exposing content. Subprocesses are mocked only at the unavailable physical clipboard boundary. Physical desktop certification remains separate. Local full suite: **577 tests, zero failures, one Windows-only skip**; capability manifest, secret scan and diff checks pass. This follow-up requires its own CI.

E1 remains blocked on a configured real provider/model for planning-v1 (no supported provider keys are present locally). E10 remains open for automatic domain-specific verification of arbitrary desktop/browser goals, messaging and extension effects. These operations remain unknown/partial until independently verified; they are not scored complete merely because dispatch succeeded. Exact continuation: verify latest PR/head CI, then implement remaining outcome adapters and run the real planner workflow through the secret manager. Do not paste keys in chat. No merge, deployment or public release.


## December 1 attempt-fencing follow-up
Code fences task completion/dispatch and action results with persisted generation identifiers. Reconciliation requires the exact current action attempt; late handlers cannot overwrite a retried action. Legacy migration preserves unknown outcomes and stable identifiers across restart. Full local suite: **580 tests, zero failures, one Windows-only skip** (`python -m unittest discover -s tests`). Regression evidence: `tests/test_execution_evidence.py`, including stale results, stale reconciliation, provider-return takeover, and legacy migration. This does not cancel already-issued external side effects.

Remote baseline is `339e15f2e6009241277fba3ae745cc5e38df3770`; MCP runs 46748388790 and 46748405731 passed. Production Gate runs 46748388411 and 46748405366 are queued, not certified. This follow-up needs its own CI. Scores remain Memory 9, Execution 8, Learning 8, Security 4, UX 5, Reliability 8. E1 requires actual-model planning evaluation; E10 still requires remaining domain-specific outcome adapters. No release certification or 10/10 claim. Continue by checking this commit's CI, fixing failures, and completing E1/E10 without weakening the rubric.


## Chief of Staff migration gate
Readiness **HOLD**. The new owner specification adds four benchmarks and supervisory scenarios A–O; see docs/CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md. Local registry/monitoring foundation: 587 tests, zero failures, one Windows-only skip. No full real-agent workflow or Nexus certification is claimed. Existing six scores do not certify expanded scope.


Chief of Staff runtime candidate: reference-process orchestration, approval/authority/budget gates, exact artifact verification and recovery implemented. Previous Production Gate 46750640832 failed Windows handle cleanup and two optional-record type checks; fixes are in the candidate and require new CI. Readiness remains HOLD; see CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md for explicit implementation and external gaps.


## Supervisory recovery integration

The supervisor now holds the existing profile runtime lease throughout dispatch and service execution. Individual database operations also participate in maintenance exclusion. Offline backup/restore/owner erasure therefore cannot overlap active supervisory side effects. Approval challenges live in the existing `approvals.db`, which is excluded and cleared during restore; encrypted inbox records alone cannot revive authorization. OwnerErasure includes all workforce tables and recognizes scoped supervisory approval principals. Standard-profile retained backups use the existing deletion-ledger enforcement; custom roots and externally copied backups remain separate gaps.

Regression evidence: `test_backup_restore_does_not_resurrect_consumed_grants_or_erased_owner`, `test_offline_maintenance_excludes_supervisory_writers`, and `test_backup_cannot_overlap_external_dispatch`. Rehearsal uses real SQLite snapshots/restores and preserves another owner's inventory. This covers the standard local profile, not deployed VPS recovery.

Observed CI: runtime commit `9c8aabca80692ffec920bb5b2c2e68bbfec61b60` Production Gate [46809755394](https://github.com/aibatech/aiba-agent/actions/runs/46809755394) passed all 12 jobs (nine OS/Python combinations, security, capabilities/types and container). Approval-service commit `8953f6e1199e1c44c991c13b5747dad9742a0c65` MCP 46810172382 passed; Production 46810172381 remains running. Recovery follow-up requires its own CI. Readiness remains HOLD for the documented remaining implementation and external acceptance gaps.


## December 2 — conversational workforce reporting

Implemented owner-bound `workforce_report` in the actual AgentLoop registry, canonical permissions/manifest and trusted read-only verification set. Runtime identity supplies the owner; the model cannot override it. Workspace discovery includes owned inventory and objectives. Summary, agent, assignment and recommendation views expose recorded evidence and limitations. No dispatch, approval issuance, authority change or external connection is exposed by this tool. Existing runtime capabilities remain available; system guidance now identifies the Chief of Staff role and requires evidence-backed workforce reporting.

Evidence: tests/test_supervision_conversation.py exercises actual runtime/registry/stores, cross-owner/workspace isolation, schema rejection of owner injection, policy blocking and a full conversation with a scripted provider boundary. Full suite: **606 tests, zero failures, one Windows-only skip**; targeted tests and secret/capability checks passed. No live-model evaluation is claimed.

Baseline 68ad91590b1c39541990810b190b790e6d11eaf3 Production Gate 46810928100 and MCP 46810928179 passed. Duplicate Production 46810920207 had a cancelled macOS 3.13 job; no failed test was found in its job summary. This candidate needs its own CI. Remaining gaps include real remote-agent adapters, owner-authenticated supervisory mutation flows, broader verifiers/interventions, and full live Nexus/model acceptance. Readiness remains HOLD; conversational read access alone does not close those requirements.


## December 2 — connected workers and verified artifact handoff

Implemented owner-configured `aiba-workforce-v1` HTTP transport with pinned public HTTPS, explicit literal-loopback development mode, runtime credential references, redirect refusal, bounded payloads/deadlines, single submission and status polling. Exact approval now binds adapter destination and predecessor artifact hashes. Scoped artifacts are hash-checked before dependent dispatch and included in existing profile recovery/erasure paths. CLI supports connected foreground execution and a mixed-adapter background worker map.

Evidence: `python -m unittest discover -s tests` ran **610 tests, zero failures, one Windows-only skip**. `tests/test_supervision_http.py` uses real authenticated HTTP servers for two-worker handoff and failure/security cases; external workers are deterministic fixtures, not live models. Secret scan, capability validation and diff checks passed. Protocol, upgrade and credential-reference instructions: `docs/WORKFORCE_HTTP_PROTOCOL.md`.

Baseline a63af8fc8ec4bb195cac0c3d357ac09d3d31fa70 is still PR #34's open draft head. Previously observed baseline Production Gate 46864846105 and MCP 46864846091 passed. This connected-transport candidate requires its own CI. No merge or deployment. Remaining implementation gaps include open-ended artifact review, remote cancellation confirmation and richer intervention policies. Native vendor adapters, deployed TLS, external deletion and actual-model quality require separate certification. Existing scores are unchanged and readiness remains **HOLD**. Next: inspect this candidate's CI, repair failures, then implement open-ended owner review and connect an authorized real worker without inventing vendor APIs.


Artifact privacy follow-up: `test_artifact_erasure_survives_backup_restore_and_preserves_other_owner` performs actual dispatch, backup, owner erasure and restore, proving predecessor artifacts do not resurrect and another owner's content remains. Full suite: **611 tests, zero failures, one Windows-only skip**; 31 supervision tests pass. Local type checking also passes when the installed user-package path is supplied (no repository type rules changed). Implementation commit `3009f2327a574a04d4f56305f08527ff5548fb7d`: MCP [46935614089](https://github.com/aibatech/aiba-agent/actions/runs/46935614089) passed; Production [46935614162](https://github.com/aibatech/aiba-agent/actions/runs/46935614162) has passed security, capabilities/types, container and Linux; remaining OS jobs were running at this checkpoint. This test follow-up requires its own CI. Readiness HOLD.

## December 3 workforce implementation checkpoint

Version-bound owner review, immutable artifact history, exact-attempt HTTP recovery
and cancellation, workload/capability/deadline gates, conservative cost settlement,
and authenticated product/conversation actions are implemented. See
`docs/CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md` and `docs/WORKFORCE_HTTP_PROTOCOL.md`
for test commands, API/CLI, migration and limits. Local candidate: 45 supervision
tests pass; full-suite checkpoint 625 tests passes with six platform/optional skips;
pyright, secret/capability checks and dependency audit pass. Later edits require a
fresh suite and candidate CI; baseline green workflows do not certify new changes.
Original rubric/scores remain **9/8/8/4/5/8**. **HOLD**: richer policy interventions,
remaining original security/privacy/UX engineering and external acceptance are open.

December 3 security continuation: native Windows basic-file guards and private
secret-temp DACL implementation plus diagnostic error/hard-link repairs are in
candidate tests. Native CI remains required; see SECURITY_BOUNDARY_REVIEW.md and
CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md for boundaries and evidence. Full security
criteria remain GAP and scores unchanged; readiness HOLD.

December 3 follow-up: implementation through `e42fe38` records plans on all
three held-out tasks using real local inference. Zero tasks met the full
planning rubric; all three stopped without a false completion. See
`benchmarks/execution/planning-v1-local-mlx-result.json` and the Chief of Staff
implementation tracker for workforce, privacy and Windows evidence.
Scores remain **9/8/8/4/5/8**. Decision **HOLD**.


## December 6 security/privacy candidate

Baseline: latest GitHub hardening head `3b93278` (PR34 remains open/unmerged).
Security-only commits: `02c2f53`, `462bf8d`, `13141d3`.

Completed code repairs: guarded bounded archive inventory/read/create; extraction
prevalidation and rollback preserving existing files; shared private atomic writer
for backup restoration and privacy rewrites; hard-linked erasure DB refusal;
pre-write onboarding/wizard credential protection; literal atomic dotenv parsing;
native Windows guarded private diagnostic append; exact remote Python quoting
and command-exception minimization. Existing authorization, encryption, replay,
owner isolation, maintenance fences and tombstones are preserved.

Focused local evidence and exact remaining criteria are in COMPLETION_TRACKER.md.
Pyright, capability consistency, secret scanner and focused high-severity Bandit
passed. Existing cross-platform Production Gate and MCP SDK CI must verify the
candidate; baseline success is not candidate success. All security rows remain
GAP until their full original acceptance scope is met. Scores stay **9/8/8/4/5/8**.

[Security operating conditions](docs/SECURITY_BOUNDARY_REVIEW.md#december-6-security-and-privacy-scope)
separate code fixes from owner deployment actions and external certification:
private profile ACLs/offline writers, separate untrusted execution identities,
read-only AIBA/control files, current independent deletion controls for relocated
restore, external copies/unknown attribution, actual-model injection evaluation
and actual endpoint authorization/revocation/idempotency. Approved same-account
host execution is not an OS sandbox. No universal security or production readiness
claim. **HOLD. No merge, stable release or deployment.**


First candidate `64cc758`: MCP 47637247342 passed; Production Gate 47637247307
failed on macOS setup-root aliases and Windows DirEntry link-count metadata.
Follow-up retains fail-closed guards and corrects root initialization/native
metadata retrieval; tar iteration also stops at its member limit. Candidate
success must be checked on the corrected head, not inferred from Linux success.


### December 6 verified corrected security head

`c2166733274f9783149442843a321bd761e0ceef`:
[Production Gate 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434)
**SUCCESS, all 12 jobs**, including all nine OS/Python combinations, native Windows
security/restore checks, dependency/secret/Bandit scans, type/capability validation
and container checks. [MCP SDK 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356)
**SUCCESS**. The process-death fixture now reaches the live restore replacement on
both native Windows and descriptor-relative POSIX paths. Prior failures are retained
above. Final documentation-only evidence update skips redundant CI; no tested
source or fixture changes follow c216673.

Only M7, L10 and S5–S10 evidence/continuation changed. Full criterion certification
still requires the deployment and external-owner checks in the security boundary
review. No score increase or universal security claim. **HOLD.** No stable merge,
release or deployment performed.


## December 6 verified standalone customer implementation

Head `2e935dab619057b3b59fb8af0181f619fa6b81c3` preserves the prior security checkpoint and reuses existing
Chief of Staff runtime/provider/product mechanisms. The primary dashboard now
supports conversation, supported agent connections, objectives/dependency workflows,
exact durable approvals, version-bound deliverable review, observed progress,
resource visibility and safe recovery. Existing onboarding remains, with sourced
current allowance dates and conservative hardware-based download choices.

[Production Gate 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962): **SUCCESS, all 12 jobs**, including
all nine Windows/macOS/Linux Python combinations and existing security, type,
capability and container checks. [MCP SDK 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): **SUCCESS**.
Focused local checks: 72 passed / 14 subtests; MCP/setup compatibility selection
27 passed / 5 subtests (overlapping selections, not a summed suite count).
Chrome completed the local-worker approval/run/artifact acceptance workflow;
320px layout, modal focus/Escape, live public provider discovery and playback
start/end events were observed. Actual inference was not claimed for the labelled
provider fixture. Only affected customer criteria evidence/continuation changed.

Physical microphone/transcription, audible-device output, live free-account
activation, actual Ollama pull, live messaging, remote-vendor and native/assistive
client certification remain external checks in docs/REMAINING_WORK.md. No unrelated
repository was modified. Final evidence-only documentation skips redundant CI.
Scores remain **9/8/8/4/5/8**, release **HOLD**. No stable merge, release or deployment.

## R10 implementation follow-up

`20354fe3714471c5369b29fa596012ab66423858` implements the tagged candidate workflow,
native Windows/macOS packaging, checksums, build provenance, owner-keystore signing
integration and pinned publisher-signature verification on check/stage/apply.
See [R10_RELEASE.md](docs/R10_RELEASE.md) for focused evidence and exact owner
signer/runners/environment/activation requirements. Legacy unsigned stages cannot
bypass authentication. Owner policy, profile/credential retention and recovery
remain enforced. No production signature or final R10 PASS is inferred from an
unsigned package, test key or build attestation. No stable tag/release/deployment
was created. Earlier records describing the absent engineering remain historical.

R10 final source evidence: Production 47788320438 attempt 2 passed all 14 jobs,
including native Windows/macOS install checks and provenance; MCP 47788320235
passed. Both native attestations verified against exact source 20354fe. Only the
transient Windows 3.13 loopback failure was rerun. Retained evidence is in
`docs/certification/r10-20354fe/`. Unsigned candidates do not satisfy actual
publisher signing/notarization; full release HOLD remains.
