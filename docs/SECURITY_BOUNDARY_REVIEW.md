# Security boundary review — October 26, 2026

Scope: implementation inspection and deterministic adversarial regression. This is not live-model injection certification or an assertion that every host race is solved.

## Dispatch inventory

| Entry | Dispatch boundary | Evidence and remaining limits |
|---|---|---|
| Main agent | reasoning/engine.py → ToolRegistry.execute | Policy, schema, detached JSON arguments and exact approval before handler; test_security_boundaries.py |
| Product API | api/product_bridge.py → principal/store request_scope → agent | Durable opaque token consumption; test_approval_replay.py and test_product_bridge.py cover restart, principal, changed arguments, expiry and replay |
| Operator API | api/server.py authentication → agent/operator operations | Operator remains privileged; client authentication boundary is not implemented by a bearer service token |
| Scheduled/background | scheduler → queue → Worker → agent_task handler | Fresh principal-bound scope prevents local grant inheritance and terminal prompts; incomplete approved work fails the job |
| Skills | skills/manager.py → registry per step | Reviewed installation grants no execution permission; inherited blocks and recursion restrictions retained |
| Delegation | agent/loop.py _subagent_handler → registry | Captured user context and user blocked-tools checked; test_agent_skills_guard.py and existing subagent tests retained |
| MCP | registry mcp_call → mcp_client/client.py | Master/remote flags and configured server/tool allowlists retained; SDK CI required |
| Terminal/SSH | registered command tools → execution/backends.py | Registry approval precedes backend; live remote host and OS security boundaries remain external certification |

## Diagnostic inventory

| Surface | Current handling | Remaining gap |
|---|---|---|
| Registry audit | Tool, fingerprint, result metadata; all argument payloads withheld | Other event producers still use field-based minimization |
| Task events/checkpoints | Action type/tool/fingerprint; no raw model arguments, final response or plan descriptions | Task inputs/results are intentionally private owner data, not diagnostics; erasure/access controls remain essential |
| Visible tool telemetry | All argument payloads withheld; result/final previews withheld | Public plan summaries and arbitrary extra metadata need a complete field contract |
| Crash reports | Exception type/frame locations; messages, source lines, request paths omitted | Dynamic file/function names are not certified against malicious plugin naming |
| HTTP validation | Generic 400/422; no raw ValueError or Pydantic input echo | Explicit endpoint HTTPException details and successful private response bodies need separate review |
| Metrics | Operational counters and labels | Arbitrary label producer schemas not exhaustively certified |
| Install/CI output | Redirected setup token link withheld | Third-party dependency/tool output is outside the synthetic corpus |
| Queue/session histories | Owner task data and errors retained | Full retention/erasure coverage remains incomplete |

Synthetic leakage corpus includes ordinary private text without credential markers, token-shaped values, URLs with private parameters, nested lists, multiline and Unicode content. It exercises registry denials, visible tool/result/final events and crash reports. HTTP validation runs when API dependencies are installed (required CI job). Injection fixtures deliberately issue unauthorized sensitive and skill-install calls after hostile memory/source content: enforcement must deny those calls regardless of the scripted provider's compliance. The fixture source labels do not certify actual web/file retrieval or model resistance.

## Filesystem guarantees and unresolved platform scope

Prior POSIX ancestor-pinned host mutations/secret transfers and source/destination swap regressions are retained. Secret reads are bounded regular-file reads; atomic replacement avoids modifying existing hard-link targets. Windows atomic replacement alone is not equivalent to descriptor-relative traversal or verified restrictive ACLs. Host tools remain disabled by default. Do not raise Security requirement 7 or claim full Windows race parity from a green Python matrix. Remaining work requires a native Windows handle/ACL implementation and junction/reparse/concurrent-swap tests; no global test skip has been introduced to mask that gap.

## New defects repaired

- Principal or durable-store scopes cannot downgrade to local fingerprint grants, legacy auto approval, or interactive prompts when identity/store binding is incomplete.
- Caller or handler mutation cannot change the detached arguments used for approval, audit fingerprint and postcondition verification.
- Finite JSON validation precedes approvals; unsupported objects and nonfinite numbers fail before dispatch.
- Background entry points clear foreground grants and disallow interactive authorization.
- Arbitrary registry argument names no longer bypass audit redaction.
- Persistent model-action events and HTTP validation no longer duplicate raw private payloads.

No benchmark score increase: the complete security acceptance scope remains open.

Follow-up revocation fix: recheck capability availability and newly required approval immediately before tool dispatch. Regression test revokes the tool during the approval prompt and verifies zero handler calls. Local suite now 499 tests, zero failures, 11 skips. Initial security commit: 0cb28653996b2dcac815ca5cc827e181d1963bf6; initial candidate CI https://github.com/aibatech/aiba-agent/actions/runs/40309758527 (observe status; not presumed passed). Follow-up requires its own CI.

## December 3 Windows and diagnostic follow-up

`tools/windows_paths.py` pins local-drive ancestors with native handles that omit
FILE_SHARE_DELETE, refuses reparse points, ambiguous/device/stream names and
hard-linked data reads, and applies a protected owner/SYSTEM DACL to secret-copy
temporary files **before** writing private bytes. Workspace and host basic
read/write/delete paths use the native parent guard. Secret reads and destination
parents use the same protection. Windows network/UNC paths fail closed. This does
not certify archive/list traversal, arbitrary subprocess isolation, every private
profile file's ACL, or elevated adversaries. Native Windows tests must pass before
claiming these guarantees; POSIX tests alone do not certify them.

Native API references: [ReOpenFile](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-reopenfile),
[SetSecurityInfo](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-setsecurityinfo),
[SDDL SID strings](https://learn.microsoft.com/en-us/windows/win32/secauthz/sid-strings).
`tests/test_windows_paths.py` checks real rename exclusion, handle cleanup,
junction refusal, hard links and the actual protected ACL. Deterministic name
validation runs on every OS. Native tests deliberately skip on non-Windows hosts.

Diagnostic HTTP errors no longer reflect response bodies, exception messages or
credential-bearing Telegram URLs. Doctor and node/subagent status collectors
return fixed actionable messages on failure. Host-file and secret-copy reads now
reject hard-link aliases on both platform paths. Regression:
`python -m unittest discover -s tests -p 'test_diagnostic_error_privacy.py'`.
These repairs do not constitute full live-model injection or diagnostic-surface
certification; original security rows remain open.

## December 6 security and privacy scope

Commits `02c2f53`, `462bf8d` and `13141d3` build on the GitHub hardening head
`3b93278`. Existing authentication, exact grants, replay fences, encryption,
owner isolation and deletion tombstones remain in force.

- Workspace/archive and backup file reads validate pinned ancestors and regular,
  singly linked native handles/descriptors. Archive creation streams through an
  atomic private destination. Extraction validates and privately spools all
  members before destination writes, retains merge/overwrite behavior, and keeps
  original bytes for guarded rollback. A failed rollback explicitly requires
  owner review. Archive bounds still apply; overwriting an existing extraction
  target larger than the per-file bound is refused before changing that target.
- Restore and rollback use the same private atomic writer. Incomplete rollback
  retains the startup fence. Database aliases are refused before owner erasure;
  SQLite's own path-based API still requires the offline/private-profile
  operating conditions below. Privacy journals, deletion ledgers and rewritten
  mixed-owner journals receive pre-write protection.
- Onboarding and the Docker wizard protect temporary credentials before writing
  any bytes. POSIX uses mode 0600; Windows uses the existing protected owner/SYSTEM
  DACL. Protection failure aborts replacement. Diagnostic appends now retain native
  Windows parent pins and validate the leaf without truncating it first. Existing
  hard-linked/reparse leaves are refused. Native Windows CI must verify this code.
- Runtime dotenv parsing is bounded and atomic. It supports literal export
  assignments, comments, single/double quotes and escaped newlines in double
  quotes. It never executes shell syntax or expands environment references.
  Physical multiline assignments and duplicate/malformed assignments fail closed;
  use quoted escaped newlines for multiline credentials. This is a documented
  grammar, not a claim of compatibility with every dotenv dialect.
- Remote Python commands use shell quoting that preserves the exact approved
  code. Command exceptions expose the error class rather than the command or
  code body. Successful command output remains private owner data. Command
  approvals explicitly identify OS-account authority.

### Supported operating conditions and permission boundaries

Local shell/Python and configured SSH commands run with their configured OS
account. Their working directory is **not** a confinement boundary. Exact approval
is authorization for that OS-account capability, including its filesystem,
network and inherited credentials; it is not a grant of a lesser sandbox. Keep
these tools disabled or require exact owner approval for untrusted work. Do not
turn off approvals for untrusted input. Reviewed skills cannot install control
permissions or bypass the registry. Model text, memory, files and remote tool
responses cannot grant authority. Deterministic injection regressions check the
mechanical gates; they do not certify every model's behavior.

For untrusted code, use the existing Docker backend with a trusted image and
only the intended workspace mounted, or an independently confined account/VM.
Keep AIBA source, permissions, credentials, durable approval store and privacy
control files outside the execution account's writable mounts/OS permissions.
AIBA does not claim to prevent an explicitly approved same-account host command
from changing its own accessible installation. Read-only deployment ownership
and separate execution identities are owner provisioning actions; this change
does not silently remove host execution or invent a process sandbox.

Backup/restore/erasure require exclusive existing maintenance leases and an
owner-controlled local profile, without other uncoordinated writers. Protect the
whole profile and its backup directories using the deployment account's POSIX
permissions/Windows ACLs. Native file-operation guards do not make path-based
SQLite, third-party programs, a hostile administrator or every existing profile
ACL safe. Those are distinct deployment/certification limits, not passed tests.

`Settings.load` supports relocating the complete profile with `AIBA_DATA_DIR`;
maintenance must receive that exact data root and the configured installed-skill
root. Installed shared skills are preserved. Arbitrary embedding-specific database,
log or vault paths outside that profile, external agent/provider accounts, copied
exports, external backups, cloud snapshots and forensic media erasure require an
explicit operator inventory and their own lifecycle. They are not silently
included in `complete_account_erasure`, which remains false. Existing file
attribution review supports profile-relative owner sources/exports without
assigning shared or unknown files to an owner.

Restoring into another profile requires securely transferring the **current**
independent owner-erasure ledger and individual deletion database, and the
applicable attribution catalog, before starting AIBA. Never take those control
records from an old snapshot. Existing restore excludes/clears approval challenges
and applies tombstones before removing its startup fence. Preserve current
control records separately from snapshots; a clean host cannot reconstruct
unknown historical deletions from a copied old backup alone.

External agents retain owner-configured endpoint/credential binding, HTTPS (or
explicit loopback testing), redirect refusal, exact destination-bound grants and
attempt/reconciliation fences. Supported `aiba-workforce-v1` fixture tests are
not certification of a vendor endpoint. Actual vendor authorization, revocation,
cancellation and idempotency must be verified against the owner's configured
endpoint and credential; no extra authority is inferred from the underlying model.


Verified December 6 implementation/test head `c216673`: [Production Gate](https://github.com/aibatech/aiba-agent/actions/runs/47639377434)
passed all 12 jobs, including native Windows and all nine OS/Python combinations;
[MCP SDK](https://github.com/aibatech/aiba-agent/actions/runs/47639377356) passed.
Windows inventory uses `os.stat` under a pinned parent because, as the
[Python contract](https://docs.python.org/3.12/library/os.html#os.DirEntry.stat)
documents, `DirEntry.stat` omits link counts on Windows. Actual file handles are
still checked independently. These results verify the stated scenarios, not every
profile ACL, external endpoint, model, or adversarial operating environment.
