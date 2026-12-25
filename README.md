# hidpp-haptic-relay

Makes your Logitech mouse buzz when your gamepad rumbles. Built for the MX
Master 4 (the only Logitech mouse with haptics so far) plus a DS4/DualSense or
xbox pad, on Linux.

The gamepad is opened read-only without a grab, so input behaves exactly like
before. Rumble events play an HID++ haptic waveform on the mouse through
Solaar's `logitech_receiver` library.

One thing worth knowing if you hack on this: you can't write plain HID++ to the
MX Master 4's hidraw node, it silently ignores it. Newer Logitech devices use
the Centurion/CPL bridge protocol and only respond to that framing, which
solaar implements. That's why this uses solaar's library instead of speaking
HID++ directly.

## install

    git clone https://github.com/ilmal/hidpp-haptic-relay
    cd hidpp-haptic-relay
    ./install.sh

Needs python3 with `logitech_receiver`, which ships in the solaar pip package.
The installer reuses an existing solaar pipx venv if there is one, otherwise
makes a venv for you. It installs a systemd user unit, so it starts at login.
You should feel one knock on the mouse when it starts.

## config

Environment variables on the unit (`systemctl --user edit hidpp-haptic-relay`):

    HAPTIC_MOUSE_NAME=mx master 4
    RUMBLE_WAVEFORM=knock
    RUMBLE_MIN_INTERVAL_S=0.15

Waveforms: knock, square, wave, firework, mad, jingle, ringing,
sharp_state_change, ... (or a hex id).

## solaar

Don't run solaar and this at the same time, they fight over the mouse's HID++
replies. The relay detects running solaar and backs off until it's gone, so
opening solaar to change mouse settings is fine, just close it afterwards.
Keep the solaar tray autostart off, otherwise the relay sits paused all the
time. Mouse battery shows up in GNOME power settings without solaar anyway
(kernel driver).

## notes

- works with games using the normal evdev rumble path. a few compat layers
  write rumble straight to the controller's HID output report instead, which
  the relay can't see.
- if the mouse went to sleep it won't buzz until you move it.
- one buzz per rumble burst, fixed waveform.

logs: `journalctl --user -u hidpp-haptic-relay -f`

MIT
