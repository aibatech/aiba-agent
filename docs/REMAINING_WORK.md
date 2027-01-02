# AIBA actionable remaining-work register

Updated January 2, 2027. **Production HOLD.**

[Universal inbox](UNIVERSAL_INBOX.md) adds scoped worker messaging, approved
assignments, streaming, a local MCP bridge and a signed webhook relay. Local
tests cover the supervisor, SDK subprocess, loopback webhook, revocation,
restore and owner erasure. External TLS delivery, real client interoperability,
device acceptance and live learning outcomes still need independent evidence.

## December baseline

Updated December 15, 2026. **Production HOLD.** The requested Node and Chief of
Staff engineering continued from `f6f4691` through `af17acc` on
`codex/production-readiness`. The December 6 production, soak, upgrade, E10 and
R10 evidence retains its original revisions and scope.

## Current engineering and verification

| Area | Implemented and checked | Remaining work and classification |
|---|---|---|
| Node history and recovery | SQLite pre-effect fences, indexed active and archived outcomes, atomic legacy/schema upgrades, private backups and conflict-checked merge. Total-loss recovery imports history under a fresh disabled identity. Focused tests exercised operation 1,001, restart, archive, merge over newer history, rejected conflicts, schema migration and retained nonces. | **Owner acceptance.** Retain a trusted snapshot in the actual backup store. Rehearse retiring the old device, recovering history and approving its replacement with the intended OS account. |
| Desktop stop | Supervised native worker, 15-second deadline, authority polling and bounded stop acknowledgment. A stalled worker test verified termination and an unknown interrupted outcome. | **Owner acceptance.** Verify physical input, screen permissions and OS-visible effects on the intended desktop. Already delivered input and independently running applications can persist. |
| Private pairing | Single-use, five-minute invitations, managed private HTTPS via Tailscale Serve, exact dashboard review, installation-encrypted Agent credential and revocation. Existing operator-provisioned connections remain supported. | **Owner environment.** Confirm enrollment and reconnect across two actual home routers using the intended tailnet policy, device accounts and service lifecycle. The hosted browser used private DNS and TLS fixtures. |
| Device placement | Authenticated status reports CPU, disk, memory, supported dedicated GPU memory and installed Ollama library manifests. The dashboard and conversational tools select eligible devices. Approved assignments recheck resource constraints on the Node before execution. | **Owner hardware acceptance.** Verify available resources and installed model tags on intended devices. Missing observations exclude a device when a positive minimum requires them. |
| Device dashboard | Chromium exercised manual connection, review, ready observation, exact stop, private TLS pairing, resource selection, exact revocation, mobile layout and forgetting the token. There were zero page errors. | **Browser workflow passed.** Actual account, hardware and wide-area deployment checks are listed above. [Hosted evidence at 4308415](https://github.com/aibatech/aiba-agent/actions/runs/49531400303). |
| Chief of Staff | Model metadata can declare task expertise. Cost routing uses measured input/output mix for the task when enough samples exist. Duplicate large tool observations retain one full copy in context. Eligible agent rankings combine owner-declared expertise, preferred role, active and queued workloads, and recorded outcomes. Exact approval, budgets and dependency checks still govern dispatch. | **Owner-dependent evaluation.** E1/L1 quality and token savings on real workloads require authorized model access and spending limits. End-to-end real delegation requires authorized worker endpoints. Scripted results cover mechanics. |

**Focused checks.** The local Node, model-routing and delegation selection set
passed 44 tests. Type checking passed on 15 changed runtime files. The capability
manifest check passed. Windows Node contracts passed on Python 3.11, 3.12 and
3.13 at `43eac80`. [Windows run](https://github.com/aibatech/aiba-agent/actions/runs/49530928146).

**Unfinished engineering versus acceptance.** The requested implementation paths
above have focused verification. No further code defect is known from those
checks. The original broader profile-confinement, native-client and production
requirements below retain their existing scope. Track an observed engineering
failure against its affected path. Keep physical-device checks, real model and
agent quality, publisher signing and deployed-environment certification open for
the named owner inputs. Operations and recovery procedures are in
[AIBA Node](AIBA_NODE.md).

## Retained production baseline and external gates

The December 6 production baseline is `e7a4d434db5b8a9f695b72b93819b33ef2555740`.
[Final readiness](FINAL_READINESS.md) records its original evidence and limits.

| ID / type | Remaining action | Completion evidence required |
|---|---|---|
| DONE-CI / completed | Retain Production 47681078244 (12 jobs, nine OS/Python combinations) and MCP 47681078247 | Existing regression, installers, smoke, scans and type/capability checks passed; do not rerun without an affected change |
| DONE-SOAK / completed | Retain runtime soak 47680320443 on 624d5e0; inactive updater-only differences to current source documented | 3600.07 s, 3,485,975 requests, zero errors, p95 35 ms, RSS variation 487,424 B |
| DONE-UPGRADE / completed scoped validation | Retain actual-source disposable macOS upgrade, configuration preservation, deletion/replay-preserving restore and fresh-root compatible rollback | readiness-e7a4d43/upgrade-drill.json; unsigned staging only |
| VERIFY-E10 / supported engineering complete | Implemented in 897cac7: browser state, pointer/clipboard, message readback/signed statuses, current artifact acceptance and owner-configured extension observations; see E10_OUTCOMES.md | Focused regressions and Production 47747658930 / MCP 47747658832 pass; authorize actual supported device/account/agent checks. Unsupported effects remain unknown, with exact owner reconciliation; no universal UI or delivery claim |
| ACCEPT-L1 / unfinished acceptance | 9d7412f adds fresh owner feedback consultation, current-tool filtering, correction-aware recommendations and verified/unknown outcome accounting | Existing matched scripted-selector/runtime case improves 0/3 to 3/3; broader real-model adaptive quality remains unverified. Use existing criteria and diagnose actual failures before further changes |
| VERIFY-R10 / engineering implemented | 20354fe adds tagged workflow, native EXE/PKG, checksums/provenance, OS-keystore signing/notarization and pinned publisher authentication; see R10_RELEASE.md | Native branch CI verifies unblocked build/install paths. Actual Windows/Apple/publisher identities, protected runners/environment, default-branch workflow activation and approved tag signing remain owner actions, not missing code |
| VERIFY-E1 / model verification | Await approved capable provider/model, spending cap and secret reference, or running local endpoint; run existing planning-v1 once | Local/provider access checks found no usable authorized connection. 9d7412f adds diagnostic plan/action/call/error evidence. BLOCKED is not a measured quality failure/pass; further runtime work depends on actual failure diagnosis |
| VERIFY-SEC / supported boundary certification | Validate deployed profile ACLs, read-only source/control mounts, separate execution identity and hostile model cases | Original S5–S10/L10 acceptance; deterministic isolation/authorization/race/diagnostic regressions already pass |
| OWNER-STORES / owner inventory | Identify custom/external storage and unknown attribution; transfer current tombstones independently for relocated restore | Complete supported deletion inventory; do not claim all external copies deleted |
| VERIFY-OS / exact environments | Run existing installer/certify_install/API smoke on clean Windows 11 x86-64 and Ubuntu LTS x86-64 | Hosted Windows Server/latest Linux are passed but different targets |
| VERIFY-PROVIDERS / paid authorization | Approve exact providers/models/budget and provision named secrets in approved environment | Supported advertised inference connections, failure recovery and original real-model requirements; no spend authorized here |
| VERIFY-AGENTS / live deployment | Connect two real authorized agents using documented AIBA/OpenClaw/Hermes contracts | Full delegation/progress/handoff/verification/recovery and original supervisory acceptance; fixtures are not real AI certification |
| VERIFY-NEXUS / optional | Provision authorized populated runtime MCP project if Nexus certification is desired | Connected read_board has zero projects; independent AIBA deployment remains supported |
| VERIFY-CLIENT / devices/accounts | Physical mic/transcription/audible playback, assistive/native-device and real messaging checks | Secure browser/input device; Telegram numeric allowlist/bot reference; WhatsApp IDs/secret references/public HTTPS webhook and approved test recipient |
| VERIFY-DEPLOY / environment | Authorize staging host, TLS, scoped operator, backup storage, metrics scrape/alert receiver | Existing deployed health, crash-ID, restore, upgrade/rollback and alert-delivery checks; CI container is separate |
| OWNER-SIGN / trusted identities | Provision AIBA Technologies Authenticode/Apple Developer Installer signer via approved signer and trust anchors | Never raw secrets in chat; a checksum is not publisher authentication. Updater now verifies pinned Ed25519 publisher manifests before download and again before application |
| OWNER-RELEASE / final authorization | Approve exact version/tag and stable merge/publication/deployment only after existing gate is satisfied | Explicit owner decision; none performed |

**December 6 release-gate handoff.** VERIFY-R10 requires the exact owner-provisioned signer references
and workflow activation in R10_RELEASE.md; the requested unblocked R10 engineering
is implemented in 20354fe. E10 supported engineering remains complete in 897cac7.
Perform VERIFY-E10 only when actual authorized environments exist. This final validation
pass introduces neither new functionality nor a certification framework. Run the
listed external checks only when their actual environment and authorization exist.
Do not reopen completed registry/service/queue/security repairs to generate activity.

## Historical register and completed customer/management evidence


Updated 2026-12-06. Current customer work builds on the committed security head
`56f5f7d`, reusing management implementation in `7f1a73a`. Standalone UI/API work
is in `7dabc69` and its focused follow-ups. Earlier management evidence below is
historical; current exact customer verification is in
[CUSTOMER_EXPERIENCE.md](CUSTOMER_EXPERIENCE.md). This register retains original
requirements and history in COMPLETION_TRACKER.md and PRODUCTION_GATE.md. No
unrelated repository was modified and no stable release is authorized.

## Implemented and locally validated

| Requested capability | Current implementation / evidence |
|---|---|
| Supported connectivity | Existing AIBA protocol plus documented OpenClaw Chat Completions, Hermes Runs/SSE and compatible-agent adapters. Pinned/bounded transport and explicit unsupported capabilities remain enforced. Nexus uses its actual MCP contract and optional runtime bearer reference. |
| Continuous monitoring | Primary production conversation runtime and CLI share one service. Configured availability/status, active assignments, deadlines, failure/stale-response risks, capacity and budget records are monitored without routine model calls. |
| Events and bounded polling | Local management changes and completion wake supervision; Hermes SSE records bounded activity metadata and falls back to GET polling. Polling and concurrency are bounded and owner scopes rotate fairly. |
| Delegation and workflow coordination | Explainable capability/load/outcome planning and owner-approved selection; atomic requirement storage; priority/dependency queue; accepted-version artifact handoff. |
| Policy-authorized intervention | Automatic risk/proposal reporting and enforcement of existing authority, stop, eligibility and budget constraints. External cancellation requires exact immediate or durable owner authorization. |
| Retry/cancel/reassign/recover | Unknown effects never replay; cancellation acknowledgements remain separate from confirmation; failed retries require reviewed artifact-only classification and fresh approval. Exact receipts can correlate unknown Hermes runs for GET-only recovery. Old costs/history remain retained. |
| Independent verification | Existing complete-artifact SHA256 checks and attempt/version/hash-bound owner review; completion claims alone cannot release dependencies. False-completion and review/recovery tests remain in place. |
| Organizational memory | Existing immutable versions, owner review reasons, outcomes and intervention records persist. Verified terminal outcomes guide subsequent recommendations; unknown effects do not become verified successes. |
| Owner alignment | Owner-authored objectives, priority updates, requirements, deadlines, workload limits and resource reservations remain explicit and scoped. Models cannot raise authority or budgets. |
| Executive experience | Existing conversation/product actions expose planning, exact approvals, review, recovery and optional Nexus reads. Changed availability/objective/risk summaries publish on the authenticated management event stream; no unconfigured external notification delivery is claimed. |

Historical management-branch focused validation: **100 passed, 11 subtests passed** across supervision, MCP, product approvals, privacy/backup lifecycle and settings. The final Nexus input-validation rerun passed **25 tests and 5 subtests**. Pyright reported zero errors/warnings; capability validation, changed-package Bandit at the existing CI high-severity threshold and diff checks passed. No full-suite loop, new benchmark suite, paid model evaluation or real-vendor certification was performed.

The complete workflow reuses the existing actual authenticated HTTP fixtures: capability-based delegation, exact durable grant, recorded progress, lost-ACK recovery across service restart, explicit owner review, accepted artifact handoff and verification by a second worker. The first worker receives only one submission. Existing two-process reference, concurrent dispatch, privacy/backup and recovery tests also pass. Vendor contract fixtures remain deterministic test services, not independent live AI productivity evidence.

## Completed cross-platform verification

Previously pending VERIFY-CI is complete for `2e935dab619057b3b59fb8af0181f619fa6b81c3`:
[Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) passed all 12 jobs and all nine OS/Python
combinations; [MCP SDK](https://github.com/aibatech/aiba-agent/actions/runs/47663775916) passed. No repeated local full-suite run was needed.
Do not revisit this completed checkpoint unless code or an affected dependency changes.

## Verification still required

| ID | Required action | Exact retained evidence / next step |
|---|---|---|

| VERIFY-VENDOR | Validate actual installed OpenClaw/Hermes versions and a deployed real worker. | Use the exact endpoint/auth matrix in [management setup](CHIEF_OF_STAFF_MANAGEMENT.md). Verify permitted tools, real execution environment, cancellation behavior where supported, actual receipts and independently reviewed deliverables. |
| VERIFY-NEXUS | Validate the configured permitted project through the actual deployed runtime. | Connected desktop `read_board` succeeded with zero projects/tasks. No populated-project, task mutation, OAuth-refresh or autonomous Nexus-task monitoring certification is implied. |
| VERIFY-CLIENT | Complete physical microphone/transcription, assistive-technology and supported native-device acceptance. | Standalone Chrome local-worker workflow, exact review/decline, 320px layout and playback events verified. No native client repository was changed. |

## External owner inputs

| Integration | Endpoint / authorization / owner action needed |
|---|---|
| AIBA worker | Actual `BASE/capabilities`, `BASE/assignments` and `BASE/assignments/{attempt}` service, scoped bearer environment reference, and optional advertised cancellation contract. Confirm durable remote deduplication and authorized owner/workspace scope. |
| OpenClaw | Actual Gateway base URL/local port or tunnel; enable `gateway.http.endpoints.chatCompletions.enabled`; provision its token/password through the configured reference; identify the authorized agent target. Synchronous chat offers no invented task-status/cancellation endpoint. |
| Hermes | Actual API base URL/profile prefix, matching `API_SERVER_KEY` credential reference, and installed support for `/v1/runs`, exact run status, events and stop contracts. Owner must supply the real receipt/run ID if creation acknowledgement was lost before correlation. |
| Nexus | Actual runtime MCP URL or approved stdio authentication broker, a bearer/OAuth grant and an authorized populated project ID. Allowlist `read_board` with its actual schema; retain separate permissions/approvals for any task tools. Do not paste credential values into chat or invent a proprietary API URL. |
| Stable release | Existing gate evidence, signing material where required and explicit owner authorization before any stable merge, publication or deployment. None was performed. |

## Unfinished engineering outside this completed package scope

Retain the original tracker’s remaining profile-wide ACL/deployment, host-execution confinement, broader learning/quality, native client/device and production-gate requirements. Archive/list and basic native-file code repairs have verified evidence in the December 6 security checkpoint; do not repeat them without an affected dependency or defect. Those are not relabeled as credential-only blockers or closed by this management change. Do not re-audit already completed requirements without an affected dependency or demonstrated defect.

Exact next step: perform the authorized live device/account and agent integration checks as the listed inputs become available. Candidate CI is complete and must not be repeatedly rerun without a change. Proceed with the next unfinished original engineering entry afterward; do not create another benchmark service or replay unresolved work.


## Customer workflow owner inputs

Standalone code is implemented and focused scenarios passed. The current
implementation has passed existing CI; finish these external checks without inventing access:

- Free cloud: a real free-tier Groq/OpenRouter account and API key for authenticated
  model activation. Public catalogs/rate sources were read live on December 6.
- Ollama: install and run it on the AIBA host with enough available RAM/disk. The
  tested host has no daemon and only about 1.3 GB free memory / 2.8 GB disk; an
  incompatible download was not forced. Existing installed-model discovery and
  streamed downloads have provider-boundary tests, not a real-host pull certificate.
- Voice: supported secure-context browser, microphone permission, a working input
  device and a spoken test utterance. Playback start/end events were observed;
  physical audible output and actual microphone transcription remain unverified.
- Telegram: bot token and allowed numeric user IDs. WhatsApp: access token,
  phone-number ID, webhook verify token, app secret, allowed numbers and a public
  HTTPS `/v1/connectors/whatsapp/webhook` endpoint. No credentials/allowlists were
  available and no live message was sent.

These are verification dependencies, not replacements for the still-open original
engineering criteria. Full rubric scores and release HOLD remain unchanged.

December 6 E10 follow-up supersedes only the older ENG-E10 continuation text below. Do not reimplement its completed supported paths; retain exact live/device verification limits in E10_OUTCOMES.md.

R10 follow-up: release engineering in 20354fe supersedes historical statements below that the native signing pipeline or updater publisher verifier are absent. Preserve those entries as history; use R10_RELEASE.md for current owner actions and exact evidence.

E1/L1 continuation (9d7412f): preserve the concrete learning improvements and existing corpus thresholds. Exact next step is the already-requested model authorization/connection, followed by one real planning run. E1 and broader L1 remain open; no prompt search or paid calls were performed. See E1_L1_OUTCOMES.md.
