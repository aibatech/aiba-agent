#!/bin/bash
set -euo pipefail
: "${AIBA_MAC_INSTALLER_IDENTITY:?Owner Developer ID Installer identity required}"
: "${AIBA_MAC_TEAM_ID:?Owner Apple Team ID required}"
: "${AIBA_MAC_KEYCHAIN:?Approved signing keychain path required}"
: "${AIBA_MAC_NOTARY_PROFILE:?Pre-provisioned notarytool keychain profile required}"
: "${AIBA_ARTIFACT_DIR:?Artifact directory required}"
found=false
for input in "$AIBA_ARTIFACT_DIR"/*-macos-unsigned.pkg; do
  [ -f "$input" ] || continue
  found=true
  output="${input%-unsigned.pkg}.pkg"
  /usr/bin/productsign --sign "$AIBA_MAC_INSTALLER_IDENTITY" --keychain "$AIBA_MAC_KEYCHAIN" "$input" "$output"
  /usr/sbin/pkgutil --check-signature "$output" > "$output.signature.txt"
  /usr/bin/grep -F "Developer ID Installer: $AIBA_MAC_INSTALLER_IDENTITY" "$output.signature.txt" >/dev/null || /usr/bin/grep -F "$AIBA_MAC_INSTALLER_IDENTITY" "$output.signature.txt" >/dev/null
  /usr/bin/grep -F "($AIBA_MAC_TEAM_ID)" "$output.signature.txt" >/dev/null
  /usr/bin/xcrun notarytool submit "$output" --keychain-profile "$AIBA_MAC_NOTARY_PROFILE" --keychain "$AIBA_MAC_KEYCHAIN" --wait --output-format json > "$output.notary.json"
  python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["status"]=="Accepted"' "$output.notary.json"
  /usr/bin/xcrun stapler staple "$output"
  /usr/bin/xcrun stapler validate "$output"
  /usr/sbin/spctl --assess --type install --verbose=2 "$output"
done
[ "$found" = true ] || { echo 'No macOS installer found' >&2; exit 1; }
