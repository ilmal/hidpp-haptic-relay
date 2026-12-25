#!/usr/bin/env bash
# hidpp-haptic-relay installer: deploys the daemon and a systemd user unit.
set -euo pipefail
cd "$(dirname "$0")"

DEST_BIN="${HOME}/.local/bin/hidpp-haptic-relay.py"
UNIT_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"
UNIT_NAME="hidpp-haptic-relay.service"

# 1) find a python that can import logitech_receiver (ships inside the solaar package)
PYTHON=""
for cand in "${HOME}/.local/pipx/venvs/solaar/bin/python" "$(command -v python3 2>/dev/null || true)"; do
    [ -n "$cand" ] && "$cand" -c 'import logitech_receiver' 2>/dev/null && PYTHON="$cand" && break
done

if [ -z "$PYTHON" ]; then
    echo "No python with logitech_receiver found; creating a dedicated venv with the solaar package..."
    VENV="${HOME}/.local/share/hidpp-haptic-relay/venv"
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet solaar
    PYTHON="$VENV/bin/python"
fi
echo "python: $PYTHON"

# 2) sanity: can this user read input devices? (logind uaccess normally covers it)
if ! ls /dev/input/event* >/dev/null 2>&1; then
    echo "WARNING: no readable /dev/input/event* nodes for this user."
    echo "         Log in via a normal desktop session, or add yourself to the 'input' group."
fi

# 3) deploy
install -m755 hidpp_haptic_relay.py "$DEST_BIN"
mkdir -p "$UNIT_DIR"
sed "s|__PYTHON__|$PYTHON|" mouse-rumble-bridge.service.template > "$UNIT_DIR/$UNIT_NAME"
systemctl --user daemon-reload
systemctl --user enable --now "$UNIT_NAME"

sleep 2
systemctl --user status "$UNIT_NAME" --no-pager | head -6
echo
echo "Deployed. You should feel one knock on the mouse (self-test)."
echo "Logs:  journalctl --user -u $UNIT_NAME -f"
echo "Tune:  systemctl --user edit $UNIT_NAME   (add Environment= lines, see README)"
