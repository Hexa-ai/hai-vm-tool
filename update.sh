#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$HOME/.local/share/vm-tool/venv"

cd "$PROJECT_DIR"
git pull --ff-only
"$VENV_DIR/bin/pip" install -e "$PROJECT_DIR"

# Reinstall helper/policy in case they changed
sudo install -Dm 755 "$PROJECT_DIR/helper/vm-tool-helper" /usr/local/libexec/vm-tool-helper
sudo install -Dm 644 "$PROJECT_DIR/polkit/com.hexa-ai.vm-tool.policy" \
  /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Update complete."
