# Final production readiness — December 6, 2026

**Decision: HOLD — not production certified.** Implementation commit
`e7a4d434db5b8a9f695b72b93819b33ef2555740`, branch
`codex/production-readiness`. Subsequent tracker/evidence commits do not change
this implementation. No stable merge, tag, publication or deployment is authorized.
The existing six scores remain **9 / 8 / 8 / 4 / 5 / 8**. Passing CI is scoped
evidence, not universal security or fulfillment of the expanded Chief of Staff specification.

## Completed repairs and validation

- Updater now validates manifest/path/version/checksum and archive members before
  replacement, rechecks staged bytes, uses existing guarded archive/filesystem
  primitives, and preserves owner credentials, policy and custom profile roots.
  Complete code backups exclude live coordination locks. Caught replacement errors
  restore written files and fence restart for explicit recovery. Raw transport and
  callback errors cannot leak through updater diagnostics. Existing tests gained
  targeted tamper, Windows archive-name, active-lease and rollback regressions.
- [Production Gate 47681078244](https://github.com/aibatech/aiba-agent/actions/runs/47681078244)
  passed all 12 jobs on the exact implementation: nine OS/Python 3.11–3.13
  combinations, security/dependency/secret/container scans, capability validation
  and pinned type checking. Each matrix entry ran **681 regression tests**;
  Linux/macOS skipped 13 and Windows skipped 17 optional/platform tests. Skips are
  retained in downloaded reports, not counted as exercised integrations.
  Installers, compile, clean-profile doctor and API smoke passed.
  [MCP SDK 47681078247](https://github.com/aibatech/aiba-agent/actions/runs/47681078247) passed.
- Actual hosted targets were macOS 15.8.2 ARM64, Linux x86-64, and Windows build
  26100 hosted images (including Windows Server 2025). These results do not certify
  a clean end-user Windows 11 machine or the gate's specific Ubuntu LTS image.
- [One-hour runtime soak 47680320443](https://github.com/aibatech/aiba-agent/actions/runs/47680320443)
  passed: 3,600.07 seconds, 3,485,975 successful requests, zero errors, 25 concurrent
  clients, p95 35 ms, RSS variation after warm-up 487,424 bytes against the existing
  64 MiB limit. Source was `624d5e08500fb9a971644df20375cd2b27b2547c`.
  The only subsequent changes are updater code and its tests; the health server,
  load harness and inactive/unconfigured update path are unchanged. This evidence
  is reused for that workload only. No task/model throughput claim is made.
- Disposable macOS/Python 3.13 staging downloaded the actual immutable GitHub
  source ZIP, staged and applied it through UpdateManager, booted `/ready`, checked
  unauthenticated denial/authenticated workforce access, restored a profile, and
  booted a fresh-root compatible rollback from the full code backup (`56f5f7d`).
  Erased Alice data stayed erased, Bob data stayed present, a consumed Bob grant
  stayed consumed, and owner `.env`/permissions stayed unchanged. The source and
  rollback both carry VERSION 1.7.0; this proves an explicit offline staging drill,
  not discovery of a newly numbered automatic release. Only generated credentials
  and disposable data were used. Retained report: `certification/readiness-e7a4d43/upgrade-drill.json`.
- Existing real semantic-memory evidence (run 41808473216) is retained: relevant
  semantic/retrieval/evaluation/corpus files are unchanged since `fec18e3`.
  Existing real public-source research evidence (43498452434) is retained: its
  web implementation and research script are unchanged since `94a62dd`.
  Neither expensive model evaluation nor unrelated full-suite loops were repeated.
- Earlier readiness CI 47680289612 and 47680768129 exposed Windows sharing and
  ZIP fixture/normalization defects. Their failures are superseded by the corrected
  exact-source matrix, not erased or represented as passes.

## Unfinished acceptance and release engineering

These are not all credential blockers, and original requirements are retained.

| Requirement | Actual remaining work |
|---|---|
| E1 planning | Existing planning-v1 still has no passing real-model report. 9d7412f improves diagnostic evidence without changing criteria or E1 plan-generation controls. Retained planning-v1-blocked.json remains BLOCKED; usable model authorization/connection is requested. Do not substitute scripted tests for real-model results. See E1_L1_OUTCOMES.md. |
| E10 completion verification | Supported domain verification implemented in 897cac7; see E10_OUTCOMES.md for exact scopes and focused evidence. Full actual-device/account certification remains unverified. Unsupported arbitrary business effects remain unknown and cannot complete. This supersedes only the former E10 engineering continuation; the original production evidence still names e7a4d43. |
| L1 learning | 9d7412f now consults owner corrections and verified task outcomes in later named-workflow decisions and fixes false success accounting. Existing matched runtime/scripted-selector evidence improved 0/3 to 3/3, with restart/isolation/erasure checks; broader real-model adaptation remains unverified. See E1_L1_OUTCOMES.md. |
| M7/S5–S10/L10 | Configured-profile erasure, replay protection, guarded archives and diagnostic regressions pass. Unknown attribution/custom external copies need inventory; arbitrary same-OS-account command execution is not a sandbox. Keep source/control files outside the execution account's writable permissions/mounts, as documented in SECURITY_BOUNDARY_REVIEW.md. Profile-wide deployed ACLs, hostile real-model behavior and broader threat conditions are not certified by unit tests. |
| Chief scenarios | Durable service/queue, dependency handoffs, approvals, monitoring, recovery, verified outcomes, objectives and conversational management exist. Existing reference-worker/contract tests exercise the chain; independently running live AI agents and the full original A–O scenarios/four benchmarks are not certified. |
| R10 signed release | Implemented in 20354fe: native packaging, tagged candidate workflow, checksums, OIDC build provenance, owner-keystore signing/notarization and pinned Ed25519 updater verification. See R10_RELEASE.md for current tests and exact owner inputs. Actual production identities/signatures and approved workflow activation remain unverified; original e7a4d43 evidence above remains historical. |

## Owner-dependent verification inputs

| Check | Exact action or environment required |
|---|---|
| Live providers/planning | Approve provider, exact model and spending cap. Provision named secrets through the secret manager/CI environment `live-provider-certification`: OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY as applicable. Use existing e2e_live_providers.py with AIBA_TEST_OPENAI_MODEL / ANTHROPIC_MODEL / GOOGLE_MODEL / OPENROUTER_MODEL (full names prefixed AIBA_TEST_) and an explicit provider list; current workflow only passes keys, so execute with exact model overrides in the approved environment. Existing planning-acceptance.yml covers OpenAI/Anthropic, or approved existing local-MLX endpoint via its harness. No paid calls were authorized/run here. |
| Free cloud / Ollama | Real Groq/OpenRouter account and secret reference for activation; Ollama installed/running on a host with model-compatible available RAM/disk. This host had no daemon and insufficient available resources for a responsible model download. Public catalog guidance is not an authenticated inference pass. |
| Real agents | Two actual authorized workers with declared tools, owner/workspace scope and remote deduplication. AIBA: BASE/capabilities, BASE/assignments, BASE/assignments/{attempt}, scoped bearer environment reference. OpenClaw: actual Gateway URL, enabled chatCompletions endpoint, token/password reference and target agent. Hermes: actual Runs API URL/profile, API_SERVER_KEY reference and supported run/status/SSE/stop contracts. See CHIEF_OF_STAFF_MANAGEMENT.md. No vendor API is invented; limited interfaces cannot provide unsupported monitoring/cancellation. |
| Optional Nexus | Authorized runtime MCP URL or approved stdio broker, scoped bearer/OAuth grant and populated permitted project. Connected read_board returned zero projects/tasks. Nexus remains optional and is not required to deploy standalone AIBA. |
| Physical client / voice | Supported secure-context browser, microphone device/permission, spoken utterance and human confirmation of audible playback; supported native client/device and assistive technology for remaining original UX acceptance. Browser playback events do not prove microphone capture or audible sound. No unrelated native repository is authorized for modification. |
| Messaging | Telegram bot credential reference plus allowed numeric user IDs; WhatsApp access-token reference, phone-number ID, webhook verify-token/app-secret references, allowed numbers and approved public HTTPS /v1/connectors/whatsapp/webhook. Authorize the destination test account/message. No raw secret or unsolicited message is needed in chat. |
| Specific OS installation | Clean Windows 11 x86-64 device/VM and explicit Ubuntu LTS x86-64 environment running existing installer/certify_install.py/API smoke. Hosted Windows Server/latest Linux are separate evidence. |
| VPS / operational monitoring | Owner-approved staging host/container account and deployment authorization, TLS endpoint, scoped operator access, backup storage and independent current deletion ledgers. Execute existing readiness/metrics/crash-ID checks, real metrics scrape and alert-receiver test, offline restore/upgrade/rollback drill there. CI container health is not a deployed-host/alert certificate. |
| Signing / stable action | AIBA Technologies' designated Authenticode and Apple Developer Installer identities via approved OS/CI signer with trust anchors, approved release version/tag and authorized release operator. R10 engineering is implemented in 20354fe: the updater now verifies publisher-signed manifests against owner-pinned keys on check, stage and apply. Provision the distinct publisher key/pins and native OS signing identities through the secure locations in R10_RELEASE.md, and activate the reviewed workflow before actual signing verification. Stable merge/publication/deployment still needs explicit owner authorization. |

No raw credentials were requested or recorded. Missing credentials cannot close
unfinished engineering. Exact next step: provision the R10 owner signing references and reviewed workflow activation
documented in R10_RELEASE.md; supported R10 engineering is implemented in 20354fe
and E10 outcome verifiers are implemented in 897cac7; in
parallel, run only the owner-authorized existing live/device/deployment checks above.
Retain HOLD until all original required evidence passes.

### December 11 — Node boundary continuation

E1/L1 implementation and prior evidence are preserved; no planning evaluation
was run. The separately installable Node companion remains unfinished
engineering. Before exposing a listener, the existing remote transport now checks
CA/hostname and optional certificate pins before sending action bytes, rejects
redirects and oversized/encoded responses, and validates an origin-only endpoint.
The bounded replay cache fails closed at capacity and retains future-dated valid
nonces through their entire acceptance window. Explicit desktop capability grants
are now enforced independently of optional clipboard/process opt-in; omitted
capabilities retain the existing default grant, while an empty grant permits none.
Focused validation: computer and remote transport tests, 33 passed plus 11
subtests; targeted pyright, zero errors. This is transport/gate engineering,
not real-device or remote-companion certification. Production remains HOLD.
Next: implement the independently runnable Node service with durable operation
fencing, scoped owner permissions, local/remote authenticated connectivity,
revocation/emergency-stop checks and execution readback; then package and integrate
multi-device management using the existing adapters.

### December 11 — standalone companion implementation

AIBA Node now has a separate installable `aiba-node` wheel and independently
runnable CLI/service, reusing version-matched Agent adapters without starting
AgentLoop, providers, product API or Nexus. Implemented: explicit device-local
scope provisioning, loopback or mandatory remote TLS, authenticated action
contract, guarded host root and exact file readback, bounded desktop capture,
terminal execution with a sanitized child environment, local enable/disable/
stop/revoke, durable nonce and operation fencing, unknown interrupted outcomes
and historical duplicate responses. Desktop budgets and cross-instance control
changes are observed from guarded persistent storage. Existing CI and candidate
packaging now include Node installation/contracts and the version-matched wheels.
See AIBA_NODE.md for supported authority and recovery conditions.

Evidence: 79 focused tests plus 18 subtests; targeted types zero errors; secret
scanner passed. Both wheels built and installed in a fresh Python 3.13 environment;
`aiba-node --help` and all 11 Node tests passed from installed wheels outside the
source tree. No provider call or planning evaluation. Native CI is configured,
not claimed passing for these changes. Primary-interface device registration,
active command interruption, richer monitoring and safe ledger archival/recovery
remain engineering work. Physical desktop/remote device acceptance remains
unverified. Production HOLD remains unchanged.

### December 11 — owner-scoped multi-device runtime integration

Trusted local `aiba-node connect` provisioning now registers multiple owner/
workspace-scoped devices with pinned Node identities, explicit action scopes and
credential environment references. The primary conversational tools device_report
and device_action and POST /v1/product/devices use those bindings. Each action
requires the existing exact owner approval, including destination/configuration,
arguments and stable operation identity. The registry delegates that precise
approval to the trusted handler, avoiding a second incompatible single-use grant;
all existing tools retain their original approval path. Binding changes during
approval are refused. Existing TaskStore journals fence operations before sending,
retain unknown effects and expose evidence task IDs for existing owner recovery.
Historical responses never become a new independently verified outcome.

Evidence: destination-bound conversational grant consumed once; product tokens
remain exact, expiring and principal-bound. Tests execute against two independent
loopback Nodes, isolate device workspaces/operation identities, refuse foreign
owners and changed configurations, and prevent reissue after a lost response.
53 focused approval/execution/capability tests + 2 subtests passed before the final
additional two-device test; final dedicated device tests and targeted types passed.
Secret scan and high-severity Bandit checks passed. No model evaluation occurred.
Primary device dispatch is now implemented; active command interruption, remote
emergency stop, continuous monitoring/events, safe ledger archival/profile recovery
and physical acceptance remain open. Production remains HOLD.

### December 11 — active terminal interruption

Node terminal execution now reuses Sandbox with an optional authority probe and
bounded local-process runner. Local stop/revoke interrupts the owned process;
timeouts/output-limit/interruption outcomes remain unknown. The trusted isolated
launcher joins the Windows Job Object before receiving a command; POSIX uses an
owned process group with no post-reap PID signaling. Output files are protected
before writing and Node credentials stay outside the child environment. Ordinary
Sandbox callers retain their existing behavior. Stop changes the authorization
generation; explicit enable plus service restart is required to resume. Compatible
profiles missing the newer generation field retain their original Node identity.

Evidence: 20 focused Node/device tests pass, including actual stop during execution
and deadline interruption; targeted pyright, high-severity Bandit and secret scan
pass. POSIX execution was exercised here; Windows Job Object behavior remains for
the existing native CI. Detached POSIX daemons are outside this cooperative
process-group boundary. Remote stop, desktop interruption, monitoring/events and
ledger lifecycle remain engineering work. No model evaluation; production HOLD.

December 11 verification follow-up: Node terminal requests optionally carry exact
host-file postconditions, checked by the existing guarded HostFiles verifier.
Matching artifact readback verifies the supported outcome; wrong bytes fail;
unavailable verification remains unknown. Exit zero without postconditions stays
reported success. Corrected hotkey dispatch to the existing positional key-list
contract; delivery does not independently verify an application goal. Focused
Node tests (15) and targeted types/high-severity scanners pass. HOLD unchanged.

December 11 remote intervention: the bounded concurrent Node listener now keeps
status/control available while serializing execution. Explicitly scoped signed
stop/revoke controls disable dispatch, cancel active terminal work and verify
interruption only after the active execution lock is released; pending desktop
calls remain reported/unknown. Status/operation observations are available after
stop until revocation. Read observations do not exhaust effect records; emergency
control is not blocked by ordinary effect-ledger capacity. Status distinguishes
ready/busy/stopped/capacity and reports measured local resources with unavailable
fields null. Actual HTTP monitoring+stop during a running command passes; 24
focused Node/device tests and targeted types/high-severity scans pass. Continuous
primary-interface monitoring, desktop interruption and ledger lifecycle remain
engineering. Physical/native-device acceptance remains unverified; HOLD unchanged.

## Node continuation checkpoint — implementation 993b8be

Implementation: `993b8bebf0a9701cc96f5ab6ed17623417ca8f10`, descendant of
`9d7412f6c9232d40727b897908c450f8d8ed0890`; E1/L1 code/evidence preserved.

| Category | Current state |
|---|---|
| Implemented | Separately installable Node, local/remote authenticated execution, explicit scopes, owner/device isolation, durable operation/nonce fencing, guarded host-file/terminal-artifact readback, honest desktop outcomes, terminal cancellation, responsive remote stop/revoke, measured status, conversational/product/dashboard device management and bounded dated monitoring. No Nexus runtime required. |
| Focused verification | 37 customer/device/capability tests passed; preceding 24 Node/device tests cover actual two-Node execution and remote stop while a command runs. Targeted pyright has zero errors. JavaScript syntax, high-severity Bandit and secret scanner passed. Candidate wheel clean-install/CLI tests passed earlier; rebuild final candidate from this commit. |
| Browser verification | Not passed: host sandbox blocked headless Chromium Mach-port startup; app browser returned an expired continuation. API scenarios are not visual/mobile/accessibility or physical-desktop evidence. |
| Unfinished engineering | Safe scalable effect-ledger archival/recovery (current ordinary effect cap 1000), desktop action interruption/bounds, automated Node profile upgrade/restore with independently current replay evidence, and any demonstrated native CI defects. These are not credential blockers. |
| External evidence | Actual desktop capture/input permissions and devices; authorized deployed TLS/remote devices; actual compatible AI workers/accounts; live provider/model/budget authorization; owner signing identities. Existing exact inputs remain above and in AIBA_NODE.md/R10_RELEASE.md. |

Next implementation step: preserve all existing operation fingerprints/outcomes
while removing the ordinary 1000-effect lifetime ceiling; keep a bounded recent
window and durable older non-replay records, with focused restart/eviction/restore
regressions. Then bound and interrupt long desktop operations. Do not repeat the
planning corpus until an authorized capable-model endpoint is available. Existing
cross-platform CI should validate native execution; no new benchmark or general
audit is required. Production remains **HOLD**; no stable merge/publication/deploy.
