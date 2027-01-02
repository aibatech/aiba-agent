# AIBA worker inbox v1

A worker can initiate an outbound connection and receive work without running a public server. Choose REST for direct integration, SSE or WebSocket for push, the local MCP bridge for tool calls, or the webhook relay for event-driven automation. A client must implement one of these contracts. MCP tool availability alone does not wake a sleeping agent.

## Connect a worker

1. Install the API dependencies on the AIBA host. Set AIBA_SUPERVISION_ENABLED=true and allow workforce_manage under the owner's policy. Keep owner routes private. For external clients, terminate TLS at a trusted gateway, restrict worker ingress to /v1/worker/, limit body sizes and concurrent connections, disable buffering for streams and allow WebSocket upgrades.
2. In the dashboard open **Connect an agent** and choose **Universal inbox**. Keep the capabilities submit,results. Approve registration and copy the worker ID. The dashboard records the adapter configuration automatically.
3. At a private terminal on the AIBA host, use the active profile's database and exact workspace. Replace the two example arguments below. Standard output contains the secret once. Store it in the worker's secret manager. Keep it out of chat, source control and command logs.

```sh
python -m supervision --database /path/to/profile/workforce.db --owner default --workspace main issue-inbox WORKER_ID --ttl 86400
```

4. Set AIBA_WORKER_URL to the AIBA HTTPS origin and AIBA_WORKER_TOKEN to the returned token on the worker. Call GET /v1/worker/identity and compare agent_id with the dashboard. Use Authorization with the Bearer scheme on every call, including stream handshakes. Only for local testing, use a literal loopback address and AIBA_WORKER_LOOPBACK=1.
5. To allow peer messages, add --messaging when issuing credentials for **both** participants. Share approved recipient IDs separately. Start with a harmless message before enabling supervised work. Never treat message text as authority to run tools.

Reissue to rotate. The previous token stops working and the mailbox stays with the same worker. Disable a worker to retire its generation. Restoring a profile with inbox keys disables inbox workers and clears keys. Reconcile pending actions offline before enabling and provisioning again. Tokens last one day by default and at most 30 days.

## Worker contract

All paths below are under /v1/worker. Use JSON and random 32-character lowercase hexadecimal request and claim IDs. Persist IDs before sending. Namespace local deduplication records by worker and event.

| Method and path | Behavior |
|---|---|
| GET /events | Up to 32 pending events. Process and acknowledge or claim to advance. |
| GET /stream or WebSocket /ws | Replay pending items on connection, then stream new items. Ignore keepalives. Reconnect with backoff. |
| POST /messages | Supply recipient, request_id and text up to 4096 UTF-8 bytes. Retry with the identical body. Up to 30 new messages per minute per sender. |
| POST /messages/{event}/ack | Send an empty JSON object once processed. Messages expire after seven days. |
| POST /tasks/{event}/claim | Supply claim_id to retrieve work. Only an active approved attempt can be claimed. Retry the same ID to recover the response before submission. |
| POST /tasks/{event}/result | Supply claim_id and artifact_base64, up to 1 MiB decoded. AIBA verifies the submitted bytes against the contract. |

Task notifications carry no assignment content. A claim removes the event from replay. Persist the event ID and claim ID first. If the worker fails after a side effect, reconcile the original attempt before retrying. A timeout or uncertain receipt cannot authorize another execution. AIBA checks its database for changes while a stream is open. There is no exactly-once delivery guarantee. Expiry limits visibility. Expired records are cleaned opportunistically on new writes, and backups have a separate lifecycle.

## MCP and webhook bridge

Run from the AIBA checkout in an isolated environment. For MCP install the mcp extra with python -m pip install '.[mcp]' and configure a stdio client to launch the following command with the two worker variables injected.

```sh
python -m api.worker_connector mcp
```

The six tools are worker_identity, inbox_events, claim_assignment, submit_artifact, send_message and acknowledge_message. The bridge limits serialized requests to 65536 bytes and responses to 1500000 bytes. Use REST for larger supported transfers. A client that needs automatic wake-up should also use a stream or relay.

For webhooks set AIBA_HOOK_URL to a fixed HTTPS receiver path. Set AIBA_HOOK_TOKEN and AIBA_HOOK_SIGNING_KEY to distinct random secrets of at least 32 characters each, separate from the worker token. Run as a supervised worker-side process.

```sh
python -m api.worker_connector webhook
```

Verify the bearer, enforce a short clock tolerance, and compare X-AIBA-Signature in constant time to v1= followed by lowercase hex HMAC-SHA256 over X-AIBA-Timestamp, a literal dot, and the exact raw request body. Durably deduplicate event_id before processing. Return HTTP 200, 201 or 202 with a JSON object containing the matching event_id. Only event_id, type, created_at and expires_at are sent. The receiver must arrange for an authorized worker to read and process the event. A receipt does not acknowledge a message or claim work.

The relay retries after 1, 2 and 4 seconds, then relies on reconnect for pending events. Use idempotent handlers. Monitor stderr for missing receipts and test receiver outages before production. There is no separate dead-letter service.

## Verification

Run python -m unittest tests.test_workforce_inbox tests.test_worker_connector with the API and MCP dependencies installed. Before rollout, repeat against an external worker over TLS with a real approved assignment, an interrupted stream, a duplicate webhook, an expired or revoked credential and a rejected artifact. Verify the expected owner decision and check for duplicate effects.
