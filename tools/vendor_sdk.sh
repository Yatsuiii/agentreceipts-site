#!/usr/bin/env bash
# Refresh public/py/agent_receipts from a pinned commit of the SDK. Usage: tools/vendor_sdk.sh [commit]
set -euo pipefail
COMMIT="${1:-c182166adf16605f971bcc7c6a9def17eaee74f1}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
git clone -q https://github.com/Yatsuiii/reproduction-receipts.git "$TMP/rr"
git -C "$TMP/rr" checkout -q "$COMMIT"
rm -rf "$ROOT/public/py/agent_receipts"
cp -r "$TMP/rr/agent-receipts/agent_receipts" "$ROOT/public/py/agent_receipts"
cp "$TMP/rr/agent-receipts/LICENSE" "$ROOT/public/py/agent_receipts/LICENSE"
rm -rf "$ROOT/public/py/agent_receipts/adapters" "$ROOT/public/py/agent_receipts/__pycache__"
python3 "$ROOT/tools/build.py"
echo "vendored $COMMIT"
