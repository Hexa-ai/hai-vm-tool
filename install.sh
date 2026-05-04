#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$HOME/.local/share/vm-tool/venv"
DESKTOP_DIR="$HOME/.local/share/applications"

echo "==> Checking system dependencies"
missing=()
for pkg in python3-libvirt libvirt-clients gvfs-backends gir1.2-secret-1 virtinst; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if [[ ${#missing[@]} -gt 0 ]]; then
  echo "Installing missing APT packages: ${missing[*]}"
  sudo apt update
  sudo apt install -y "${missing[@]}"
fi

echo "==> Creating venv with system site-packages at $VENV_DIR"
mkdir -p "$(dirname "$VENV_DIR")"
python3 -m venv --system-site-packages "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install -e "$PROJECT_DIR"

echo "==> Installing root helper and polkit policy (sudo required)"
sudo install -Dm 755 "$PROJECT_DIR/helper/vm-tool-helper" /usr/local/libexec/vm-tool-helper
sudo install -Dm 644 "$PROJECT_DIR/polkit/com.hexa-ai.vm-tool.policy" \
  /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Installing desktop entry"
mkdir -p "$DESKTOP_DIR"
sed "s|__EXEC__|$VENV_DIR/bin/vm-tool|g" "$PROJECT_DIR/desktop/vm-tool.desktop" \
  > "$DESKTOP_DIR/vm-tool.desktop"

echo "==> Done. Launch from GNOME Activities or run: $VENV_DIR/bin/vm-tool"
