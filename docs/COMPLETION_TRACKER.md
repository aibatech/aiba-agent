# Completion tracker — October 26, 2026

## Current reconciliation — December 6, 2026

**HOLD.** Implementation `e7a4d434db5b8a9f695b72b93819b33ef2555740` passed
[Production Gate 47681078244](https://github.com/aibatech/aiba-agent/actions/runs/47681078244)
and [MCP 47681078247](https://github.com/aibatech/aiba-agent/actions/runs/47681078247).
Current acceptance limits, exact retained evidence and owner actions are in
[FINAL_READINESS.md](FINAL_READINESS.md); the single actionable register is
[REMAINING_WORK.md](REMAINING_WORK.md). Earlier dated entries are historical.
Original requirements and scores are preserved; no external check is inferred
from deterministic tests or optional skips.

Latest verified scores (December 1): **9 / 8 / 8 / 4 / 5 / 8**, in benchmark order. See the current checkpoint at the end; earlier dated entries are historical.

All 60 original acceptance criteria are tracked below using the existing binary rubric. PASS is the scorecard's scoped historical evidence, not a fresh certification of every environment. GAP receives zero points. No score increased in this security pass. Candidate commits and exact CI links are recorded in PR #34 and the continuation section.

Live baseline verified: PR #34 open, unmerged, head d638b5c2e601bf3fc6907c9fe2d8d0d7f9bb02bd; main e8c01f43b39adddd4b590ac8328fb3ecb546474e. No later branch commits found. Production Gate https://github.com/aibatech/aiba-agent/actions/runs/38875615684 and MCP https://github.com/aibatech/aiba-agent/actions/runs/38875615644 passed. No applicable AGENTS.md found in repository or workspace ancestors. Open issue listing consisted of development PRs; no new issue-specific defect was asserted from titles alone.

| ID | Original requirement | Status | Test/code evidence | Remaining scope | Gap classification | Implementation commit | CI evidence | Next action |
|---|---|---|---|---|---|---|---|---|
| M1 | Persistent conversations | PASS | test_conversation_learning.py; test_mission_e2e.py | Restart and scoped history | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M2 | Durable goals/preferences/projects | PASS | test_conversation_learning.py; test_mission_e2e.py | Conservative learner; not all dialogue is durable | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M3 | Semantic retrieval | PASS | test_memory_maintenance.py; test_memory_semantics.py; semantic-memory-v1-real.json | Pinned real model and v1 corpus pass; alternative model/corpus changes require reevaluation | Verified runtime scope | fec18e3 (model evaluation); ab72b07 (cross-platform baseline) | 41808473216 real semantic pass; 41195850136 OS matrix pass | Retain regression gate; expand evaluation without claiming universal quality |
| M4 | Context selection/prioritization | PASS | test_memory_maintenance.py; test_memory_semantics.py; semantic-memory-v1-real.json | Budget, relevance, importance, recency and supersession tested; real-model v1 corpus passes | Verified runtime scope | fec18e3 (model evaluation); ab72b07 (cross-platform baseline) | 41808473216 real semantic pass; 41195850136 OS matrix pass | Retain regression gate; expand evaluation without claiming universal quality |
| M5 | Updates/corrections | PASS | test_memory_edit.py; test_memory_recovery_acceptance.py | Corrections survive source resync and restart | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M6 | Duplicate/conflicting memories | PASS | test_memory_semantics.py; test_memory_recovery_acceptance.py | Owner-scoped dedupe and explicit fact-key supersession, persistent auditable history and deletion | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M7 | Deletion/privacy controls | GAP | test_privacy_backup_lifecycle.py (9 tests); test_owner_erasure.py; docs/MEMORY_PRIVACY_RECOVERY.md  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Configured-profile erasure/restore and retained local snapshots verified; guarded journals/database aliases added; custom/external stores and unknown attribution require explicit owner inventory | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | Run native CI; preserve independent current tombstones for a relocated profile; inventory external stores before claiming account erasure |
| M8 | User isolation | PASS | test_memory_user_isolation.py; test_memory_ownership.py | Trusted backend must bind header identity to signed-in user | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M9 | Persistence after restart | PASS | test_mission_e2e.py | Real runtime restart with scripted provider | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| M10 | Backup/restore/migration | PASS | test_memory_maintenance.py; test_memory_semantics.py; semantic-memory-v1-real.json | Supported local maintenance/recovery/migration scope passes; live VPS separately R4 | Verified runtime scope | fec18e3 (model evaluation); ab72b07 (cross-platform baseline) | 41808473216 real semantic pass; 41195850136 OS matrix pass | Retain regression gate; expand evaluation without claiming universal quality |
| E1 | Multi-step planning | GAP | Existing planning-v1 corpus; evaluate_planning.py; E1_L1_OUTCOMES.md | Real-model acceptance remains BLOCKED; no model failure or pass fabricated. Harness now retains plan/action evidence and stops after provider errors | Authorized connection required before diagnosis; any demonstrated runtime defect still needs repair | 9d7412f instrumentation; planning execution criteria unchanged | Focused harness regressions pass; actual capable-model evaluation unperformed | Provide approved provider/model/budget/secret reference or running local endpoint, run existing corpus once, diagnose real failures before planning changes |
| E2 | Tool discovery/execution | PASS | test_capability_integration.py; test_mission_e2e.py | Policy and feature flags enforced | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| E3 | Web research | PASS | test_web.py; test_public_http.py; live-research-94a62dd.json | Real search discovery plus official-source extraction passed; no universal search-quality claim | Verified supported path | 94a62ddadd424643313831e1ce748c8f78c654c0 | Live research 43498452434 passed | Retain live and negative regression gates |
| E4 | File/workspace operations | PASS | test_sandbox.py; test_mission_e2e.py | Actual write and read-back | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| E5 | Command/code execution | PASS | test_terminal_backends.py; test_sandbox.py | Supported local test paths; remote host certification separate | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| E6 | Background/scheduled work | PASS | test_scheduler_reliability.py; test_execution_learning_acceptance.py | Occurrence deduplication, concurrent ticks, stale claims and restart review tested | Verified baseline scope | ce6b3c8 + e1d97b8 | Current full regression 47681078244 / MCP 47681078247 passed; original acceptance limits retained | Retain concurrency/restart regression gate |
| E7 | Progress/status | PASS | test_protocol.py; test_execution_learning_acceptance.py | Persisted task/plan/job states; cancelled task and fenced worker tested | Verified baseline scope | ce6b3c8 + e1d97b8 | Current full regression 47681078244 / MCP 47681078247 passed; original acceptance limits retained | Retain user-facing status checks |
| E8 | Retry/timeout/cancellation/recovery | PASS | test_execution_evidence.py; test_execution_recovery_acceptance.py; test_scheduler_reliability.py | Durable mutation journal, actual process death, uncertain outcomes, concurrency, cancellation and exact owner reconciliation; no external undo guarantee | Verified conservative recovery contract | 94a62dd; 8a5a207; f997f0d | Current full regression 47681078244 / MCP 47681078247 passed; original acceptance limits retained | Inspect final queued job; retain per-operation reconciliation contract |
| E9 | Sensitive authorization | PASS | test_exact_owner_approvals.py; test_approval_replay.py | Exact operation approval through registry | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| E10 | Verified completion claims | GAP | E10_OUTCOMES.md; execution_evidence, messaging_adapters, mcp, supervision_review tests | Supported browser/desktop observations, message readback/signed statuses, current artifact review and owner-configured extension readback implemented; actual device/account certification remains | Supported engineering complete; full external acceptance unverified | 897cac7 | Focused 146 tests + 13 subtests; final ingress/recovery follow-up 50 + 2; project types/scanners pass; Production 47747658930 / MCP 47747658832 passed on 897cac7 | Run existing authorized live/device contracts; unsupported effects remain unknown and cannot complete |
| L1 | Learning from outcomes | GAP | E1_L1_OUTCOMES.md; test_learning_feedback.py; test_skill_outcomes.py | Owner-scoped bounded feedback now influences later decisions; false dispatch-only success removed; verified reads/journal gates preserved. Matched scripted-selector case 0/3 to 3/3 is scoped evidence, not general real-model adaptation | Implemented bounded learning; broader adaptive acceptance remains unverified | 9d7412f | Focused 66 tests + 6 subtests; project types/scanner pass; Production 48562780399 all 14 jobs and MCP 48562780543 passed; real-model acceptance remains open | Validate with approved capable model and existing criteria; repair only demonstrated failures; preserve unknown/failed outcomes and exact owner controls |
| L2 | Explicit owner feedback | PASS | test_skill_lifecycle.py; test_conversation_review.py | Feedback retained in reviewed proposal | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| L3 | Reusable successful workflows | PASS | test_learning_feedback.py; test_execution_learning_acceptance.py; benchmarks/learning/v1.json | Owner-labeled intent and accepted verified cohorts; review supplies explicit arguments. Actual runtime, scripted provider only | Verified implementation scope; no general improvement claim | c233a71c028c057a4b23f763f4c85fd447466130 | Production Gate 43347087635 and MCP 43347087123 passed | Retain intent/negative/stale-evidence corpus; expand domains without implying model-wide improvement |
| L4 | Skill proposals | PASS | test_skill_proposal_safety.py | Advisory, non-executable by default | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| L5 | Review/validation | PASS | test_skill_lifecycle.py; test_execution_learning_acceptance.py | Complete steps/schema validation; evidence enrichment cannot overwrite reviewed proposals | Verified baseline scope | ce6b3c8 + e1d97b8 | ce6b3c8: 40781341870 / 40781341833 passed; e1d97b8: 40781947148 type error; correction pending CI | Retain review immutability gate |
| L6 | Owner approval before installation | PASS | test_skill_lifecycle.py | Authenticated operator API plus exact review digest; no model tool for approval | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| L7 | Permission-enforced execution | PASS | test_skill_lifecycle.py; test_execution_learning_acceptance.py | Installed skills retain registry approvals and blocked tools; recursion/control tools denied | Verified baseline scope | ce6b3c8 + e1d97b8 | ce6b3c8: 40781341870 / 40781341833 passed; e1d97b8: 40781947148 type error; correction pending CI | Retain negative privilege tests |
| L8 | Versioning/rollback | PASS | test_skill_versioning.py; test_skill_lifecycle.py | Prior version restored; traversal rejected | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| L9 | Measured improvement | PASS | test_skill_outcomes.py; test_execution_learning_acceptance.py | Three-case baseline/candidate and wrong-content regression; blocked-action negatives and rollback; no general improvement claim | Verified baseline scope | ce6b3c8 + e1d97b8 | ce6b3c8: 40781341870 / 40781341833 passed; e1d97b8: 40781947148 type error; correction pending CI | Expand matched corpus and domain criteria |
| L10 | Unsafe self-modification prevention | GAP | test_skill_lifecycle.py; skills/manager.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Registry/control-skill restrictions retained; command approvals disclose OS-account authority; source/permission immutability requires separate OS ownership or read-only deployment | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | Owner provision read-only AIBA/control files and separate execution identity for untrusted code; certify that deployment boundary |
| S1 | Authentication/authorization | PASS | test_product_bridge.py; api_smoke.py | Internal bridge bearer token and required user identity; not end-user authentication | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| S2 | Least privilege | PASS | test_security_policy_contract.py; test_capability_manifest.py | Disabled/unlisted capabilities denied | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| S3 | Exact operation approval | PASS | test_exact_owner_approvals.py; test_skill_lifecycle.py | All policy-gated tools now use argument fingerprints | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| S4 | One-use expiring grants | PASS | test_approval_replay.py; test_product_bridge.py | Durable product challenges; concurrent/restart/user/replay tests | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| S5 | Secret handling | GAP | test_secret_admin.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Pre-write private onboarding/wizard files; atomic bounded literal dotenv grammar; Windows guarded diagnostic append/private temp ACL; tests: secret_admin, windows_paths, guided_setup | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | audit deployment-wide existing profile ACLs and external credential stores; no universal dotenv-dialect claim |
| S6 | Sensitive redaction | GAP | test_registry_redaction.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Known closed diagnostic schemas retained; shell/backend exceptions now withhold raw command/code; tests: diagnostic_error_privacy, diagnostic_privacy, registry_redaction | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | inspect deployment-specific third-party and external diagnostic output separately |
| S7 | Host filesystem/command safeguards | GAP | test_host_files.py; test_skill_lifecycle.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Pinned archive reads/inventory, private atomic creation, prevalidated extraction with overwrite rollback; guarded backup/restore; remote Python exact quoting; tests: sandbox, full_profile_backup | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | certify private offline SQLite/profile and independently confined untrusted execution; do not claim cwd confinement |
| S8 | Prompt injection defense | GAP | reasoning/engine.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Existing deterministic hostile-source and exact authorization gates revalidated; retrieved data cannot grant permissions or install control skills | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | Actual-model injection evaluation and deployment tool-boundary review remain external verification; do not infer universal resistance |
| S9 | Confidential audit trail | GAP | test_registry_redaction.py  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Closed audit metadata retained; Windows diagnostic append now pins ancestors and checks regular single-link leaf before private append | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | Verify native Windows CI and deployment-specific log ACLs/collectors; external diagnostic surfaces remain uncertified |
| S10 | Recovery/owner deletion | GAP | test_privacy_backup_lifecycle.py (9 tests); test_owner_erasure.py; docs/MEMORY_PRIVACY_RECOVERY.md  December 6: see SECURITY_BOUNDARY_REVIEW.md; focused tests below | Guarded private restoration/journals, database-alias refusal, existing approval invalidation and deletion-ledger recovery tests retained | Implementation updated; deployment/external verification open | c216673 (includes 02c2f53, 462bf8d, 13141d3 and native follow-ups) | [Production 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434) and [MCP 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356): success | transfer current independent tombstones on relocation; inventory external stores and review unknown legacy attribution |
| U1 | First-time onboarding | PASS | test_ux.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Existing installers/setup retained; /setup re-entry preserves completion and history; Chrome three-path setup navigation verified | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | actual client/account activation remains scoped |
| U2 | Provider/model setup | PASS | test_provider_onboarding.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Live official free catalogs/allowances with sources/dates; hardware-sized Ollama options; existing discovery/routing/probes reused | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Real free-tier API key and compatible Ollama host needed for authenticated activation and actual pull |
| U3 | Natural conversation | GAP | test_mission_e2e.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Persistent standalone conversation plus exact approval resume; labelled provider/browser fixture passed | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Verify natural conversation quality using an actual connected provider; do not count scripted replies as model quality |
| U4 | Consistent personality | PASS | test_personality.py | Existing personality tests retained | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| U5 | Voice | GAP | test_product_bridge.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Explicit browser dictation consent, editable transcript, voice text envelope and browser playback/stop; actual playback events observed | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Physical microphone, spoken utterance, browser speech-service access and audible output verification required |
| U6 | Accessible web/mobile | GAP | aibatech/aiba_app_full; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Minimalist standalone dashboard; 320px no overflow; labelled controls, touch dependency checkboxes, modal focus/Escape checks | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Complete assistive-technology and actual native-device checks; unrelated native client repository unchanged |
| U7 | Messaging integrations | GAP | test_messaging_adapters.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Existing authenticated/allowlisted messaging retained; incomplete optional config recovers into dashboard with exact host guidance | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Telegram token/allowed IDs or WhatsApp account/keys/allowlist/public HTTPS webhook required for live verification |
| U8 | Task progress | PASS | test_protocol.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Primary workforce shows recorded workflow state, observed activity source/time, dependencies, deliverables and actionable alerts | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | verify actual configured vendor status semantics separately |
| U9 | Understandable permissions | GAP | test_product_bridge.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Standalone exact operation dialog, explicit authority/budget controls, one-use durable tokens and policy-preserving task resume | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Native/other client permission UX remains separate; verify actual endpoint/device behavior without expanding authority |
| U10 | Friendly error recovery | PASS | test_provider_onboarding.py; test_mission_e2e.py; test_customer_experience.py; CUSTOMER_EXPERIENCE.md | Actionable token/quota/provider/recovery errors; missing telemetry stays unavailable; configured/running/verified states separated | Standalone implementation complete; scoped verification / external dependencies remain | 2e935da (includes reused management, UI/API and focused follow-ups) | [Production 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) and [MCP 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916): success | Verify actual owner account/device recovery paths |
| R1 | Windows | PASS | docs/certification/ci-summary.json | Python 3.11–3.13 at implementation SHA 42fcc78 | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R2 | macOS | PASS | docs/certification/ci-summary.json | Python 3.11–3.13 at implementation SHA 42fcc78 | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R3 | Linux | PASS | scripts/certify_install.py; docs/certification/linux-x86_64.json | Local compile, suite, clean-profile doctor | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R4 | Cloud/VPS | GAP | Container CI is separate from deployed VPS | Live ready/restore drill not run | Open: implementation and/or certification; see scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Implement remaining scope; run required acceptance evidence: Live ready/restore drill not run |
| R5 | Automated tests | PASS | scripts/certify_install.py | Unit/integration/security suite | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R6 | End-to-end acceptance | PASS | test_mission_e2e.py; test_skill_lifecycle.py | Deterministic real runtime, scripted provider; live cases remain scoped separately | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R7 | Provider failure/recovery | PASS | test_mission_e2e.py; test_provider_onboarding.py | Failure status and background propagation; mocked provider | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R8 | Database integrity/migration/restore | PASS | test_v13.py; test_memory_recovery_acceptance.py | Database-only scope; restore requires stopped service | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R9 | Performance/concurrency/soak | PASS | docs/certification/readiness-e7a4d43/runtime-soak.json; run 47680320443 | 3600.07 seconds; 3,485,975 requests; zero errors; p95 35 ms; RSS variation 487,424 bytes. Isolated health workload only | Verified baseline scope | e7a4d43 (current regression); historical implementation retained | Production 47681078244 / MCP 47681078247 passed | Retain completed evidence; reopen only for affected change/defect |
| R10 | Install/upgrade/rollback/release | GAP | R10_RELEASE.md; test_release.py; existing update/backup regressions | Tagged candidate workflow, native per-user EXE/PKG, checksums, OIDC build provenance, owner keystore signing/notarization and pinned publisher verification implemented. Actual owner signing identities and workflow activation remain required | Engineering implemented; owner-dependent signing and target certification remain | 20354fe (includes retained-profile and optional MCP packaging repairs) | Focused 40 tests + 14 subtests; Production 47788320438 all 14 jobs passed (single failed job rerun); MCP 47788320235 passed; both native attestations independently verified | Provision exact documented signing references, protect/activate workflow, authorize signing of the approved tag; no stable publication authorized |

## Current security work and continuation

Implemented: principal/store mismatch cannot fall back to local grants or interactive/auto approval; registry detaches finite JSON arguments before approval and handler execution; task events keep action metadata instead of raw model payloads; registry audit and visible tool telemetry withhold all argument payloads; generic HTTP validation errors do not echo input/exception messages.

Regression module: tests/test_security_boundaries.py. Includes principal/store mismatch, mutable arguments, verifier isolation, invalid JSON, synthetic injection-driven unauthorized calls and installation attempts, diagnostic leakage corpus, and optional HTTP validation tests. Scripted provider tests certify enforcement boundaries, not live-model prompt-injection resistance.

Implementation gaps to continue independently: Windows descriptor/ACL parity; complete log/metric field schemas; privacy coverage for legacy/source/external data; consistent backup coordination; per-adapter external outcome reconciliation; client approval integration. Certification dependencies: actual embedding/model evaluation artifacts, live providers/messaging/VPS, physical voice/accessibility devices, signing identity. No customer data, public release, merge or deployment authorized.

Next sequence: verify current security CI; inspect any failed logs; retain results in PR #34. Then implement the remaining independent security boundaries before proceeding to the memory/recovery phase. Current scores remain 6/6/7/4/5/8. NOT FULLY CERTIFIED.

Local candidate verification: 498 tests, zero failures, 11 skips; capability manifest, secret scan and diff checks passed. Background approval isolation regression is included. API HTTP validation regression requires the CI API dependency set.

Follow-up revocation fix: recheck capability availability and newly required approval immediately before tool dispatch. Regression test revokes the tool during the approval prompt and verifies zero handler calls. Local suite now 499 tests, zero failures, 11 skips. Initial security commit: 0cb28653996b2dcac815ca5cc827e181d1963bf6; initial candidate CI https://github.com/aibatech/aiba-agent/actions/runs/40309758527 (observe status; not presumed passed). Follow-up requires its own CI.

## October 26 memory and recovery implementation

Implemented runtime/profile/skill-root maintenance leases; offline backup/restore/erasure; interrupted-restore startup blocking and recovery; independent individual-memory deletion tombstones; explicit reviewed legacy attribution; full serialized-context budgets; conservative transient/credential retention; attributable conversation-review journal erasure. Added a versioned real-model evaluation corpus/harness. The real-model result is BLOCKED (semantic package and reviewed local model absent), not a synthetic pass.

Local full suite: 511 tests, zero failures, 11 optional/platform skips. Capability, secret-scan and diff checks pass. Recovery rehearsal uses disposable profiles, actual SQLite/files and a child process killed during restore; no customer data or deployment touched. Detailed contract and inventory: docs/MEMORY_PRIVACY_RECOVERY.md. Candidate CI must pass after push.

Memory follow-up: preserve suppression of superseded facts when a deleted current fact is removed from an older restored snapshot. The added regression proves obsolete facts do not become active again and unrelated reused IDs survive. macOS CI 40376069520 exposed a noncanonical test-path comparison that prevented the simulated process crash; the child now resolves its root before comparison. No test was skipped to bypass this failure. Local full suite: 512 tests, zero failures, 11 skips; dedicated memory maintenance suite: 13 tests, zero failures/skips. Initial implementation 87ee5f33c0fc8a11c37f21098ec943263905e06d; replacement candidate requires its own CI.

Windows CI remediation: runtime reader leases now use native LockFileEx shared locks; maintenance uses exclusive locks. The previous CRT lock rejected simultaneous runtime readers. A new cross-platform regression verifies shared reader coexistence and exclusion until the last reader closes. Certification failure output retains 20,000 characters so earlier failures are not hidden. Local full suite: 513 tests, zero failures, 11 skips; dedicated recovery suite: 14 tests, zero failures/skips. Candidate Windows evidence must be verified after push.

## October 28 execution and learning continuation

Verified branch: `hardening/mission-acceptance-gates`, PR #34 open/unmerged, main e8c01f43. Preserved memory fixes; pushed Windows shared maintenance locks as 92e4a8a87b6c09dada00bceab9bf18261c05da79. MCP run 40780456617 passed. Production Gate 40780456627 still running/queued at this checkpoint; its completed Windows/Linux/macOS jobs passed, final result must be checked.

E1/E8: durable pre-dispatch plan fencing, owner-bound resume and exact-attempt operator reconciliation implemented. E6/E8: conservative retry migration, stale-claim owner review and cooperative worker cancellation implemented. E7/E10: worker completion checks handler status; failed/empty web extraction cannot claim success. L1/L3: three verified owner-matched task traces can generate an advisory evidence-linked proposal with explicit feedback. L5–L8/L10: review and runtime block recursive/security-control skill tools; registry permissions and exact install digest remain in effect. L9: matched regression corpus rejects wrong-content candidate (0/3 versus baseline 3/3) despite dispatch success; blocked-action negative cases and rollback verified. No general learning improvement claimed.

Evidence: tests/test_execution_learning_acceptance.py plus existing execution, scheduler, web, lifecycle and skill outcome suites. See docs/EXECUTION_LEARNING_RECOVERY.md for contracts, reproduction, unavailable live boundary and exact remaining work. All original criterion rows remain above; scores unchanged until complete criterion certification. Candidate commit and CI evidence will be recorded after push.

Local execution/learning candidate validation: 521 tests, zero failures, 11 optional/platform skips (Python 3.12, Linux). Eight new integrated acceptance tests pass without skips. Capability consistency and secret scan pass. Prior full-suite failures were fixed: old retry fixtures now explicitly declare their synthetic read-only handlers safe; the approval-boundary fixture supplies the new task-status contract. Required checks were not skipped or weakened.

Memory prerequisite commit 92e4a8a passed all 12 Production Gate jobs (40780456627) and MCP (40780456617), including all nine Windows/macOS/Linux Python combinations. Execution/learning implementation pushed as ce6b3c8b2f0191e38f489ebef480b0d3f9d7a8f6; candidate Production Gate 40781341870 and MCP 40781341833 are being checked. Follow-up E10 implementation adds actual persistence/read-back verification for memory mutations, scoped exports, queued jobs and schedules; future job registration is not completion of its work. Regression tests reject no-op updates and nonexistent job/schedule IDs. Original owner-propagation tests now call the actual stores through spies instead of replacing persistence with mocks.

Follow-up validation: 523 local tests pass, zero failures, 11 optional/platform skips; 10 integrated execution/learning acceptance tests pass without skips. Evidence enrichment now works on the actual runtime's existing advisory proposals, retaining source IDs from three verified tasks and rejecting changes after review. Resume atomically transitions the task to running; reconciliation refuses active tasks. This is a further implementation candidate, not a score increase.

CI remediation: e1d97b8 Production Gate 40781947148 detected a possibly absent memory ID in the new read-back verifier (Pyright reportArgumentType). Added a fail-closed positive-integer ID check and missing-ID regression; no suppression or gate relaxation. Next candidate must pass its own CI.


## October 31 Windows outcome-verification remediation

Live branch remains a3d1f87a54b35806b5c6241ae4f1c212074b607a; PR #34 remains the development target. Production Gate 40782342557 passed Linux/macOS, security, capability/type checking and container, but all three Windows versions failed two memory-export postcondition tests. MCP 40782342547 passed. Root cause: Sandbox.write_file used text-mode newline translation while verification requires exact UTF-8 bytes. The writer now writes the requested UTF-8 bytes unchanged; verification is not normalized or weakened. Added a registry-level mixed LF/CRLF/CR and Unicode regression. Replacement candidate requires its own cross-platform CI. Scores remain unchanged.


## October 31 implementation checkpoint

Current implementation: 755e0e34958600041ae633946932ea3381981d62, following ce6b3c8 (execution/learning), e1d97b8 (adapter postconditions), 46369df (memory-ID validation), and a3d1f87 (resumed progress identity). The Windows newline defect is fixed in the writer, preserving exact UTF-8 bytes rather than relaxing verification. Local full suite: **524 tests, zero failures/errors, 11 optional/platform skips**; targeted execution/learning, owner-isolation and phase-9 suites: 35 tests pass. Capability and secret checks pass.

Required implementation CI: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/41194842493), [MCP integration](https://github.com/aibatech/aiba-agent/actions/runs/41194842521). Consult these runs for their authoritative final outcomes; links identify this exact implementation. Retained local evidence: `docs/certification/execution-learning-755e0e3.json`. The earlier failure is retained at Production Gate 40782342557, and the passing earlier execution gate at 40781341870; those are not substitutes for the replacement candidate.

Continuation: verify both required candidate workflows and inspect any failures before changing scores. Remaining E1/E3/E8/E10 work is real-model planning quality, live web certification, adapter-specific external idempotency/reconciliation and domain verification beyond the supported local adapters. Remaining L1/L3/L10 work is broader matched intent/outcome evaluation and arbitrary host-execution/security-boundary certification. The actual runtime now feeds verified outcome evidence into advisory proposals; owner review still supplies executable arguments and exact installation approval. No general learning improvement is inferred from the three-case corpus. Benchmark lower bounds stay **6/6/7/4/5/8**. Not fully production certified; no merge, release or deployment performed.

## October 31 next implementation batch: web transport and diagnostics

Baseline reverified: PR34 open/unmerged at d773f0c; Production Gate 41194960162 and MCP 41194960193 passed. E3/S7/S8: replaced default web transport with per-hop public resolution and numeric-IP connection pinning, original-host TLS verification, redirect/body/time limits, and minimized headers. S6/S9: closed metrics name/label schema removes raw request paths and arbitrary diagnostic labels; product bridge validation no longer echoes input. Added adversarial transport tests and metric/HTTP privacy regressions. Real retrieval harness and secret-free CI rehearsal target the authorized public repository; local actual retrieval remains blocked by public-address validation in this environment, not counted as passed. See docs/PUBLIC_HTTP_AND_DIAGNOSTICS.md. No score increase before complete criterion evidence.

## November 4 verification continuation

ab72b078f0a8aeca2511b1545414d3edf2c8dffb passed Production Gate 41195850136, MCP 41195850137, and actual live public-page retrieval 41195846751. This is live extraction evidence, not general search-quality certification. The next candidate adds an isolated real-model memory CI evaluation: all-MiniLM-L6-v2 pinned to 1110a243fdf4706b3f48f1d95db1a4f5529b4d41, Apache-2.0, safetensors only, explicit file allowlist, no remote code, then offline evaluation with the existing v1 corpus and unchanged thresholds. Artifact preparation is explicit CI/operator tooling, never an automatic runtime download. Results must be inspected before M3/M4 scoring changes.

November 4 evidence update: Memory is now **9/10** under the unchanged binary rubric. M3/M4 pass the real pinned-model evaluation (seven queries; recall@3 and MRR@3 both 1.0; zero owner/stale/budget violations). M10 passes the already completed cross-platform recovery/migration gate. M7 remains open. Other benchmark scores remain 6/7/4/5/8. The artifact ZIP SHA-256 was verified before preserving docs/certification/semantic-memory-v1-real.json; source artifact 13311031611, CI 41808473216. The full report includes per-query results and model-file hashes. Standard CI exposed the optional huggingface_hub import in the preparation script; an actionable ImportError path and preparation regressions address it without weakening type checking.

November 4 CI remediation: d9c6d77 passed all nine OS/Python test jobs, security and container jobs, MCP 41809094129, and real semantic evaluation 41809094413. Production Gate 41809094283 failed only capability type checking: handling ImportError does not make an absent optional module resolvable to Pyright. The preparation script's direct huggingface-hub dependency is now declared in semantic and dev extras; the capability environment installs dev explicitly. No type-check suppression or test exclusion was introduced. Replacement CI must be checked before reporting green.

November 4 audit continuation (S6/S9, scores unchanged): replaced audit field-denylisting with explicit metadata types, hashed identifier correlation, fixed event categories, and dropped arbitrary keys/bodies. Fixed EventBus reasoning-envelope `event` collision that silently dropped audit records. Adversarial corpus covers Unicode/newlines, unknown metadata keys, bogus typed fields and timestamp overrides through the actual subscription path. Existing consumer tests now verify hashed action correlation and withheld payloads. Migration and retained-log boundaries are documented in PUBLIC_HTTP_AND_DIAGNOSTICS.md. Reasoning telemetry, third-party diagnostics, host filesystem protection and owner-attributable retention remain open; this is not full S6/S9 certification.

Audit candidate validation: `python -m unittest discover -s tests` ran 534 tests, zero failures/errors, 12 optional/platform skips on Linux Python 3.12. Secret scan, capability consistency and diff checks passed. Candidate CI must pass before this implementation is considered cross-platform verified.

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

Validation: 537 tests run, zero failures/errors, one Windows-only skip on Linux Python 3.12; optional API/MCP dependencies are installed in this environment. Focused MCP suite: 21 tests pass. Secret scan, capability consistency and diff checks pass. Next action: inspect this candidate Production Gate and MCP workflows, fix any failures, then continue original gap rows. No score increase.

November 7 runner remediation: candidate 1413b05 passed MCP integration 42423139921 and capability/security/container/Linux jobs, but macOS jobs were cancelled before runner assignment. GitHub retired macos-14 on November 2 (https://github.blog/changelog/2026-10-01-github-actions-macos-14-runner-image-retirement/). Workflows now use the recommended pinned macos-15 image, retaining every Python version and every test. This changes the hosted certification target; historical macOS 14 evidence remains historical. Replacement cross-platform CI must pass before reporting green.

## November 8 privacy and workspace remediation

Baseline e647e03: Production Gate 42423350781 and MCP 42423350772 passed. M7/S3/S10: erasure confirmation now binds the canonical profile, typed row contents and dependent plans/vectors/supersessions, rather than counts alone; previews take the maintenance lease. Shared identities and malformed erasure ledgers are rejected. Explicit file/journal identity takes precedence over task inference; conflicting or malformed attribution is retained for review. Malformed legacy job payloads remain untouched without blocking correctly attributed deletion. Embeddings are explicitly erased even when older schemas lack cleanup triggers. Regression tests preserve other owners and reject stale content/plan/profile approvals.

S7/E4: workspace writes atomically replace entries rather than modifying shared inodes; reads/patches reject hard-linked files. POSIX read/write/patch/delete use no-follow pinned parent descriptors to reject post-validation symlink swaps. Replacement failures preserve the original and remove the temporary. Windows gets hard-link-safe atomic replacement but no new junction/ACL/parent-race guarantee. Archive/extraction/listing, arbitrary approved command execution, host tools and noncooperating filesystem writers still require their own review. These changes do not certify the whole filesystem boundary.

Scores remain Memory 9, Execution 6, Learning 7, Security 4, UX 5, Reliability 8. Complete owner-erasure scope and other original gaps remain in the requirement rows. No customer data modified; tests use disposable profiles. Candidate CI evidence must be checked after push; no merge/release/deployment.

November 8 local validation: 547 tests run, zero failures/errors, one Windows-only skip; capability consistency, secret scan and diff checks pass. Follow-up: inspect this candidate CI and fix failures; then continue M7 source/log/backup attribution and S5/S7 Windows ACL/junction, archive and host-tool guarantees before considering score changes.

November 8 execution follow-up (E10): actual AgentLoop host_write_file/host_delete_file registrations now carry trusted outcome verifiers. Writes require exact UTF-8 bytes through a bounded read-back; deletes require observed absence, with symlink entries not accepted as deleted. POSIX verification uses pinned parent descriptors. Host writes now use binary output to prevent Windows newline translation from violating exact-content checks. The integrated runtime/registry/approval test executes real host file actions in a disposable profile and rejects no-op success handlers. This does not certify other external action adapters or close Windows host path races.

Host-adapter candidate validation: 548 tests run, zero failures/errors, one Windows-only skip. Twelve integrated execution/learning cases pass. Capability consistency, secret scan and diff checks pass. Required candidate CI and exact remaining criteria remain the release gate; no benchmark score increase.


## November 13 — resumable privacy and backup lifecycle

Implemented explicit content-bound source/export ownership review, attributed diagnostic JSONL deletion, retained-file inventory, owner-scoped retained-backup redaction, and interruption journals that block runtime/restore until recovery. Local format-2 snapshots are verified before and after redaction; other owners and shared skills remain. Unknown legacy/mixed files are never guessed. Independent attribution/deletion catalogs survive restore. Tests include actual child-process death and corrupt replacement rejection, not only mocked interruptions.

Evidence: `tests/test_privacy_backup_lifecycle.py` (9 tests); full suite: 557 tests, zero failures, one Windows-only skip; capability manifest, secret scan and diff checks passed. Local pyright was unavailable; required CI type checking remains mandatory. Scope/CLI/recovery: `docs/MEMORY_PRIVACY_RECOVERY.md`. Baseline remote commit `0f7a65a32e6e664540cb3c0f85a0c24f9a950063`, PR #34 open/draft; baseline Production Gate 42462812478 and MCP 42462812544 passed. New candidate CI is required; baseline green is not candidate certification.

Scores remain Memory 9, Execution 6, Learning 7, Security 4, UX 5, Reliability 8. M7/S10 now have implemented standard-profile sources/logs/local backup controls, but custom roots/external copies, retained unattributed data review and complete recovery scope still prevent full-account certification. No public release, merge or deployment. Next: verify candidate cross-platform CI, retain run links, then complete adapter-specific uncertain-outcome recovery and intent-aware learning cohorts; live provider/client/device/VPS/signing certification remains separately required. Release NOT FULLY CERTIFIED.


### November 13 implementation evidence and next candidate
Privacy implementation `e410b43c77d07d1565445b618ef87df31318291c` passed Production Gate [43346393311](https://github.com/aibatech/aiba-agent/actions/runs/43346393311) and MCP [43346393373](https://github.com/aibatech/aiba-agent/actions/runs/43346393373). Local tree matched the pushed tree.

Next implementation adds persistent authenticated owner feedback, explicit workflow intent cohorts, rejection-aware evidence selection and stale-evidence rejection at review/install after restart. Versioned learning corpus v1 passes locally: 9 verified outcomes, 3 exact cohorts, 0 cross-intent matches, 0 executable auto-proposals. Scripted provider boundary is explicit. Five new regression tests cover feedback, negatives, isolation, restart, erasure and real runtime corpus. L3 is a candidate for closure after required CI; L1 general adaptive performance and L10 host-boundary certification remain open. No score increase before candidate CI.

Learning candidate local verification: 562 tests, zero failures, one Windows-only skip. Capability manifest, secret scan and diff checks passed. Candidate cross-platform/type/security/container/MCP gates remain mandatory.


November 13 follow-up: historical explicit file provenance cannot be overridden by current attribution; legacy/file attribution changes are blocked during pending restore or privacy recovery. Test module now has 10 passing cases. Full local suite: 563 tests, zero failures, one Windows-only skip; secret/capability/diff checks pass. Learning implementation commit is `c233a71c028c057a4b23f763f4c85fd447466130`; its required CI and the follow-up commit's CI must be checked before scoring.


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


December 1 product direction: owner supplied Chief of Staff specification. Original scores remain historical; expanded requirements are tracked in CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md. New registry/observability slice passes 587-test suite (one Windows-only skip). Expanded release remains HOLD.


## December 2 — connected workers and verified artifact handoff

Implemented owner-configured `aiba-workforce-v1` HTTP transport with pinned public HTTPS, explicit literal-loopback development mode, runtime credential references, redirect refusal, bounded payloads/deadlines, single submission and status polling. Exact approval now binds adapter destination and predecessor artifact hashes. Scoped artifacts are hash-checked before dependent dispatch and included in existing profile recovery/erasure paths. CLI supports connected foreground execution and a mixed-adapter background worker map.

Evidence: `python -m unittest discover -s tests` ran **610 tests, zero failures, one Windows-only skip**. `tests/test_supervision_http.py` uses real authenticated HTTP servers for two-worker handoff and failure/security cases; external workers are deterministic fixtures, not live models. Secret scan, capability validation and diff checks passed. Protocol, upgrade and credential-reference instructions: `docs/WORKFORCE_HTTP_PROTOCOL.md`.

Baseline a63af8fc8ec4bb195cac0c3d357ac09d3d31fa70 is still PR #34's open draft head. Previously observed baseline Production Gate 46864846105 and MCP 46864846091 passed. This connected-transport candidate requires its own CI. No merge or deployment. Remaining implementation gaps include open-ended artifact review, remote cancellation confirmation and richer intervention policies. Native vendor adapters, deployed TLS, external deletion and actual-model quality require separate certification. Existing scores are unchanged and readiness remains **HOLD**. Next: inspect this candidate's CI, repair failures, then implement open-ended owner review and connect an authorized real worker without inventing vendor APIs.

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

## December 6 scoped security/privacy continuation

Only M7, L10 and S5–S10 evidence/next actions changed; historical criteria, scores
and release HOLD remain. Implementation and operating boundaries:
[SECURITY_BOUNDARY_REVIEW.md](SECURITY_BOUNDARY_REVIEW.md#december-6-security-and-privacy-scope).
Local focused verification: archive/secret/privacy/recovery selection **78 passed,
8 subtests**; authorization/injection/skills/remote recovery **21 passed,
6 subtests**; final credential/setup selection **15 passed, 11 subtests**.
Earlier targeted command/registry selection: **66 passed, 10 subtests**.
These selections overlap and are not a summed suite count. Pyright: zero errors.
Existing secret scanner, high-severity Bandit and capability validator passed.
Native Windows tests skipped on this macOS host; existing matrix CI is required.
No model corpus, external account erasure, universal host confinement or production
certification is claimed. No stable merge, release or deployment authorized.

Next implementation/verification step: inspect this exact branch head's existing
Production Gate and MCP workflows; resolve candidate-specific failures, especially
native Windows diagnostic append and ACL behavior. Then owner provision/review
private profile ACLs and read-only control/source ownership, supply actual remote
endpoint/credential for authorization/revocation/idempotency checks, and inventory
external copies plus legacy unattributed records. Preserve current independent
deletion controls before any cross-profile recovery.


Candidate `64cc758` CI: MCP SDK run 47637247342 passed; Production Gate
47637247307 exposed macOS setup-root aliases and Windows DirEntry zero link-count
metadata. Follow-up canonicalizes setup roots once and uses native path stat
under the existing Windows parent pin; actual file opens still independently
check handle link counts. Tar parsing now stops at the configured member bound.
The existing rollback/crash fixtures were adapted to descriptor-relative replace
arguments while retaining failures at live-profile commit. Focused setup/archive:
32 passed, 4 subtests; focused live-commit rollback: one passed. Fresh candidate
CI is required; the failed run is retained as historical evidence.


Corrected head `549d493`: all Linux/macOS combinations, container, security,
capabilities/type checking and MCP SDK passed. Windows ran the native guards but
found one defect in the adapted process-death fixture: its path-based hook fired
inside the automatic safety backup, before the live restore marker. The hook now
matches the exact live absolute target on Windows and the pinned live parent on
POSIX. No security checks are skipped; corrected matrix evidence remains required.


### Verified security checkpoint — December 6

Implementation/test head **c2166733274f9783149442843a321bd761e0ceef**:
[Production Gate 47639377434](https://github.com/aibatech/aiba-agent/actions/runs/47639377434)
**SUCCESS, all 12 jobs** (nine Windows/macOS/Linux Python 3.11–3.13 combinations,
security/dependency/container scans and capability/type checks).
[MCP SDK 47639377356](https://github.com/aibatech/aiba-agent/actions/runs/47639377356)
**SUCCESS**. Native Windows handle/DACL/diagnostic and filesystem/restore tests
executed on Windows; they were not replaced with portable mocks or global skips.
The earlier failed runs remain above. This final evidence-only documentation
commit does not alter implementation or tests and skips redundant CI.

Next owner-dependent verification is deployment-specific profile ACLs, read-only
control/source ownership and separate untrusted execution identities; current
independent tombstones for relocated recovery; inventory/authorization and lifecycle
of external stores/agents; unknown legacy attribution and actual-model injection
assessment. Standard-profile mechanisms and supported protocol gates are tested;
external copies, administrative attackers and approved same-account host execution
are not certified confinement. Original full-scope GAP criteria and unchanged
**9/8/8/4/5/8** scores remain. **HOLD; no stable merge, release or deployment.**


## December 6 standalone customer experience

Built on verified security head `56f5f7d`, reusing the existing management package
and preserving latest deadline/dependency/artifact checks. Primary dashboard now
exposes customer conversation and the Chief of Staff workflow; onboarding/backend
were not rebuilt. See CUSTOMER_EXPERIENCE.md for source-backed allowances, exact
browser/API evidence and external device/account requirements. Only U1–U3 and
U5–U10 evidence/continuation changed; other scores/criteria/history remain intact.
Five new focused customer scenarios use existing fixtures. Current affected
selection: **72 passed, 14 subtests**; MCP/setup selection **27 passed, 5 subtests**.
No repeated local full-suite runs or live-model benchmark suite was introduced.

Next step: inspect Production Gate and MCP CI for this exact candidate, correct
failures, then record run links. Follow with actual microphone/transcription,
free-account key activation, compatible Ollama download and allowed messaging
checks when the stated device/credentials exist. Do not claim those fixtures as
live certification. No unrelated repository, merge, stable release or deployment.
Full rubric scores remain **9/8/8/4/5/8** and readiness **HOLD**.


### Verified customer checkpoint — December 6

Implementation/test head **2e935dab619057b3b59fb8af0181f619fa6b81c3**:
[Production Gate 47663775962](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) **SUCCESS, all 12 jobs**,
including all nine Windows/macOS/Linux Python 3.11–3.13 combinations, security,
capabilities/types and container checks. [MCP SDK 47663775916](https://github.com/aibatech/aiba-agent/actions/runs/47663775916) **SUCCESS**.
Existing installers and full CI suites ran; focused browser evidence is in
CUSTOMER_EXPERIENCE.md. Final documentation-only evidence update skips redundant
CI and changes no implementation/tests after the verified head.

Next owner-dependent checks: actual microphone/transcription and audible output;
free-provider account/key activation; installed Ollama with enough RAM/disk for a
real pull; allowed Telegram/WhatsApp accounts plus the required credentials/webhook;
actual remote-agent endpoints and native/assistive devices. Public catalogs,
reference/HTTP fixtures and playback events do not substitute for these checks.
U3/U5/U6/U7/U9 full-scope gaps remain; no rubric increase, unrelated repository
change, stable merge/release or deployment. Scores **9/8/8/4/5/8**, readiness **HOLD**.

## December 6 E10 implementation follow-up

`897cac7` completes independent observations for the supported UI, messaging,
external-assignment and extension contracts. Exact supported scopes and tests:
[E10_OUTCOMES.md](E10_OUTCOMES.md). Existing action fencing/owner reconciliation
remains enforced; reported success is separate from verified success. This closes
the supported implementation work, not unexecuted live/device certification or
other original requirements. E10 stays GAP under the full binary certification
rubric until those required checks pass. Historical scores and failures retained.

December 11 Node continuation (E6/E8/E10 and security boundaries): remote
certificate pins are checked before transmission; redirect/oversized-response
refusal, fail-closed replay-cache saturation and future-signature replay retention
are covered by focused regressions. Explicit local desktop capability grants now
constrain dispatch, including when optional process/clipboard opt-in is enabled.
33 focused tests and 11 subtests pass; targeted types pass. Separate Node
installation/service, durable remote operation reconciliation and multi-device
integration remain engineering work. No real-model evaluation or readiness score
change; preserve E1/L1 evidence and production HOLD.

December 11 Node implementation continuation (E6/E8/E10, R10): added separately
installable companion entry point, owner-provisioned signed execution service,
durable replay/effect fences, independently verified scoped host mutations,
unknown interrupted effects, guarded desktop artifacts and OS-account terminal
execution with credential environment separation. Existing candidate packaging
builds Agent+Node wheels with the final artifact inventory/provenance; existing
OS CI installs Node and runs focused contracts. 79 focused tests + 18 subtests,
targeted types and secret scan pass; clean installed-wheel CLI and all 11 Node
tests pass outside source. AIBA_NODE.md explicitly retains unfinished primary
multi-device integration, active interruption and ledger lifecycle engineering.
No broad acceptance score is raised; E1/L1 evidence retained and planning paused.

December 11 multi-device continuation: owner-scoped trusted local bindings, primary
conversation device_report/device_action, product device endpoint, exact
configuration-bound approvals, and reuse of TaskStore pre-dispatch journals are
implemented. Actual two-Node loopback actions use separate host roots and journal
identities. Principal isolation, changed grants/bindings, consumed approvals,
lost-acknowledgment outcomes and non-replay pass focused checks. Existing tool
approval defaults remain; the new device handler consumes its complete
owner/destination grant once. Node active interruption, remote emergency stop,
continuous monitoring/events and safe ledger archival/recovery remain unfinished
engineering. Physical device/TLS acceptance is a separate verification requirement.
E1/L1 and production HOLD are unchanged.

December 11 Node interruption: local owner stop/revoke and bounded deadlines now
interrupt active terminal execution, retaining unknown partial effects and durable
non-replay. Reused Sandbox with an opt-in authority probe; default existing callers
are unchanged. Protected output files, isolated command launcher, POSIX group
cancellation and documented Windows Job Object lifecycle are implemented. 20
focused Node/device tests and targeted types/scanners pass. Native Windows runtime
remains CI verification, while remote stop, desktop interruption, richer monitoring
and ledger lifecycle remain engineering. No E1/L1 evaluation or readiness change.

December 11 E10 Node follow-up: optional exact terminal artifact readback now uses
the existing guarded host verifier. Wrong artifacts fail, missing verification
stays unknown, and exit zero alone remains reported. Hotkey contract dispatch is
corrected without upgrading event delivery to application-goal verification.
15 focused Node tests pass; targeted types and scanners pass. No planning run.

December 11 Node remote intervention: explicit stop/revoke scopes, responsive
bounded concurrent status/control, serialized execution and verified active
terminal interruption are implemented. Ledger saturation does not block emergency
control or observations. Measured ready/busy/stopped/capacity and local resources
are honest; unavailable fields remain null. 24 focused Node/device tests pass,
including actual remote status+stop during execution. Remaining Node engineering:
desktop interruption, continuous UI monitoring and durable ledger lifecycle.
Native/physical-device verification is distinct. Production remains HOLD.

### Node remaining-work register (implementation 993b8be)

- Implemented: standalone scoped companion; conversational/product/dashboard
  multi-device bindings; exact owner approvals; measured, dated bounded status
  monitoring; file/artifact verification; durable non-replay; terminal and remote
  intervention without Nexus. E1/L1 preserved; no planning evaluation run.
- Verified locally: focused Node/device/customer scenarios, including two actual
  loopback Nodes and stop during execution; 37 latest affected tests, targeted
  types, JS syntax, high-severity scanner and secret scanner pass.
- Unfinished engineering: remove the 1000-effect lifetime ceiling without losing
  fingerprints/outcomes, safe ledger/profile archival/restore/upgrade, and bounded
  desktop interruption. Next: bounded recent window plus retained durable older
  non-replay evidence and restart/eviction/restore regressions.
- Verification still required: visual/browser/device acceptance (sandbox/browser
  tool failures are not passes), native CI, actual remote TLS/AI-agent accounts,
  authorized real-model corpus and owner signing/deployment evidence. Production
  HOLD; previous completed criteria are not reopened generally.
