# AIBA Agent — Your Open-Source AI Chief of Staff

**You run the business. AIBA runs your AI workforce.**

AIBA Agent is an open-source, self-hosted AI Chief of Staff designed to help you manage, coordinate, and improve your AI workforce from one place.

Instead of constantly switching between AI agents, assigning tasks manually, checking progress, and managing costs, give AIBA your objectives and let it help coordinate the work within the authority you grant it.

> **Status:** Active development — **not yet production-certified**. [`PRODUCTION_GATE.md`](PRODUCTION_GATE.md) is authoritative for release and certification status. AIBA Agent operates independently of AIBA Nexus and is model-agnostic (bring your own cloud provider or local Ollama / OpenAI-compatible server).

### 2-minute Quick start

**Local (`pip`)** — Python 3.11+ required:
```bash
python -m venv .venv && . .venv/bin/activate
pip install -e '.[api]'
cp .env.example .env
export AIBA_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AIBA_MASTER_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python main.py --serve
```

**Docker Compose:**
```bash
cd deployment
export AIBA_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AIBA_MASTER_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose up --build -d
```

Open the local dashboard on port `8765`, enter `AIBA_API_TOKEN`, and connect any supported model provider. See [Quick start](#quick-start) and [Docker deployment](#docker-deployment) below for full details.


## Your AI workforce, managed.

AIBA is designed to work alongside your existing AI agents, not replace them.

| Responsibility | What AIBA is designed to do |
| --- | --- |
| Workforce management | Understand connected agents, their tools, capabilities, permissions, and availability. |
| Intelligent delegation | Recommend the right agent or model for each assignment based on suitability, workload, cost, and evidence. |
| Coordination | Organize assignments, dependencies, handoffs, and priorities across agents. |
| Continuous supervision | Monitor progress, identify stalled work, and intervene within owner-approved policies. |
| Quality control | Verify deliverables and distinguish reported success from independently confirmed outcomes. |
| Resource management | Track available token usage, budgets, model costs, and workload. |
| Organizational memory | Retain objectives, decisions, corrections, and lessons from verified outcomes. |
| Executive reporting | Explain what is happening, what needs attention, and what decisions the owner needs to make. |

## How it works

```mermaid
flowchart TD
    O["You — objectives and authority"] --> A["AIBA Agent — AI Chief of Staff"]
    A --> B["Engineering agents"]
    A --> C["Research agents"]
    A --> D["Marketing and operations agents"]
    B --> E["Results and evidence"]
    C --> E
    D --> E
    E --> A
    A --> F["Executive briefings and approvals"]
    F --> O
```

AIBA's intended supervisory cycle is **Observe → Evaluate → Decide → Act → Verify → Learn**.

For example, ask AIBA to review your workforce, recommend who should handle a project, monitor progress, and flag decisions requiring your approval. Available actions depend on the connected agents, supported interfaces, and your permissions.

## Bring your own AI

Use supported cloud providers or local models through Ollama and compatible inference servers. AIBA is designed to remain model-independent, with no mandatory AIBA subscription or hosted account. Third-party providers may charge for usage; local inference requires suitable hardware.

AIBA Nexus is an optional companion workspace for agent collaboration. AIBA Agent is designed to operate independently.

## Development status

AIBA is transitioning from a general autonomous-agent runtime to an AI Chief of Staff. The existing runtime supports persistent memory, model routing, tools, jobs, schedules, approvals, an authenticated API, and a dashboard. The Chief of Staff development work adds workforce supervision, durable assignments, handoffs, monitoring, and evidence-based reporting.

**Production certification is not complete.** The full supervisory vision, real-agent compatibility, generalized outcome verification, and other acceptance requirements remain under development or validation. Do not assume every capability above is available in the default branch or every external integration.

- [Chief of Staff development branch](https://github.com/aibatech/aiba-agent/tree/codex/production-readiness)
- [Production gate](PRODUCTION_GATE.md)
- [AIBA Nexus](https://aibanexus.com)

## Get started

Install AIBA using the instructions below, connect a supported model, and explore the available runtime capabilities. Review the security and permission settings before enabling autonomous actions.

## Soul and personal profiles

`SOUL.md` defines AIBA's shared character: warm, concise, capable, playful, honest, and nontechnical by default. Each Telegram or WhatsApp user receives a separate private profile in `agent_system/profiles/`. A human-readable `*-USER.md` mirror makes the remembered preferences inspectable while the JSON file provides reliable runtime state. The entire profiles directory is excluded from Git.

On first contact, AIBA asks one short question at a time to learn the user's name, work, main goal, and communication preference. Onboarding resumes after restarts. Use `/profile` to review the profile, `/memory pause` or `/memory resume` to control learning, and `/skip` to defer onboarding. `USER.example.md` documents the format without containing personal information.

## Telegram and WhatsApp

Telegram uses long polling, so it can run from a computer behind a home router without opening a public port. Create a bot with Telegram's official `@BotFather`, add its token and the numeric owner ID to `.env`, and then either run `python main.py --telegram` or set `AIBA_TELEGRAM_ENABLED=true` while running `python main.py --serve`.

```env
AIBA_TELEGRAM_ENABLED=true
AIBA_TELEGRAM_BOT_TOKEN=replace_me
AIBA_TELEGRAM_ALLOWED_USERS=123456789
```

WhatsApp uses Meta's official WhatsApp Cloud API. Configure a Meta app and business phone number, route an HTTPS webhook to `/v1/connectors/whatsapp/webhook`, subscribe it to WhatsApp `messages`, and use the same value for Meta's webhook verification token and `AIBA_WHATSAPP_VERIFY_TOKEN`.

```env
AIBA_WHATSAPP_ENABLED=true
AIBA_WHATSAPP_ACCESS_TOKEN=replace_me
AIBA_WHATSAPP_PHONE_NUMBER_ID=replace_me
AIBA_WHATSAPP_VERIFY_TOKEN=replace_with_a_long_random_value
AIBA_WHATSAPP_APP_SECRET=replace_me
AIBA_WHATSAPP_ALLOWED_NUMBERS=15551234567
```

Both connectors accept private text only from explicit owner allowlists. WhatsApp webhooks require Meta's `X-Hub-Signature-256`, duplicate message IDs are ignored, connector secrets remain in the local `.env`, and replies are sent without rich-text parsing. Remote messages use AIBA's non-interactive security posture: approval-requiring tools remain denied rather than being automatically approved.

## Production posture

The runtime includes production-gate automation and owner-authenticated Telegram and WhatsApp communication. Its operational foundation includes versioned database migrations, verified backup/restore, local crash reports and metrics, readiness checks, cross-platform certification, opt-in live-provider tests, load/soak testing, security scanning, portable skill contracts, and credential-gated signed releases.

The repository is release-candidate capable, not automatically Certified. `PRODUCTION_GATE.md` is authoritative. A platform or provider receives a Certified label only after its generated evidence passes on the actual target. Signed release packaging and certification require a completed signing pipeline and owner-controlled signing identities.

## Install

- **Windows:** double-click `Install-AIBA-Windows.bat` (Python 3.11+ required).
- **macOS:** right-click `Install-AIBA-macOS.command`, choose Open, and approve it (Python 3.11+ required).
- **Linux:** run `chmod +x install-linux.sh && ./install-linux.sh` (Python 3.11+ required).
- **Docker:** run `install-aiba-docker.sh`, or double-click `Install-AIBA-Docker.bat` on Windows (Docker Desktop/Engine required).

Every installer creates a private API token and credential-encryption key, performs a health diagnosis, starts AIBA, and opens the first-run provider wizard. Secrets remain on the installation.

## Updates and VPS deployment

Native installs can periodically check an HTTPS update manifest, verify the archive SHA-256, stage it, and apply it safely on restart while retaining a local backup. Configure `AIBA_UPDATE_MANIFEST_URL`; set `AIBA_AUTO_UPDATE=false` for notify-only mode.

The dashboard includes launch buttons for major VPS providers. After publishing a release, set `AIBA_RELEASE_URL` and `AIBA_RELEASE_SHA256` to enable a downloadable cloud-init installer. Docker installations update by rebuilding or pulling the image, preserving the data volume.

Run `python main.py --doctor` at any time for clear, machine-readable errors and suggested fixes.

## Model Provider Manager

Users can add unlimited provider connections and models from the dashboard or API. Supported presets include OpenAI, Anthropic, Google Gemini, xAI, OpenRouter, Groq, Mistral, DeepSeek, Together AI, Perplexity, Azure OpenAI, AWS Bedrock, Ollama, LM Studio, and custom OpenAI-compatible endpoints.

- API keys can be read from environment variables or encrypted in `providers.db` with `AIBA_MASTER_KEY`.
- Plaintext stored keys are never returned by the API or dashboard.
- Models carry capabilities such as `text`, `tools`, `code`, and `vision`, context-window metadata, priorities, and per-million-token prices.
- Auto routing classifies coding, research, vision, creative, reasoning, and general tasks.
- Routing strategies include Balanced, Quality, Lowest Cost, Lowest Latency, and Manual.
- Rules support required capabilities, preferred model order, and cost ceilings.
- Failed requests automatically fall through to the next eligible model.
- Provider health moves through unknown, healthy, degraded, and unhealthy states.
- Usage records capture provider, model, task type, tokens, estimated cost, latency, success, and errors.
- Provider connection tests, remote model discovery, route previews, and 1–365 day usage summaries are available through authenticated endpoints.

### Discovery-aware, atomic provider onboarding

Connecting a provider via the dashboard (`POST /v1/setup/provider`) or the onboarding
helper (`onboarding.providers.connect_provider_atomically`) is now **idempotent and
discovery-aware**:

- Before a default model is chosen, AIBA calls the provider's **live model-discovery
  endpoint** (`/v1/providers/{id}/discover-models`) and registers a model that is
  **currently available**, rather than relying on a hardcoded model id that may have
  been deprecated by the vendor.
- The provider is **reused when already present** and created only when absent; models
  are likewise upserted by `provider_id + model_id`. Repeated calls never create
  duplicate provider or model rows.
- If discovery is unavailable (offline, bad credentials, empty result) AIBA falls back
  to a safe, per-kind default model and reports `used_fallback` and a sanitized
  `discovery_error` to the caller.
- A requested `preferred_model` is honoured **only if** it appears in the live discovery
  list; otherwise an available model is selected.
- **Provider API keys are never printed or logged** — any key echoed back inside a
  discovery error string is redacted to `[REDACTED]`.

The Community Runtime has no artificial provider or model limits. It remains a single-owner, self-hosted AIBA runtime; multi-tenant organization policy belongs in the separate private AIBA Nexus platform.

## Security foundation

- bearer authentication is mandatory for every task, job, skill, and event endpoint;
- non-loopback API binding is rejected without a token;
- WebSockets authenticate before accepting a connection;
- API rate limits and prompt-size limits are enforced;
- browser requests reject credentials, local addresses, private networks, and unsafe redirect/subresource targets;
- document/text extraction (`media_extract`) is read-only and workspace-confined: file size and page/sheet/row/return counts are bounded, and document contents are treated as untrusted data — spreadsheet formulas are never evaluated, links and macros are never followed or run, and originals are never modified;
- shell and Python execution require the isolated Docker sandbox;
- tool arguments are validated and tool failures are contained;
- OpenAI, Anthropic, Ollama, and OpenAI-compatible providers receive native tool schemas;
- **internal subagents are disabled by default** (`AIBA_SUBAGENTS_ENABLED` + `permissions.json` `delegate_task` `enabled:false`); when enabled they are bounded background workers only — never user-facing, never recursive, each confined to an explicitly allowed tool list, step/time/cost budgets and global+per-parent concurrency, and returning only a concise result summary (no raw prompts/transcripts/CoT);
- the container runs as a non-root user with dropped capabilities and a read-only root filesystem;
- data, tasks, jobs, schedules, reflections, and audit records survive restarts.

No autonomous agent can be declared secure for every environment without an operator threat model. Before public deployment, put AIBA behind TLS, use a secrets manager, review `config/permissions.json`, keep computer control disabled unless needed, and run untrusted code only with `AIBA_SANDBOX_MODE=docker` on a host configured for nested containers.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[api]'
cp .env.example .env
export AIBA_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AIBA_MASTER_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python main.py --serve
```

Open `http://127.0.0.1:8765`. The dashboard asks for the token in-memory and queues tasks through `/v1/tasks`.

For model reasoning:

```bash
export AIBA_PROVIDER=openai
export AIBA_MODEL=gpt-4.1-mini
export OPENAI_API_KEY=...
python main.py --prompt "Inspect the workspace and summarize it"
```

Legacy environment configuration still supports `local`, `openai`, `anthropic`, `openai_compatible`, and `ollama`. After startup, add any number of provider accounts and models from the dashboard. Local mode supports `/files`, `/remember TEXT`, and `/recall QUERY` without external services.

## Docker deployment

```bash
cd deployment
export AIBA_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AIBA_MASTER_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose up --build -d
```

Compose binds to localhost by default. Terminate TLS at a trusted reverse proxy before exposing it publicly.

## API

```bash
curl http://127.0.0.1:8765/health
curl -X POST http://127.0.0.1:8765/v1/tasks \
  -H "Authorization: Bearer $AIBA_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"List the workspace files","background":true}'
```

Poll `/v1/jobs/{job_id}`. Live authenticated events are available at `/v1/events`.

Provider management endpoints are available under `/v1/providers`, `/v1/models`, `/v1/routing/rules`, `/v1/routing/preview`, and `/v1/usage`. When an API token is configured, interactive OpenAPI documentation is available at `/docs`.

## Execution and approvals

File access is constrained to `agent_system/workspace`. Sensitive tools require approval by default. Non-interactive API jobs deny approval-requiring actions; this is intentional. Create reviewed skills or adjust the permissions policy for narrowly defined unattended workflows.

`delegate_task` (internal subagents) is disabled by default. To enable it, set `AIBA_SUBAGENTS_ENABLED=true` **and** flip `config/permissions.json` `delegate_task.enabled` to `true` — both must be on, mirroring the browser/computer gate posture. When enabled, AIBA remains the single assistant you talk to; the workers it spawns are invisible, bounded, non-recursive internal workhorses that return only a concise result summary for AIBA to fold into its reply.

Docker sandbox mode mounts only the workspace, disables networking by default, and applies CPU/memory limits. Do not mount the host root or a Docker socket into the AIBA application container.

## Media and document extraction

AIBA can read the readable text out of common document formats so the model can inspect files dropped into its workspace — as **read-only, bounded, workspace-confined** extraction:

- **Formats:** PDF, DOCX, XLSX, PPTX (via the optional `[media]` extra: pypdf / python-docx / openpyxl / python-pptx), plus CSV, plain text / markdown, and common image metadata (Pillow). All are pure-Python; the base `pip install -e '.[api]'` install stays lightweight and does not require them.
- **Install:** `pip install -e '.[media]'` (or `'.[all]'`) to enable binary-format parsing. CSV / text / markdown always work; a missing optional library returns a clear "install optional support" diagnostic rather than a partial parse.
- **Tool:** `media_extract` — read-only, registered through the capability manifest, permissions, the `AIBA_MEDIA_ENABLED` feature flag (default on), diagnostics, and audit. It requires no approval and never writes.
- **Posture:** every read is confined to the approved workspace; file size, page/sheet/slide/row and returned-character counts are bounded; document content is treated strictly as **untrusted data** — spreadsheet formulas are never evaluated, links and macros are never followed or run, and source files are never modified.
- **Not (yet) functional:** OCR, audio transcription, text-to-speech, and image generation. AIBA surfaces these honestly as capability probes that report not-available until a real backend and its tests are wired in — it does not pretend to offer them.

## Optional MCP client (`mcp_call`)

AIBA can call tools on **operator-configured external MCP servers** through a single, gated gateway tool — it never runs an MCP server and never auto-trusts third-party servers.

- **Optional + off by default.** Requires the `[mcp]` extra (`pip install -e '.[mcp]'` or `'.[all]'`) AND the `AIBA_MCP_ENABLED` feature flag AND an explicit `enabled:true` entry for `mcp_call` in `config/permissions.json` AND at least one enabled server in `config/mcp_servers.json`. With any of those unset, `mcp_call` is not advertised and every call is refused before any process or network is touched.
- **One tool, operator-owned policy.** The model sees only `mcp_call(server_id, tool, arguments)`. Per-server remote-tool allow/deny and per-tool approval live in the operator-owned `config/mcp_servers.json` (see `config/mcp_servers.example.json`), never on the model surface; dynamic per-server tool names are intentionally not exposed because they cannot be policy-gated.
- **Stdio and remote.** Local stdio servers run as explicit `command`+`argv` child processes (never through a shell), with `working_dir` confined to the config tree, bounded timeouts/output, and process-group teardown. Remote (http/Streamable HTTP) servers additionally require the **`AIBA_MCP_REMOTE`** flag (off by default) and are confined to HTTPS URLs that pass AIBA's shared SSRF/network policy, with redirect-following disabled.
- **Secrets never in config.** Only allowlisted **env-var names** may be declared (resolved from the process environment at launch); secret-looking names and raw credential values are refused by the validator.
- **Audit.** Call arguments are redacted before they are written to the audit log.

## Tests

```bash
python -m unittest discover -s tests -v
python -m compileall -q .
```

The suite covers path isolation, blocked commands, memory sync/retrieval, task persistence, token storage, queue recovery, scheduling, skills, model-native tool calls, argument validation, and private-network browser blocking.

See `SECURITY.md`, `DEPLOYMENT.md`, and `VALIDATION.md` for the operational checklist and release evidence.
