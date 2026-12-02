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
