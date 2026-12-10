# R10 release engineering

Implementation: `20354fe3714471c5369b29fa596012ab66423858` on `codex/production-readiness` (includes `49b3783`,
`124220c`, `f096d5c`, `9dd2bab`, `14394eb`). No stable tag, release or deployment was created.

## Build and validation

`scripts/release.py` builds the committed source ZIP, validates the same archive
path/member limits as the updater, rejects runtime/credential payloads, and drives
the existing Windows/macOS setup scripts through native installers. Python 3.11+
and an initial dependency download remain prerequisites, as in existing setup.

- Windows: Inno Setup per-user EXE, Start-menu entries and optional existing setup.
  Signed builds sign Setup, Uninstall and temporary self-copies using Inno's
  SignTool integration, SHA256/RFC3161 timestamps and exact-certificate validation.
  Uninstall retains credentials, runtime profile and owner-controlled policy files.
- macOS: pkgbuild/productbuild flat PKG restricted to the current user's home
  domain, installing at `~/Applications/AIBA Agent`. The conclusion directs users
  to the existing Install-AIBA-macOS.command. Signing uses Developer ID Installer,
  validates identity/Team ID, submits to notarytool, staples and validates the
  ticket, then checks Gatekeeper's installation assessment.
- Native installers refuse to overwrite existing installations or retained
  profiles. Use the stopped, publisher-verified updater or existing owner-reviewed
  offline recovery for upgrades/reinstallation; do not erase `.env`, permissions,
  publisher pins or independent privacy ledgers to make an installer proceed.
- SHA256SUMS covers final package/source/manifest bytes and build-provenance.json.
  That JSON is build metadata, not a fabricated signature. GitHub `actions/attest`
  separately produces verifiable OIDC/Sigstore build provenance for native CI
  artifacts and tagged candidate artifacts.

The existing Production Gate now includes focused native installation, existing
setup/doctor, overwrite refusal and Windows uninstall/profile-retention checks.
Local focused updater/packaging/privacy/recovery validation: **40 tests and 14
subtests passed**. Project Pyright: zero errors/warnings. Existing secret scan,
shell syntax and workflow lint passed. Local unsigned macOS PKG build and payload
inspection passed. Real publisher signing/notarization was not attempted.

## Workflow and publisher authentication

`.github/workflows/release.yml` triggers on version tags and supports unsigned
manual builds. It requires successful existing Production Gate and MCP runs on
the exact source commit; the tag must match VERSION. A signing request must be
explicitly dispatched on that existing tag. It builds candidates and uploads
artifacts/provenance only: **there is no publication or deployment step**.

The updater now requires an Ed25519 signature on canonical version, HTTPS URL,
SHA256, exact implementation commit and publisher key ID, with domain separation.
It verifies on check, stage and apply using only owner-pinned public keys in
`config/update_publishers.json`. Downloaded metadata cannot supply trust, and
updates cannot replace that file. A revoked key invalidates already staged work.
Existing archive/race protection, private staging, maintenance leases, rollback,
owner policy, credentials and custom profile retention are preserved. Legacy
unsigned stages must be restaged with a publisher-signed manifest; no unsigned
bypass is provided. Missing pins do not prevent ordinary runtime startup.

The publisher key is separate from Windows/Apple installer identities. The signed
workflow verifies that its signing key matches the public pins shipped inside the
source ZIP. The canonical signing contract is in `updates/publisher.py`; signed
manifests name `signature`, `key_id` and exact `commit` in addition to existing
version/url/sha256. Test identities are ephemeral fixtures, never production pins.

## Exact owner-provisioned requirements

| Required input/action | Secure provisioning location |
|---|---|
| Activate the new workflow | GitHub refused manual dispatch because release.yml is not on the default branch (HTTP 404). Owner must authorize the appropriate reviewed default-branch integration before manual dispatch. No merge was performed to bypass this boundary. Native build/install and provenance paths are independently exercised by the existing branch CI. |
| Protected signing environment | Configure GitHub environment `release-signing` with required reviewers and deployment rules restricted to approved version tags. Use dedicated, isolated signing runners restricted to trusted repository workflows; never run fork/unreviewed jobs on runners holding signing keys. |
| Windows signing runner | Labels `self-hosted`, `Windows`, `aiba-release-signing`; Python 3.13, Inno Setup compiler (ISCC/ISCC.exe), Windows SDK SignTool on PATH. Provision AIBA Technologies' trusted code-signing identity/private key in the runner user's `Cert:\CurrentUser\My`, including its hardware/KSP access if applicable. No private key is imported or exported by the workflow. |
| Windows public settings | Environment variables/vars `AIBA_WINDOWS_CERT_THUMBPRINT` (exact certificate thumbprint), `AIBA_TIMESTAMP_URL` (approved HTTPS RFC3161 service). Grant the signer network access needed for timestamp and certificate-chain/revocation verification. |
| Apple signing runner | Labels `self-hosted`, `macOS`, `aiba-release-signing`; Python 3.13 and Xcode command-line/notary tools. Pre-provision the real Developer ID Installer private key/certificate and chain in an approved signing keychain. No ad-hoc or self-signed identity is substituted. |
| Apple references | Environment vars `AIBA_MAC_INSTALLER_IDENTITY` (full exact identity), `AIBA_MAC_TEAM_ID`, `AIBA_MAC_KEYCHAIN` (existing keychain path), `AIBA_MAC_NOTARY_PROFILE` (existing notarytool keychain profile). Store actual Apple/App Store Connect credentials in that keychain through the owner-operated notarytool credential setup, never chat or workflow arguments. Unlock/authorize the keychain for the reviewed noninteractive signing job. |
| Publisher signature | Protected environment secret `AIBA_RELEASE_SIGNING_KEY`: the owner's approved Ed25519 PKCS8 PEM private key. It is loaded from the masked job environment into memory, never a command argument or an artifact. Keep its backup/lifecycle in the owner's secret manager. |
| Public publisher pins | Repository variables `AIBA_RELEASE_KEY_ID` and `AIBA_UPDATE_PUBLISHERS_JSON`, a map of approved key IDs to base64-encoded 32-byte Ed25519 public keys. A committed owner-reviewed config/update_publishers.json can supply pins instead; the builder refuses to overwrite committed trust. The active ID must exist in shipped pins. These are public data, not private keys. |
| Runtime trust bootstrap/rotation | Independently verify the public-key fingerprint through the owner's trusted channel, then provision config/update_publishers.json on existing installations. Preserve current pins during offline restore/rollback. Source/control/pin files must not be writable by an untrusted execution account; OS-account compromise is outside this signature boundary. Rotation/revocation requires explicit owner pin management, not a key suggested by a downloaded manifest. |
| Final signing/release decision | Approve the exact source commit and version tag after the existing production requirements pass. Dispatch `Tagged Release Candidate` with `sign=true` on that tag; approve protected jobs. Review signed artifacts, native signature/notarization evidence, checksums and provenance. Upload/publish the signed source ZIP and update-manifest.json to the approved HTTPS release endpoint only with separate release authorization. Configure the updater URL only after those assets exist. |

Unsigned candidates build without any signing credentials. Full R10 certification
still needs actual owner identities and target validation; it is not marked passed
by an unsigned build or an ephemeral-key test. Other production requirements and
the overall HOLD decision remain unchanged.

Verify downloaded provenance using `gh attestation verify ARTIFACT --repo
aibatech/aiba-agent --signer-workflow
aibatech/aiba-agent/.github/workflows/ci.yml --source-digest EXACT_COMMIT` for native
CI candidates (use release.yml for the tagged workflow), then verify the native
OS publisher signature for signed installers. A valid GitHub build attestation
does not substitute for the owner's publisher signature.

Primary contracts: [Inno SignTool](https://jrsoftware.org/inno-setup/documentation/topic_setup_signtool.htm),
[Apple installation domains](https://developer.apple.com/library/archive/documentation/DeveloperTools/Reference/DistributionDefinitionRef/Chapters/Distribution_XML_Ref.html),
[Apple notarization/signature validation](https://developer.apple.com/documentation/Security/resolving-common-notarization-issues),
[GitHub attestations](https://github.com/actions/attest).

## Retained implementation evidence

Native Windows/macOS installer and provenance jobs passed on exact implementation
`20354fe3714471c5369b29fa596012ab66423858` in
[Production Gate 47788320438](https://github.com/aibatech/aiba-agent/actions/runs/47788320438).
[MCP 47788320235](https://github.com/aibatech/aiba-agent/actions/runs/47788320235)
passed. Both native artifacts' checksums and GitHub attestations were independently
verified with exact repository/workflow/source-commit constraints. They remain
unsigned by a native publisher; the attestations do not claim otherwise.

Earlier 9dd2bab's native Windows compilation failure was a missing optional MCP
config entry and was fixed in 14394eb. The first Windows 3.13 regression attempt
on 20354fe encountered WinError 10053 in an unchanged loopback-agent redirect
fixture; only that failed job was rerun. The thirteen successful jobs, including native installer/provenance jobs,
were retained rather than repeated. The rerun result is
recorded in the final evidence JSON, preserving the original failure history.

Final result: Production Gate **47788320438, attempt 2, all 14 jobs passed**; MCP
**47788320235 passed**. The single Windows 3.13 rerun succeeded without a source
change. Checksums, provenance verification output and original attestation bundles
are retained in `docs/certification/r10-20354fe/`. Actual native publisher
signatures/notarization remain owner-dependent and are not represented as passing.
