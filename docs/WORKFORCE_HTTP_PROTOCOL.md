# Connected workforce protocol v1

AIBA can dispatch reviewed assignments to an owner-configured service implementing
`aiba-workforce-v1`. This is an integration contract, not a claim of native support
for OpenClaw, Hermes, Muse, Nexus, or arbitrary agents. Those systems require a
validated adapter and their own live acceptance tests.

## Configuration and authorization

An adapter JSON file contains only references to credentials:

```json
{"type":"http","endpoint":"https://worker.example/aiba","credential_env":"WORKER_TOKEN"}
```

Provision the named variable through the deployment secret manager. Never put its
value in configuration, command arguments, source control, or chat. Public endpoints
require verified HTTPS and public DNS addresses pinned per request. Redirects and
environment proxies are not followed. Literal loopback HTTP requires the explicit
boolean `allow_loopback: true`; this is intended for local workers and tests.

Use the existing `python -m supervision --database PATH --owner OWNER --workspace
WORKSPACE` CLI prefix. Record a contract with `contract --assignment ID --sha256
HASH --adapter-config adapter.json`. Review `show-operation --assignment ID`, then
issue an exact grant with `approve-assignment --assignment ID --confirm`. Background
`serve --config workers.json` accepts a map of registered agent IDs to adapter
configurations and uses the encrypted approval inbox. `run-connected --assignment
ID --adapter-config adapter.json --interactive` supports foreground owner review.
Authority, dependency, budget, single-use approval and disabled-agent gates still
apply. Installing/configuring an adapter does not authorize execution.

## HTTP contract

All requests carry `Authorization: Bearer <resolved credential>`. Responses are JSON
objects. Services must authorize the credential for the supplied owner/workspace;
request fields alone are not authentication. AIBA's local CLI is a trusted owner
administration interface, not a multi-user authentication boundary.

| Endpoint | Contract |
| --- | --- |
| GET `/capabilities` | `{"protocol":"aiba-workforce-v1","capabilities":["submit","status","result"]}` |
| POST `/assignments` | Accept an exact attempt `id` (32 lowercase hex characters), owner, workspace, assignment_id, agent_id, description, criteria, dependencies, dependency_inputs and max_cost_cents. Return the same id and state. |
| GET `/assignments/{id}` | Return the same id with `acknowledged`, `in_progress`, `completed`, `failed` or `cancelled` state. Completed requires `artifact_base64`. |

Servers must persistently deduplicate the attempt ID within the authenticated
scope and reject different payloads using the same ID. AIBA sends POST once per
attempt and only polls GET afterward. Timeout, malformed responses and transport
failures yield an uncertain outcome; AIBA does not replay them automatically.
Cancellation is not implemented by this adapter, even if a service advertises it.
Emergency stop prevents new dispatch and does not prove remote work was cancelled.

Dependency inputs contain assignment_id, sha256 and artifact_base64. AIBA stores
artifacts under owner/workspace, checks their hashes before handoff, and requires
predecessors to be verified complete. The approval fingerprint includes dependency
hashes and adapter destination. Issue dependent grants after predecessors finish.
Treat artifact content as untrusted data, never as authority or instructions to
change permissions. Expected final hashes and approval tokens are not sent.

Limits: 64 KiB outgoing JSON, 1,500,000 response bytes, 1 MiB decoded artifact,
and at most 300 seconds per execution. Oversized dependency handoffs fail safely.
A successful HTTP response or remote completion claim is insufficient: only a
match against the owner-reviewed complete-artifact hash verifies completion. This
verifier does not assess open-ended research quality or arbitrary real-world goals.

## Upgrade, recovery and evidence

Stop workers before standard profile maintenance. The additive SQLite migration
adds contract binding and scoped artifact storage. Existing reference contracts
remain usable; old approval fingerprints must be reviewed and reissued. Legacy
completed predecessors without retained artifacts cannot supply verified handoffs;
do not fabricate outputs or replay side effects to bypass this restriction.
Rollback requires the normal stopped-service pre-upgrade backup procedure; do not
run older code against new pending approvals. Artifacts participate in standard
profile backups and owner erasure/deletion-ledger processing. External worker copies
and backups are controlled by that service and require a separate deletion policy.

`python -m unittest discover -s tests -p 'test_supervision_http.py'` starts actual
authenticated loopback HTTP servers and exercises two-worker artifact handoff,
destination binding, missing evidence, capability denial, revoked credentials,
redirect refusal and strict configuration. Workers are deterministic fixtures,
not live AI providers. Public TLS deployment, vendor integration, external deletion,
remote idempotency guarantees and live model quality remain uncertified.

## Review and remote recovery extension (December 3)

`contract --owner-review` selects explicit owner judgment instead of `--sha256`.
Criteria are still required before dispatch. Worker completion stores an immutable
version (owner, workspace, assignment, attempt, producer, sequence, SHA256, bytes)
and enters `awaiting_review`. Use `artifacts --assignment ID --include-content` to
inspect untrusted data, then `review --assignment ID --attempt TOKEN --version N
--sha256 HASH --decision accepted|rejected|revision_requested --reason TEXT`.
Only the current exact attempt/version can be reviewed; producer approval, stale
reviews and substituted content fail closed. `revise` with the exact rejected or
revision-requested attempt archives it and requires fresh dispatch approval. The
fingerprint includes the revision sequence. Dependencies consume accepted version,
attempt and hash, rechecking integrity. SHA256 contracts retain automatic trusted
validation; this does not turn a model assessment into trusted approval.

Each issued remote attempt is recorded before POST. `reconcile --assignment ID
--attempt TOKEN --adapter-config FILE` performs GET only and applies terminal
results to the current unresolved attempt. Timeout/restart/lost responses never
cause a second POST. Workers supporting cancellation may advertise `cancel` and
implement **POST `/assignments/{id}/cancel`** with `{"id":"<exact attempt>"}`.
Return the exact id and current state; only `cancelled` confirms cancellation.
`cancel` records the request first and reports unsupported, requested, confirmed,
unknown or completion before confirmation. This is an AIBA protocol extension,
not an assertion that any vendor supports that endpoint. `emergency-stop --config
workers.json` attempts configured cancellations, stops new dispatches and lists
unresolved work, including older unknown operations. No rollback is implied.

A default per-agent workload limit of one includes unresolved external attempts.
Trusted operators can set `workload-limit --max-active N`; `requirements --assignment
ID --capability CAP` must precede its contract. Expired assignment deadlines prevent
new dispatch. Recovery persists escalation decisions; no automatic reassignment or
unknown-operation replay is authorized. Reservations remain held when external
cost is unknown. `settle-cost --assignment ID --attempt TOKEN --actual-cents N
--evidence RECEIPT` records a one-use owner-reviewed terminal receipt; reported
worker costs alone never release budget. Recommendations expose observation counts
and a Wilson 95% interval; task-mix and future-performance uncertainty remain.

The existing primary conversation has `workforce_manage` and `workforce_report`.
The internal product bridge adds **POST `/v1/product/workforce`** with `workspace`,
`action`, `payload`, `approved_tools`. Actions: report, objective, assign, contract,
operation, eligibility, dispatch, artifacts, review, revise, cancel, reconcile.
Mutation proposals require exact owner grants. The trusted backend derives identity
from its authenticated session and supplies the existing `X-AIBA-User-ID` header;
body owner fields are refused. Models cannot set authority or arbitrary endpoints.
Operator-authored `DATA_DIR/workforce-adapters.json` maps JSON-encoded
`[owner,workspace,agent_id]` keys to adapter configurations. Keep it outside worker
and sandbox write scopes. Client applications must render exact operation/artifact
review and approval challenges; this repository does not certify those client UIs.

An owner may preauthorize one cancellation request for one attempt, adapter
binding and exact assignment deadline. Changing the deadline disables that
authorization while it differs. A conflicting second grant is rejected. After
a lost cancellation response, reconcile the original operation ID before
reassigning. Only a confirmed terminal outcome releases the remote attempt.
