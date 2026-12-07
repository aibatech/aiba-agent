# E10 supported outcome verification

Implementation: `897cac7` on `codex/production-readiness` (descends from `e7a4d43`).
No permissions or approvals were removed. No model, external account, recipient,
or real agent was contacted for these tests.

`ToolResult.outcome`, conversation tool feedback and durable task actions now
distinguish `attempted`, `reported_success`, `verified_success`, `failed` and
`unknown`. Only verified postconditions can complete consequential task actions.
A failed or unavailable observation never authorizes another mutation. Existing
exact-attempt, owner-bound reconciliation remains required for uncertain effects.
Interrupted actions retain their fence and become unknown on recovery.

| Domain | Independent observation | Scope / unsupported cases |
|---|---|---|
| Browser | Type/select read the actual field value; click/submit accept an approval-bound `postcondition` containing exact URL or selector with text/value/visibility. Readback waits up to a bounded deadline without repeating the action. | Click/submit require a transition: preexisting confirmation text cannot certify a no-op. DOM state proves that requested state, not an unseen backend transaction. Unspecified outcomes remain unverified. |
| Desktop | Pointer movement reads the actual pointer position when supported; existing clipboard readback remains in place. | Coordinate clicks, keystrokes and application business effects without a readable contract remain unknown and require existing exact owner reconciliation. No screenshot narrative is treated as proof. |
| Slack | Exact channel/timestamp from POST receipt, then GET conversations.history and compare timestamp/content. | Needs channel history access; missing scope/rate-limit/read timeout is unverified. This proves a stored message, not human receipt. [Official contract](https://docs.slack.dev/reference/methods/conversations.history/). |
| Discord | GET exact channel/message from POST receipt, compare identity/channel/content. | Needs authorized channel history access. Missing/changed content cannot pass. [Official contract](https://docs.discord.com/developers/resources/message#get-channel-message). |
| Telegram | Journal sendMessage receipt without claiming independent delivery/readback. | Bot API send receipt is reported success; no getMessage or delivery API is invented. [Official Bot API](https://core.telegram.org/bots/api#sendmessage). |
| WhatsApp | Existing signature-verified webhook; exact configured phone-number ID, allowlisted recipient and previously bound message ID; delivered/read states verify delivery. | sent/POST receipt is unverified; failed is failure. Wrong account/recipient/message and reordered failure after delivery cannot certify/downgrade delivery. [Official status contract](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages). |
| External assignments | Current attempt/version, complete artifact hash and existing accepted owner review or owner-reviewed expected SHA256; recheck retained bytes' integrity. | Agent completion flags alone remain reported success. Wrong, missing, stale or corrupted artifacts cannot become independently verified. Existing reviewed AIBA/OpenClaw/Hermes contracts and GET-only recovery are reused. |
| MCP extensions | Owner-configured separate read-only tool, receipt-derived lookup arguments, exact receipt identity plus requested argument comparisons. Uses normal schemas, allowlists, approval and transport gates. | A prose success claim, mutation receipt, unavailable observer, ambiguous/truncated JSON or mismatched record cannot verify success. Remote annotations cannot grant read-only status. |

Connector sends journal before POST using the existing TaskStore, with the actual
principal as owner. Stable `operation_id` is required to identify a retry; callers
must retain it. IDs are automatically carried from supported inbound event IDs.
Redelivered events are fenced before agent execution, preventing duplicate tools
as well as duplicate replies across restart. A call without an ID is a new explicit
operation. Crash/timeout fences favor inspection over automatic replay; they do
not claim exactly-once delivery from an integration without that contract.

## Owner-maintained MCP verification example

Configure actual tool names and fields supported by the installed server. This
example uses the existing deterministic record fixture, not an invented vendor API:

```json
{
  "create_item": {
    "enabled": true,
    "requires_approval": true,
    "input_schema": {"type":"object","properties":{"id":{"type":"string"},"text":{"type":"string"}},"required":["id","text"],"additionalProperties":false},
    "verification": {
      "tool": "get_item",
      "arguments": {"id":["id"]},
      "equals": [
        {"path":["id"],"receipt_path":["id"]},
        {"path":["text"],"argument_path":["text"]}
      ]
    }
  },
  "get_item": {
    "enabled": true,
    "read_only": true,
    "requires_approval": false,
    "input_schema": {"type":"object","properties":{"id":{"type":"string"}},"required":["id"],"additionalProperties":false}
  }
}
```

Local validation: 146 focused tests and 13 subtests passed across execution,
browser, computer, messaging, MCP, supervision, privacy/replay and security
boundaries. The final ingress/recovery follow-up passed 50 focused tests and 2
subtests. Project Pyright: zero errors/warnings. The MCP test includes actual SDK
stdio sessions against the persistent fixture, not a vendor/model certification.
Attempted real Chrome DOM validation was blocked by the host sandbox at launch;
it is not a passing UI/device certificate. Credentialed message readback, real
agent deliverables and actual desktop/browser environments still need their
authorized existing acceptance checks. E10's full certification remains open;
supported verification engineering is implemented. Overall release HOLD is unchanged.

Existing CI on exact implementation `897cac78e6e14e4e2b7220ccf5b7a3828aebe1f9`:
[Production Gate 47747658930](https://github.com/aibatech/aiba-agent/actions/runs/47747658930)
and [MCP SDK 47747658832](https://github.com/aibatech/aiba-agent/actions/runs/47747658832)
passed. This was the existing CI run triggered by the implementation push, not
another general readiness audit or a repeated local full-suite run.
