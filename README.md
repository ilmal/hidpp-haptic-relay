# hidpp-haptic-relay

**Relay gamepad rumble to your Logitech mouse's haptics — over HID++, on Linux.**

Your controller vibrates in-game; your MX Master 4 knocks in your hand. One small
daemon, no impact on gamepad input, no Solaar config changes.

Works with:

- **Mouse:** Logitech mice with HID++ haptics — verified on **MX Master 4**.
  (MX Master 3S and earlier have no haptic motors.)
- **Gamepad:** anything that produces evdev force-feedback — DualShock 4,
  DualSense, Xbox controllers (USB or Bluetooth), generic HID gamepads.

## Why this exists

Linux mice with haptic motors (the MX Master 4 being the first) only buzz for
click feedback today. Nothing wires the rumble signal that games already send
to your controller into the mouse. This is that wire.

Along the way this project hit a genuinely undocumented wall, recorded here for
anyone else attempting raw HID++ on modern Logitech devices:

> **Centurion devices silently ignore plain HID++ written to their hidraw node.**
> The MX Master 4 does not use classic short/long HID++ reports (`0x10`/`0x11`)
> on its raw device: it speaks a bridged "CPL" protocol where requests are
> wrapped, framed and routed to sub-devices. You get *no error at all* — writes
> succeed, replies never come. The pragmatic fix is to speak through Solaar's
> `logitech_receiver` library, which implements the Centurion framing.

This relay therefore uses Solaar's library as its HID++ backend (imported from
a Solaar installation — no GUI or daemon required).

## How it works

```
game ──rumble──▶ kernel evdev (FF) ──▶ hidpp-haptic-relay ──HID++ 0x19B0──▶ MX Master 4
                 (FF_STATUS events     (never grabs the
                  read passively)       gamepad; input is
                                        completely untouched)
```

- The gamepad is opened **read-only and without `EVIOCGRAB`** — games and other
  tools using the controller behave exactly as before.
- Rumble is detected via `EV_FF_STATUS` events (effect start/stop), collapsed
  into one buzz per burst, rate-limited.
- The mouse side plays an HID++ haptic waveform (feature `0x19B0`, function
  `0x40`) through `logitech_receiver`, which also handles Centurion framing.
- Self-healing: mouse or gamepad disconnect/sleep/reconnect are picked up
  automatically; the relay re-pings and resumes.

## Requirements

- Linux, with a logged-in desktop session (so udev grants your user access to
  `/dev/input/*` and the mouse's hidraw node — standard on GNOME/KDE via
  logind's `uaccess`).
- Python 3 and the `logitech_receiver` library (ships inside the `solaar` pip
  package — no need to run Solaar itself).
- A haptic-capable Logitech mouse (MX Master 4) and a force-feedback gamepad.

## Install

```bash
git clone https://github.com/ilmal/hidpp-haptic-relay
cd hidpp-haptic-relay
./install.sh
```

The installer:

1. finds a Python with `logitech_receiver` importable (your existing Solaar
   pipx venv works), or creates a dedicated venv with the `solaar` package;
2. deploys the daemon to `~/.local/bin/hidpp-haptic-relay.py`;
3. installs and starts the `hidpp-haptic-relay` systemd **user** unit.

You should feel one knock on the mouse immediately — that is the self-test.
Then play anything with rumble.

## Configuration (environment variables)

Set them in the unit (`systemctl --user edit hidpp-haptic-relay`, add an
`[Service] Environment=...` line) or export them before running manually.

| Variable | Default | Meaning |
|---|---|---|
| `HAPTIC_MOUSE_NAME` | `mx master 4` | case-insensitive substring matched against the mouse name |
| `RUMBLE_WAVEFORM` | `knock` | waveform name (`square`, `firework`, `wave`, `mad`, `jingle`, …) or hex id (`0x0C`) |
| `RUMBLE_MIN_INTERVAL_S` | `0.15` | minimum seconds between buzzes |

## Living alongside Solaar

The mouse answers one HID++ conversation at a time — if Solaar (GUI or CLI) and
this relay both talk to the mouse, radio replies get split between them and
both misbehave. The relay therefore **auto-yields**: when a Solaar process
appears it releases the mouse, and when Solaar exits it reclaims the mouse and
knocks once (that knock means "haptics active again").

So: run Solaar whenever you like, configure freely, close it, and haptics come
back on their own. Keeping the Solaar tray autostart off is recommended, since
a permanently-running Solaar means a permanently-paused relay. (Mouse battery
still shows in GNOME/KDE power settings via the kernel `hid-logitech-hidpp`
driver — Solaar is not needed for that.)

## Troubleshooting

| Symptom | Cause → fix |
|---|---|
| No self-test knock at start | mouse name mismatch → check `HAPTIC_MOUSE_NAME` against `solaar show` output; or the mouse is off |
| Mouse found, gamepad found, but no buzz in-game | your game writes rumble directly to the controller's HID output report instead of the evdev FF system (some compat layers do) → the relay cannot see it passively; see *Limitations* |
| Buzzes stopped after a while | mouse went into Bluetooth sleep; move it — the relay resumes on the next rumble |
| `device open failed` / `enumerate failed` in logs | hidraw permission problem → make sure your session's udev `uaccess` covers the mouse, or add yourself to the `input` group |

## Known limitations

- **Games that bypass evdev FF.** A few compatibility layers write rumble
  directly to the controller's HID output report (their own haptics/trigger
  implementation). Those bursts never surface as `EV_FF_STATUS` events, and
  passively-observed Linux userspace cannot snoop raw HID output. A root
  `bpftrace` probe on `hidp_send_frame` (Bluetooth HID transport) *can* see
  those frames — a hook for a future optional mode.
- One buzz per rumble burst with a fixed waveform — true per-motor strength
  would require reading effect payloads, which needs exclusive access to the
  gamepad (this relay deliberately never grabs it).
- Single gamepad (the first `Wireless Controller`-class device found).

## License

MIT — see [LICENSE](LICENSE).
