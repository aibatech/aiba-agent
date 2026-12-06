# Standalone customer experience

Use the existing Windows/macOS/Linux installer from the authorized checkout,
then open the installed launcher. It starts the existing server and opens setup
with a tab-scoped installation token. The token controls this installation; it
is not a multi-user login or a product bridge credential. Source and container
installation paths are unchanged. Do not treat a review branch as a stable release.

## First run and provider setup

Choose free cloud, Ollama, or an existing provider. Existing hardware detection,
model discovery, atomic provider setup, encryption and tool-capability probe are
reused. Reopen **Connect a model** (`/setup`) without erasing history or resetting
completed setup. Existing-provider discovery suggests an available model; AIBA
retains automatic routing, and advanced model/routing controls remain available.
Connection/authentication/quota/tool-probe failures do not claim success.

Free guidance reads the current official sources, caches for six hours, and shows
its source/checked date. December 6 live verification found:

- [OpenRouter](https://openrouter.ai/pricing): 20 requests/minute and 50/day for
  the ordinary free allowance; the official collection explains higher limits
  after a credit purchase. Twelve currently zero-priced, tool-capable free models
  were returned by its public [model API](https://openrouter.ai/api/v1/models).
- [Groq free-plan limits](https://console.groq.com/docs/rate-limits): the two
  discovered GPT-OSS choices list 30 requests/minute, 1,000/day, 8,000 tokens/minute
  and 200,000 tokens/day. The account's actual plan/quota may differ.

Use the linked official signup/key page and a free-tier account. A paid account
can incur charges. Neither quota nor tool support is inferred from a model name;
activation still requires an actual tool-call probe. Missing changed-layout rate
information is withheld rather than invented.

Ollama guidance uses its [official installer](https://ollama.com/download), live
local tags and [documented model sizes](https://ollama.com/library/qwen3/tags).
Recommendations use conservative, explicitly estimated memory headroom at modest
context and available disk, including 0.6B/1.7B options for smaller systems.
Complex-task reliability is not guaranteed by fitting in memory. Downloads require
an explicit confirmation and a currently compatible choice, stream progress and
surface interruption/retry guidance. A missing daemon or insufficient space stays
visible; existing models can still be discovered. The browser must reach the AIBA
host, which is where Ollama and downloads run.

## Chief of Staff in the primary dashboard

Talk with AIBA using the existing scoped, persistent conversation. Exact approvals
resume persisted tasks instead of replaying the whole original prompt. The primary
workforce interface connects supported agents, shows declared interface capability
and observed availability, creates/prioritizes objectives, assigns dependencies,
explains selection/readiness, reviews contracts, dispatches approved work, displays
progress, reviews exact artifact versions, settles receipt-backed spend and exposes
safe reconciliation/retry/cancel/reassign controls. Unsupported transitions stay
blocked by the existing runtime. See [management contracts](CHIEF_OF_STAFF_MANAGEMENT.md).

The standalone owner token authorizes administrative access, but every mutation
still needs its exact, expiring, one-use durable approval. Configuration/authority
routes are not model tools. Models cannot supply owner identity, endpoints,
credentials or elevated authority through the ordinary workforce action tool.
Tool policy and personal blocked-tool settings are preserved. Remote credentials
are existing host environment references; their values never enter these forms.
A probe establishes endpoint connectivity, not internal tool visibility or success.

Set `AIBA_WORKER_ENABLED=true`, `AIBA_SUPERVISION_ENABLED=true` and provision
`AIBA_MASTER_KEY` through the existing secret mechanism for background grants.
The UI distinguishes configured versus running supervision and withholds the
background authorization control if the service/key is unavailable. Monitoring
uses existing events and bounded polling; the page refreshes every 15 seconds
only while visible and enabled. New grants never bypass limits, exact destinations,
permissions, independent review or unknown-effect reconciliation.

Usage distinguishes recorded AIBA model tokens, estimated prices, historical
reservation estimates and owner-settled cost. Missing external telemetry remains
unavailable. A reservation is not a provider billing balance or spend guarantee.

## Voice, messaging and accessibility

Browser dictation requires an explicit opt-in, a supported secure-context browser,
microphone permission and the browser's speech service. Audio may leave the device
through that service. The transcript is editable and only sent after **Send**;
AIBA receives the existing voice-originated text envelope. Playback uses browser
voices, supports stop/interruption and never autoplays a reply. Unsupported APIs,
denied permission, missing microphones and network failures retain a typed path.
No unnecessary separate speech service or native-client repository was created.

Telegram and WhatsApp use the existing allowlists, authentication, webhook signature
checks and duplicate handling. Incomplete optional configuration does not prevent
dashboard startup. Setup guidance lists exact host variables and the WhatsApp route.
Enabled/configured is never labelled delivered or independently verified.

Focused Chrome checks completed a local deterministic worker workflow through
artifact acceptance, source-backed free discovery, Escape-to-decline/focus behavior,
320px layouts with no horizontal overflow, dependency checkboxes and speech playback
start/end events. The chat reply was a labelled provider fixture, not live inference.
Five focused API scenarios reuse existing stores, approvals, reference worker and
HTTP fixtures. Affected tests: 72 passed / 14 subtests; MCP/setup compatibility:
27 passed / 5 subtests. These selections overlap; they are not a summed suite count.
Pyright and focused API type checks, capability consistency, secret scan, JavaScript
syntax and existing high-severity Bandit checks pass. Exact CI is recorded in the
completion tracker after it finishes.

Physical microphone/transcription, audible output, live cloud account activation,
a real Ollama pull, live messaging and native/assistive-device certification remain
external checks listed in [the remaining-work register](REMAINING_WORK.md). No
universal accessibility, live-agent productivity or production-readiness claim.


Verified head `2e935dab619057b3b59fb8af0181f619fa6b81c3`: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/47663775962) passed all 12 jobs,
including all nine OS/Python combinations; [MCP SDK](https://github.com/aibatech/aiba-agent/actions/runs/47663775916) passed. This evidence
covers the tested implementation and fixtures. The final evidence-only commit
changes documentation, not source or tests. No remaining physical/account check
is claimed as complete and no stable release/deployment occurred.
