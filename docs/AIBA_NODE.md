# AIBA Node execution companion

The `aiba-node` distribution runs a device companion without starting AgentLoop,
a model provider, the product API, or Nexus. It depends on the version-matched
`aiba-agent` distribution to reuse the existing security, execution, desktop and
file adapters. Install both wheels from the same candidate into a new Python
3.11+ virtual environment. Add the Node `desktop` extra for PyAutoGUI/Pillow on a
physical desktop. Candidate wheels are built by the existing tagged-release
workflow and covered by its final checksums and OIDC artifact provenance; this
change does not publish them or supply owner signing identities.

## Provision locally on each device

Use a dedicated unprivileged execution account and a separate workspace. Keep
Agent source, policies, credentials and Node control data outside that account's
writable execution mounts where the selected execution backend permits it.
Terminal authority grants the process OS account's access; a working directory
is not a sandbox. Node strips its credential and unrelated environment variables
from terminal children, but that does not isolate mutually hostile processes
running as the same OS user. Do not grant terminal authority on a credentialed
personal account expecting filesystem or network confinement.

Provision a scoped random secret of at least 32 characters through the device's
service environment/secret manager, and give the connecting owner the matching
secret reference. Never pass secrets in command arguments or conversation.

```sh
aiba-node --data /private/node-control init --owner OWNER_ID \
  --workspace /private/node-work --credential-env AIBA_NODE_TOKEN \
  --allow status --allow operation_status --allow host_read --allow host_write
aiba-node --data /private/node-control enable
aiba-node --data /private/node-control serve
```

Initialization permits no actions unless explicitly listed and starts disabled.
`--allow terminal` grants autonomous shell execution under the above OS-account
boundary. `--allow click`, `screenshot`, `type_text`, etc. grant the corresponding
existing desktop methods; clipboard requires an explicit clipboard action grant.
The desktop backend must be available in a logged-in session. File operations
are limited to the chosen host workspace; control directories, link escapes and
sensitive credential paths are refused. The existing file adapter performs exact
write readback and observes deletion. Screenshot returns a bounded captured-image
artifact; it does not prove that a preceding application action achieved a goal.

The default listener is `127.0.0.1:8766`. An explicitly configured local client can
use `RemoteNodeTransport(..., allow_loopback=True)`; plaintext is limited to literal
loopback addresses. Remote listeners require `--cert` and `--key`, and clients
require normal CA/hostname verification with an optional SHA-256 certificate pin
checked before transmission. Provision DNS/trust roots and firewall access on the
owner's devices. No self-signed certificate is silently trusted.

## Implemented contract

`POST /v1/action` accepts bounded JSON with exactly `operation_id`, `action` and
`arguments`. The HMAC covers the method, path, body digest, timestamp and nonce
using the existing X-AIBA-Timestamp, X-AIBA-Nonce and X-AIBA-Signature headers.
Use `RemoteNodeTransport.call(..., operation_id=retained_id)` and bind the expected
`node_id`. Retain the same operation identity when checking a lost acknowledgment.
The endpoint never retries or follows redirects.

Requests and their nonces are durably recorded before dispatch. An interrupted
operation stays unknown after restart. Duplicate operations return the historical
record and its observation time without executing again; changed arguments with
the same ID are refused. `operation_status` reads a recorded attempt; it does not
inspect an external destination or upgrade an unknown result. The bounded ledger
fails closed when full. Keep the ledger as replay evidence; deleting it is not a
supported reset. Do not restore an old ledger under an existing device identity
and credential. Offline recovery must preserve the independently current ledger,
or reprovision a fresh device identity and credential and reconcile unknown work
with the owner before issuing new operations.

Responses distinguish an attempted record, unknown interruption, reported
success, independently verified adapter success and failure. Process exit zero is
reported success with process-exit-only evidence; arbitrary desktop clicks and
key events also lack independent application-goal proof. Existing controller
readbacks retain their narrower scope. Nothing infers full task completion from a
worker claim or an available model.

`disable`, `stop` and `revoke` are local control commands. They atomically change
authority observed before the next dispatch. Revocation removes all action grants;
`enable` does not restore them. Desktop budget usage, emergency stop and revocation
are read from guarded storage before each controller action. Stop currently
prevents new work; it cannot cancel an already-running OS shell or undo an already
sent desktop event. Active process cancellation and full emergency interruption
are unfinished engineering, not externally blocked verification.

## Remaining integration and verification

The standalone companion and transport are implemented. Primary conversational
multi-device registration, owner-bound remote-action approval/reconciliation,
active-command cancellation, durable bounded ledger archival, automated Node
profile recovery and richer monitoring/events remain engineering work. Existing
workforce agent management continues independently; this companion is not a claim
that those remaining device-management paths are complete.

Focused tests cover real loopback write/read/duplicate flow, exact-file outcomes,
unknown and process-death fences, replay after restart, scope/link refusal,
revocation, secret environment separation and transport trust boundaries. Existing
CI installs Node and runs these focused tests on the current Windows/macOS/Linux
Python matrix. Physical desktop/microphone validation, owner TLS deployment and
independently running remote devices require those actual environments. E1/L1
planning evaluation stays paused until authorized capable-model access exists.
Production remains HOLD.
