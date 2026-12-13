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

`POST /v1/action` accepts bounded JSON with exactly `node_id`, `operation_id`, `action` and
`arguments`. The receiver rejects a different target identity before dispatch,
even if another device shares its credential. Use matching candidate versions;
older request envelopes fail closed rather than losing destination binding. The HMAC covers the method, path, body digest, timestamp and nonce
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

Terminal arguments can include `expected_files: [{"path": "artifact.txt",
"content": "exact UTF-8 contents"}]` alongside `command`. The existing guarded
host-file verifier checks each artifact independently after execution; a mismatch
fails and unavailable verification remains unknown. With no postconditions, exit
zero remains reported success.

Responses distinguish an attempted record, unknown interruption, reported
success, independently verified adapter success and failure. Process exit zero is
reported success with process-exit-only evidence; arbitrary desktop clicks and
key events also lack independent application-goal proof. Existing controller
readbacks retain their narrower scope. Nothing infers full task completion from a
worker claim or an available model.

`disable`, `stop` and `revoke` are local control commands. They atomically change
authority observed before the next dispatch. Revocation removes all action grants;
`enable` does not restore them. Desktop budget usage, emergency stop and revocation
are read from guarded storage before each controller action. Stop now also cancels a running Node terminal command through its authority
probe. A stop changes the authorization generation, so explicitly enable and
restart the service before resuming. Interrupted effects remain unknown and are
never automatically repeated. Deadlines/output limits use the same cancellation
path. POSIX cancellation targets the owned, unreaped process group; a command that
detaches into a different session or daemonizes is outside this cooperative
boundary. Windows uses an inherited Job Object handle, joins before accepting the
command, and terminates associated processes on handle close. No breakaway grant
is set. These mechanisms are not an OS-account sandbox and cannot undo effects
already sent. Already-issued native desktop calls are not interruptible here.
Remote `stop` and `revoke` actions are supported when both device-local and
Agent binding scopes explicitly include them. The bounded concurrent listener
keeps status/control responsive while one execution lock serializes work. Stop
waits briefly for active execution to end; if it remains active, interruption
stays reported/pending. Authorized status remains readable after stop until
revocation. Read observations do not consume effect-ledger quota; emergency
control remains available at ordinary ledger capacity. Status distinguishes
ready/busy/stopped/capacity and reports measured local resources; unavailable
memory/load data is null. Desktop interruption and continuous primary-interface
monitoring remain unfinished engineering.

## Connect multiple devices to the primary interface

On the Agent host, provision each binding locally into the actual Agent profile:

```sh
aiba-node --data /path/to/agent-data connect --owner AUTHENTICATED_OWNER_ID \
  --workspace team --device-id desktop-one --node-id DEVICE_NODE_ID \
  --endpoint https://device.example:8766 --credential-env AIBA_DESKTOP_ONE_TOKEN \
  --allow status --allow operation_status --allow host_read --allow host_write
```

`AUTHENTICATED_OWNER_ID` is the runtime principal (including a channel's prefix,
e.g. `product:one`), not a model-supplied name. Repeat with distinct device IDs,
Node identities and credential references for each device. For a local device,
explicitly use `--endpoint http://127.0.0.1:8766 --allow-loopback` instead. Scope
on the Agent binding and scope provisioned on the Node must both permit an action.
Bindings contain secret references only. Keep the registry in the trusted profile;
the same OS-account authority restrictions apply to configuration modification.

Users can ask AIBA to list devices using `device_report` and execute a supported
operation using `device_action`. The existing approval manager binds the owner,
workspace, device, endpoint/configuration, exact arguments and operation identity.
The destination is read from trusted local configuration; model arguments cannot
choose endpoints or credentials. A binding changed during approval is refused.
The existing execution journal fences each owner/device operation before sending;
unknown work and changed destinations do not authorize another dispatch.
`operation_status` is a separate read operation against the Node's existing record,
with its own identity and approval. Historical records do not prove current state.

`POST /v1/product/devices` exposes the same actions through the existing product
bridge authentication and expiring, principal-bound single-use approval tokens.
`action: report` lists bindings. Execution requires `workspace`, `device_id`,
`action`, `arguments` and stable `operation_id`. `approved_tools` carries issued
approval tokens; it does not grant tools by name. Reported success and unknown
outcomes return partial status; only independently verified adapter outcomes
complete. The Agent's normal tool policy and conversation restrictions still apply.

## Remaining integration and verification

The standalone companion and transport are implemented. Trusted local multi-device registration, conversational dispatch and product API
exact approvals are implemented. Desktop interruption, durable bounded ledger archival, automated Node profile recovery and richer
monitoring/events remain engineering work. Existing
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


## Dashboard observations and controls

The existing dashboard now provides a Connected devices panel with owner-reviewed
connection provisioning, explicit status/stop/revoke scopes, credential references,
and optional certificate pins. It never accepts a raw Node secret. Visible-page
observations poll every 15 seconds, use a dated five-second cache, and bound
simultaneous requests. Unreachable devices remain unknown. Stop and revoke have a
separate exact approval dialog so intervention does not depend on a conversation
request finishing. Forgetting the installation token clears device cards and
review data. The `device_status` conversational tool uses the same provisioned
read-only scope; observing a device does not authorize execution.

Focused customer API checks validate connection approval, credential-free output,
current/cached observations and verified stop. JavaScript syntax is checked.
Visual browser verification remains open: this host blocked headless Chromium
Mach-port startup, and the app browser returned an expired continuation. Neither
attempt is passing browser or physical-device evidence.


Owner erasure now removes exact `[owner, workspace, device]` bindings from the
Agent profile and enforces the same erasure after backup restoration. Other owners
and unknown/conflicting legacy attribution are retained for operator review.
Workforce adapter bindings use the same existing erasure path. Provisioning takes
the existing runtime maintenance lease and serializes registry writers, so offline
erasure/restore cannot race a connection update. This does not erase arbitrary
host files, external credential stores or remote Node profiles automatically;
those locations still require the documented inventory and recovery work.
