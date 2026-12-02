# Chief of Staff architecture and development quick start

AIBA is becoming an open-source AI Chief of Staff: **Your AI workforce, managed.** The owner sets direction; AIBA supervises execution within explicit authority. Nexus is optional. This is an in-progress migration, not a certified replacement release.

Preserve the existing runtime: approvals remain exact/single-use; agent task execution keeps action journaling and verification; memory remains owner-scoped; runtime jobs provide durable background work. `supervision` adds organizational state without changing their security boundaries. No third-party vendor or paid service is required.

## Current runnable slice

From the installed repository, in a private directory owned by the operator:

```sh
python -m supervision --database workforce.db --owner owner --workspace business register --name Research --role researcher --integration custom --capability health
python -m supervision --database workforce.db --owner owner --workspace business briefing
python -m supervision --database workforce.db --owner owner --workspace business disable AGENT_ID
```

Registration records declared capability, not proven connectivity. Reports initially show unknown health. The CLI is a trusted local administrative interface; owner arguments are not remote authentication. Do not expose it directly to agents. It has no outbound network effects.

## Adapter development contract

`supervision.adapters.HealthAdapter.check_health(timeout_seconds=...)` must perform a bounded read-only connectivity check. `poll_health` records only boolean success and evidence provenance; exceptions never enter stored events. Adapter implementations are trusted installed code and must honor transport timeouts. Arbitrary blocking plugins are not sandboxed or preempted. The adapter call receives no owner authority, approvals, or secret values through the registry. Fetch credentials through the existing secret manager when actual adapters are implemented.

Declared capabilities enumerate health, discovery, submit, status, results, cancel, events, cost and history. Health capability alone never implies any others. Task submission/cancellation contracts, reference transport, continuous supervision and Nexus adapters are not implemented by this first slice.

## State and privacy

SQLite records partition by explicit owner/workspace. Health events are idempotent and contain bounded metadata, not arbitrary agent output. Generation fencing rejects late health results after disable/re-enable. `briefing` provides a bounded recent evidence export. `delete_scope` explicitly erases inventory/events for one scope; it does not erase retained backups. Use disposable profiles until backup/deletion-ledger integration is complete. Do not put credentials in display names or roles.

## Migration, rollback and readiness

This adds new tables only to the explicitly selected inventory database and does not migrate or delete existing agent data. Keep the main runtime database separate during development. Stop inventory processes before backing up the SQLite database using SQLite backup; coordinated production backup/restore is still an open gate. Rolling back code leaves this new database intact for later reviewed migration. No production deployment, public release or Nexus mutation is authorized here.

Acceptance and blockers: CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md. External Nexus API capabilities must be discovered and tested before implementation. Model credentials are needed only for actual-model planning/evaluation, not deterministic health reports.

## Objective and assignment ledger
`AssignmentStore(WorkforceStore(path))` supports trusted local `objective`, `assign`, `list`, `ready`, and `submit` operations. Acceptance criteria are required; dependencies stay within the objective. Submission stores an untrusted artifact reference and enters review, never verified completion. This internal API is not yet connected to conversational dispatch; no external work is issued.


## Supervisory runtime and reference execution

`Supervisor(AssignmentStore(store), ApprovalManager(...))` exposes owner-only `policy` and `contract` administration, exact-approved `dispatch`, `recover`, `emergency_stop`, and `report`. A reviewed SHA256 contract must describe the entire known deliverable, not merely one fragment of an open-ended task. Independent hash mismatch fails verification. Unsupported/open-ended acceptance cannot be certified by this verifier.

CLI commands (all require the global database/owner/workspace options above):

- `objective --description "Prepare reviewed artifact" --priority 1`
- `assign --objective OBJECTIVE_ID --agent AGENT_ID --description "Produce reviewed text" --criterion "Exact complete artifact"`
- `contract --assignment ASSIGNMENT_ID --sha256 EXPECTED_SHA256 --max-cost-cents 0`
- `policy --authority 3 --budget-cents 0`
- `run-reference --assignment ASSIGNMENT_ID --operation uppercase --text example --interactive`
- `report`
- `emergency-stop`

No reference dispatch occurs without exact approval. All authority levels retain approval checks. `reopen_blocked(owner,workspace,assignment_id,attempt)` allows owner retry only for a non-dispatched blocked attempt, archives history, and requires fresh approval on dispatch. Unknown/failed effects require external reconciliation and are not automatically replayed.

Emergency stop prevents new claims, but cannot claim to stop issued external work; the reference contract currently reports cancellation unsupported and lists potentially active assignments. `run_forever` performs deterministic polling and recovery without model calls. Custom adapters are trusted installed code and must enforce their timeout; arbitrary Python plugins are not preemptively sandboxed. The bundled fixed-command reference adapter enforces subprocess timeout. Continuous deployment and a persistent approval bridge remain certification gaps.

The inventory deletion operation now includes contracts, attempts/history, policies, objectives and assignments. Retained backup erasure and main-profile deletion-ledger integration are still required before production use of organizational data.


## Durable background approval bridge

The local trusted operator first runs `show-operation --assignment ID`, reviews the entire exact operation, then runs `approve-assignment --assignment ID --confirm --ttl 300`. `AIBA_MASTER_KEY` must be configured through the installation's secret environment, never placed in adapter JSON. The receipt contains a fingerprint, not a token. ApprovalInbox encrypts grant delivery using the existing credential cipher and consumes the existing principal-bound ApprovalStore challenge exactly once. Grants bind owner and workspace, expire after at most one hour, and survive service restart only until expiration/consumption. An encrypted database backup is not a replacement for securely retaining the external master key.

`serve-reference --config adapters.json --interval 5` runs until SIGINT/SIGTERM. The file maps registered agent IDs to `{ "operation": "copy", "text": "reviewed output" }` or `uppercase`. This is explicitly the deterministic reference transport; it is not OpenClaw, Hermes, Muse, MCP or Nexus connectivity. Service startup requires the master key; adapters never inherit it. Use the existing global `--database`, `--owner`, `--workspace` options. Configure OS service credentials/environment separately; installers do not yet manage this service.

Without a valid grant, a dispatch becomes blocked. After reviewing the recorded attempt, `reopen-blocked --assignment ID --attempt TOKEN` returns only that proven non-dispatched attempt to assigned; issue a fresh approval before dispatching again. Reopening preserves attempt history. Failed/unknown effects cannot use this shortcut.

Production gaps remain: real remote transport and scoped identity provisioning; policy-controlled cancellations and broader interventions; independent open-ended verifiers; full profile backup/deletion-ledger integration; installer-managed service lifecycle; live-model and Nexus acceptance. No deployment is authorized by these developer instructions.


## Profile recovery and deletion
Keep the workforce database at the standard profile root. Supervisory operations and the long-running service cooperate with the existing profile maintenance lease. Stop the service before invoking BackupManager/OwnerErasure. Approval challenges use the sibling `approvals.db`; do not relocate or manually restore it. Existing backup restore invalidates those challenges. Full owner erasure now inventories and removes workforce tables and scoped grants, and its retained deletion ledger prevents resurrection after restore. Direct `delete_scope` is still only an inventory deletion API, not the full privacy/backup erasure contract. Use the existing reviewed OwnerErasure flow for complete standard-profile erasure. Legacy snapshots that contain obsolete inline approval challenges cannot authorize the new service, which reads challenges only from the excluded sibling database.


## Operational risk and assignment recommendations

`deadline --assignment ID --utc-epoch TIMESTAMP` records an owner-defined UTC deadline. `monitor` returns coalesced open risks; the background service also evaluates them automatically. It updates persistent records rather than sending repeated notifications. `recommend-agent` ranks enabled, submission-capable agents from this owner's observed terminal exact-artifact tasks. At least five observations and a positive verified rate are required for a recommendation. All-failed or insufficient evidence yields no recommendation. Results expose sample counts and limitations, and never change permissions, objectives or assignments automatically. Commercial model strengths, usage pricing, live external workloads and capability-specific intelligence require separate evidence and remain unimplemented.


## Conversational reporting
AIBA's existing chat runtime now exposes `workforce_report`. Ask for an executive briefing, agent status, assignment evidence or a recommendation. The tool first discovers workspaces belonging to the authenticated runtime owner, then reads the requested view. Configure CLI inventory with the same owner identity and standard-profile `workforce.db`; a different owner cannot see it. The existing authenticated API/connector bridge remains responsible for binding the signed-in user to runtime identity. No model-supplied owner is accepted. The read tool grants no dispatch, approval or policy-writing authority. Live-model interpretation remains an external acceptance requirement.
