# Chief of Staff management

The primary AIBA runtime and the existing `python -m supervision ... serve` command share one supervision implementation. It uses the existing registry, queue, dependencies, exact approvals, encrypted grant inbox, budget reservations, artifact versions, independent hash checks, owner reviews, recovery and privacy/backup mechanisms. Nexus is optional. No model inference is used for routine supervision.

## Primary runtime setup

Set `AIBA_WORKER_ENABLED=true` and `AIBA_SUPERVISION_ENABLED=true`, provision `AIBA_MASTER_KEY` through the existing deployment secret mechanism, then start the normal `python main.py --serve` runtime. Monitoring can operate without an encryption key; background mutations cannot obtain valid durable grants without one. Configuration does not authorize dispatch.

Register actual agents through the standalone dashboard’s **Connect an agent** form, or the existing supervision CLI. The dashboard’s authenticated operator routes bind the installation owner and use durable exact approvals; no product bridge secret is exposed to the browser. The trusted operator sets workspace authority and budget with `policy`, and provisions `DATA_DIR/workforce-adapters.json` outside sandbox write scopes. Its keys are JSON-encoded `[authenticated_owner, workspace, registered_agent_id]` tuples. For example:

```json
{
  "[\"default\",\"business\",\"REGISTERED_AGENT_ID\"]": {
    "type": "http",
    "endpoint": "https://worker.example.invalid/aiba",
    "credential_env": "WORKER_TOKEN"
  }
}
```

Replace placeholders with the actual registered identity, reviewed endpoint and process-environment variable name. Product clients must use the authenticated `user_scope`, not assume `default`. Credentials never belong in JSON, prompts, command arguments or source control. The existing HTTP transport pins public HTTPS destinations, refuses redirects/proxies and bounds payloads and execution. Literal loopback HTTP requires `allow_loopback: true`; private remote gateways can be reached through an owner-managed local tunnel.

## Supported contracts and remaining live verification

| Adapter | Exact interface | Authorization / owner action needed |
|---|---|---|
| `http` | Existing `aiba-workforce-v1`: GET `BASE/capabilities`, POST `BASE/assignments`, GET `BASE/assignments/{attempt}`; POST `BASE/assignments/{attempt}/cancel` only when advertised | Supply a real worker base URL and scoped bearer credential via `credential_env`; validate durable attempt-ID deduplication, artifact results and any advertised cancellation. |
| `openclaw` | POST `BASE/v1/chat/completions`; GET `BASE/v1/models` for optional target/connectivity checks. Configure `target`, such as `openclaw/default`. | Enable `gateway.http.endpoints.chatCompletions.enabled` on the owner-controlled Gateway and provision its token/password as the referenced bearer credential. Use the real local Gateway port or a local tunnel with explicit loopback opt-in. This endpoint has operator authority; it does not create narrower agent permissions. |
| `hermes` | POST `BASE/v1/runs` with `Idempotency-Key`; GET `BASE/v1/runs/{run_id}`; GET `BASE/v1/runs/{run_id}/events`; POST `BASE/v1/runs/{run_id}/stop`. GET `BASE/health` establishes liveness only. | Enable the documented API server and provision the profile's `API_SERVER_KEY` under the referenced AIBA environment name. Supply the actual base URL; include `/p/PROFILE` when using profile routing. Verify the installed version's run/status/event contracts and credential scope. |
| `compatible` | Documented non-streaming OpenAI Chat Completions agent endpoint at `BASE/v1/chat/completions`, with explicit `target` | Supply the actual agent service URL, bearer reference and compatible target. This is not a claim that an arbitrary model endpoint has agent tools or execution access. |
| Optional Nexus | Existing operator-configured MCP `read_board`; existing `mcp_call` remains the gated route for separately documented task tools | Supply the real MCP URL or approved stdio bridge command, runtime authentication and an authorized populated test project. The desktop connector credential is not automatically available to the deployed runtime. No proprietary HTTP endpoints are assumed. |

Contract references: [OpenClaw](https://docs.openclaw.ai/gateway/openai-http-api) and [Hermes](https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server), checked 2026-12-05. Deterministic contract fixtures verify these client paths; no installed vendor release or live model quality is certified.

Native adapter JSON uses the same endpoint/credential/loopback fields. Set `type` to `openclaw`, `hermes` or `compatible`; chat adapters also require `target`. OpenClaw and compatible synchronous chat do not advertise status recovery, cancellation, internal activity or hard spending enforcement. A lost response remains unknown and is never automatically reissued. Hermes records its native run ID before monitoring. SSE retains only bounded activity metadata, discards previews/deltas, and falls back to bounded GET polling; final artifacts always come from the exact status response. A `stopping` acknowledgement is not confirmed cancellation. Local reservations are not provider-side spending guarantees; external gateway policy and owner-reviewed receipts remain necessary.

## Owner conversation and approvals

Use the existing `workforce_report` and `workforce_manage` tools, or the existing authenticated POST `/v1/product/workforce` route. Identity comes from the authenticated runtime; the model cannot provide an owner, endpoint, credential, authority or higher budget.

1. Create an owner objective and priority. Use `plan` to inspect eligible agents or `delegate` to propose a capability-constrained selection. Selection is shown in the exact approval operation. Unknown expertise and availability remain labeled.
2. Create assignments with explicit criteria, capabilities and dependencies. Only verified accepted predecessors release dependencies. The queue retains objective priority ordering; scheduling balances configured workloads and owner scopes.
3. Review `contract` and `operation`. Choose a complete expected SHA256 or explicit owner review. Check `eligibility` for authority, stop state, dependencies, capability, deadline, workload and budget blockers.
4. Approve `authorize` for the exact assignment to queue an expiring, encrypted, single-use dispatch grant. Foreground `dispatch` remains available. Authorization alone is not execution; missing/expired grants do not automatically dispatch work or lift authority.
5. Inspect immutable `artifacts` and use `review` with the exact attempt, version, digest and decision. Open-ended acceptance requires explicit owner review; producer claims never establish verification. Use `objective_priority`, `deadline`, `requirements`, `workload_limit` and exact receipt-backed `settle_cost` when appropriate.

The service wakes on local management events and completion, polls configured observations in bounded round-robin batches, and uses bounded worker concurrency. Health establishes connectivity only. Unresolved remote work continues to occupy capacity and budget. Missed deadlines, stale responses, failures, pending reviews, reported cost overruns and settled budget overruns produce recorded risks and actionable recommendations. Known-unavailable agents are excluded. Confirmed results and owner reviews persist across restarts and inform subsequent recommendations; unresolved effects do not count as verified terminal successes. Persisted workspaces continue to be recovered and monitored if every adapter goes missing or the configuration cannot be loaded. Without an adapter, the service does not poll, dispatch, cancel, replay, or settle an uncertain remote action; it records local risk and keeps any unresolved reservation. The supervision CLI only touches its selected owner/workspace.

Changed executive summaries are published as owner/workspace-tagged `workforce_briefing` events on the existing authenticated management event stream. These contain compact objective, availability, policy and attention records. Reports remain available in conversation. This does not claim unsolicited delivery to an unconfigured chat channel; existing scheduling/connectors remain the route for owner-requested recurring delivery.

## Intervention, retry and recovery

`cancel` and durable `authorize` with `control: cancel` require the exact current attempt and destination. The latter queues an owner-approved intervention for the service; it does not issue standing blanket authority. No automatic external cancellation or reassignment occurs solely because a model diagnoses a stall. `reconcile` queries the recorded remote operation and never resubmits it. Unsupported cancellation remains explicit, and its reservations stay held.

For a Hermes creation ACK lost before the run ID was saved, inspect the actual gateway receipt and use approval-gated `bind_receipt` with assignment, exact attempt, native `remote_id` and the matching external record. This is labeled owner-reviewed correlation, not independent success. Follow with GET-only reconciliation and ordinary deliverable verification. Never guess a run ID or replay creation to obtain one.

Use `reopen_blocked` only for a proven non-dispatched attempt. `retry` of a known terminal failure requires a contract explicitly reviewed as `operation_class: artifact_only`; external-effect contracts default to withholding failure replay. This classification is an owner policy statement, not an OS sandbox guarantee. Unknown effects never qualify. Every retry changes the revision fingerprint, retains prior costs/history and requires fresh dispatch approval. Safe `reassign` requires a terminated/non-dispatched/reviewed attempt; a failed artifact-only attempt also qualifies. A replacement requires a new contract, destination binding and grant. The CLI exposes `plan`, `retry` and `contract --operation-class`; existing revision/reassignment commands remain supported.

Shutdown stops new dispatch and retains maintenance leases while bounded external work is still finishing. It does not assert remote rollback. Standard stopped-profile backup, restore and owner erasure still cover the existing workforce tables. Restore does not resurrect consumed grants.

## Optional Nexus configuration

Provision the existing MCP client through `config/mcp_servers.json`, `AIBA_MCP_ENABLED`, remote opt-in when applicable, tool permissions and explicit operator-maintained schemas. HTTP MCP optionally accepts `credential_env`, resolved at call time to a bearer access token. Its name must pass the existing environment-reference policy; `NEXUS_REF` is an example. Credential-bearing connections refuse redirects and inherited proxies, and redact the resolved value from returned errors/output. OAuth acquisition/refresh remains with the actual authorized deployment or stdio broker; do not invent token endpoints.

`DATA_DIR/workforce-nexus.json` maps JSON-encoded `[owner,workspace]` keys to `{"server_id":"configured_nexus_server","project_id":"authorized_project"}`. `workforce_manage` action `nexus` calls the actual `read_board` contract through the ordinary registry/MCP approval gates, and filters to that project. External board states do not verify local deliverables. Existing Nexus task tools can still be used through their separately allowed, approved MCP contracts; this adapter does not invent a native autonomous task-monitoring API.

This session's connected `read_board` succeeded but returned no permitted projects or tasks. Remaining real Nexus verification needs an authorized populated project ID, runtime MCP endpoint/bridge, actual token/OAuth access and the relevant tool/project grants. None of those is required for independent AIBA deployment.

## Track AIBA’s own background workers

The standalone dashboard’s **Background workers** panel tracks AIBA’s bounded internal workers across the owner’s tasks. Queue and completion records remain visible after chat returns; new work fills freed slots without starting duplicate workers. Another runtime viewing the same profile cannot take over its live worker queue. On restart, uncertain or unstarted work is marked interrupted or cancelled rather than replayed. The owner can approve a stop request for an exact worker; an already-started provider or tool call is not undone. The panel never displays raw objectives or tool transcripts, and worker summaries are not independently verified deliverables.
