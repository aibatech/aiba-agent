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

## Private pairing behind a home router

Sign both computers into the same private Tailscale network. The Node uses the
Tailscale CLI, MagicDNS name and managed HTTPS service. Permit the AIBA host to
reach the device in the tailnet policy. Use a dedicated tailnet device with an
unused Serve configuration. The companion refuses an existing Serve or Funnel
configuration. The Node listener binds to an ephemeral loopback port.

For a new managed Node, run these commands on the device, choosing its actual
workspace and the actions the owner wants to grant.

```sh
aiba-node --data /private/node-control init --owner default --workspace /private/node-work --allow status --allow operation_status --allow stop --allow revoke
aiba-node --data /private/node-control enable
aiba-node --data /private/node-control serve-private --invite
```

In the dashboard open **Pair a private device**, enter a device name, paste the
invitation, and review the hostname, identity and actions. The invitation expires
in five minutes and can be claimed once. AIBA needs its existing installation
master key to encrypt the resulting credential. The device generates a private
key file when initialized without an environment reference. The foreground
service remains running after enrollment. On subsequent starts use
`serve-private` without `--invite`. A new invite grants access to this same
device credential. Local and remote revocation remove all its action grants.

## Effect history, backups and upgrades

Stop the Node service before offline maintenance. Use a trusted backup location
outside its execution workspace. These commands act on replay metadata. Manage
workspace files, OS credentials and operating-system configuration separately.

```sh
aiba-node --data /private/node-control ledger-archive
aiba-node --data /private/node-control ledger-backup /private/backups/node-2026-12-15.sqlite
aiba-node --data /private/node-control ledger-restore /private/backups/node-2026-12-15.sqlite
```

Archival moves finished rows to an indexed archive in the same database.
Attempted effects remain fenced. Both tables participate in lookup and backup.
A backup requires a fresh output filename. Same-device restoration merges
records transactionally, retains later effects and live nonces, and rejects
conflicting fingerprints or final outcomes. A snapshot only covers work recorded
through its capture time. Keep the current ledger for same-identity recovery.

After total device loss, retire the old binding and initialize a fresh disabled
managed Node. Import history with `ledger-recover SNAPSHOT --retired-node OLD_NODE_ID`
under that new profile, review unresolved work, then enable and pair the new
identity. Legacy JSON journals and version-one SQLite ledgers upgrade on open.
The migration commits the new ledger before marking the format. Keep the
ledger-compatible binary and data together during rollback.

## Device selection and assignment

The dashboard's **Choose a device for work** panel and the conversational
`device_status` tool select ready, scoped devices using authenticated observations.
Supported constraints include logical CPUs, available memory, disk space, measured
free dedicated GPU memory and an installed Ollama library model tag. Missing
measurements cannot satisfy a positive minimum. NVIDIA dedicated memory requires
a supported system installation of `nvidia-smi`. Installed manifests describe
local inventory. Running inference requires separate authorization and capacity.
The standalone Node package includes the cross-platform memory probe.

Pass the selected device ID and the same `requirements` with `device_action`
or the product device API. Exact approval includes the requirements. The Node
checks them again under its execution lock before starting the effect. Selection
alone makes no reservation. A changed device or destination needs a fresh grant.

## Implemented contract

`POST /v1/action` accepts bounded JSON with `node_id`, `operation_id`, `action`,
`arguments` and optional resource `requirements` for work. The receiver rejects a different target identity before dispatch,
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
inspect an external destination or upgrade an unknown result. The SQLite ledger has no lifetime operation-count limit. Retain it with the device
identity and follow the recovery procedures above.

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
already sent. Desktop actions run in a supervised child process. The parent polls authority
every 100 ms and imposes a 15-second deadline. Stop terminates a stalled worker.
Input already delivered to the OS, applications opened by the OS, and earlier
external effects can persist. Interrupted actions retain an unknown outcome.
Remote `stop` and `revoke` actions are supported when both device-local and
Agent binding scopes explicitly include them. The bounded concurrent listener
keeps status/control responsive while one execution lock serializes work. Stop
waits briefly for active execution to end; if it remains active, interruption
stays reported/pending. Authorized status remains readable after stop until
revocation. Status and operation observations use short-lived transport nonces. Status reports ready,
busy or stopped, plus measured resources. Unavailable measurements remain null.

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

Private pairing, replay-preserving maintenance, supported desktop interruption,
resource-aware assignment and browser workflow evidence are recorded in
[the remaining-work register](REMAINING_WORK.md). Physical-device acceptance
uses the owner's intended OS account, permissions and network.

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
Hosted Chromium exercised the standalone dashboard over real HTTP and fixture TLS,
including private pairing, device selection, stop, revoke, mobile layout and token
removal. The exact run is recorded in the remaining-work register.


Owner erasure now removes exact `[owner, workspace, device]` bindings from the
Agent profile and enforces the same erasure after backup restoration. Other owners
and unknown/conflicting legacy attribution are retained for operator review.
Workforce adapter bindings use the same existing erasure path. Provisioning takes
the existing runtime maintenance lease and serializes registry writers, so offline
erasure/restore cannot race a connection update. This does not erase arbitrary
host files, external credential stores or remote Node profiles automatically;
those locations still require the documented inventory and recovery work.
