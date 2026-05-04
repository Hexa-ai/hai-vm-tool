#!/usr/bin/env bash
set -euo pipefail

echo "==> Removing venv"
rm -rf "$HOME/.local/share/vm-tool"
rm -f "$HOME/.local/share/applications/vm-tool.desktop"

echo "==> Removing root helper and polkit policy (sudo required)"
sudo rm -f /usr/local/libexec/vm-tool-helper
sudo rm -f /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Done. Config and logs left intact:"
echo "    ~/.config/vm-tool/"
echo "    ~/.local/state/vm-tool/"
