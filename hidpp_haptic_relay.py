#!/usr/bin/env python3
"""hidpp-haptic-relay: relay gamepad force-feedback to Logitech mouse haptics.

Listens (non-exclusive, never grabs) to the gamepad's evdev FF_STATUS events and
plays an HID++ haptic waveform on a Logitech haptic mouse (MX Master 4).

The mouse side goes through Solaar's logitech_receiver library. This matters:
recent Logitech devices (MX Master 4) use the Centurion bridge protocol and
SILENTLY IGNORE plain HID++ written to their hidraw node - the library handles
the CPL framing and sub-device routing that makes requests actually land.

Only one process can talk HID++ to the mouse at a time: while any Solaar
process is running, this relay releases the mouse and waits, resuming
automatically (with a knock) once Solaar exits.

Configuration (environment variables):
  HAPTIC_MOUSE_NAME      substring to match the mouse name   (default: "mx master 4")
  RUMBLE_WAVEFORM        waveform name or hex id            (default: "knock")
  RUMBLE_MIN_INTERVAL_S  minimum seconds between buzzes     (default: 0.15)
"""
import os
import select
import struct
import sys
import time

from logitech_receiver import base as lr_base
from logitech_receiver import device as lr_device

MOUSE_NAME = os.environ.get("HAPTIC_MOUSE_NAME", "mx master 4").lower()
MIN_INTERVAL_S = float(os.environ.get("RUMBLE_MIN_INTERVAL_S", "0.15"))

HAPTIC_FEATURE = 0x19B0
WAVEFORMS = {
    "sharp_state_change": 0x00,
    "damp_state_change": 0x01,
    "sharp_collision": 0x02,
    "damp_collision": 0x03,
    "subtle_collision": 0x04,
    "happy_alert": 0x05,
    "angry_alert": 0x06,
    "completed": 0x07,
    "square": 0x08,
    "wave": 0x09,
    "firework": 0x0A,
    "mad": 0x0B,
    "knock": 0x0C,
    "jingle": 0x0D,
    "ringing": 0x0E,
    "whisper_collision": 0x1B,
}
_wave = os.environ.get("RUMBLE_WAVEFORM", "knock").lower()
if _wave in WAVEFORMS:
    WAVEFORM = WAVEFORMS[_wave]
else:
    try:
        WAVEFORM = int(_wave, 16)
    except ValueError:
        print(f"unknown RUMBLE_WAVEFORM '{_wave}', using knock", flush=True)
        WAVEFORM = WAVEFORMS["knock"]

EV_FF_STATUS = 0x15  # evdev event type: force-feedback playback state
EVENT_STRUCT = struct.Struct("qqHHi")  # input_event on 64-bit: 24 bytes


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def solaar_running():
    return os.system("pgrep -f 'local/bin/solaar[ ]' >/dev/null 2>&1") == 0


def find_gamepad_event_node():
    """Return /dev/input/eventN for a gamepad: an input named 'Wireless
    Controller' with a jsN handler (standard DualShock/DualSense over BT).

    Reads /proc/bus/input/devices only - the device is never grabbed, so
    gameplay input is completely unaffected.
    """
    try:
        with open("/proc/bus/input/devices") as f:
            blocks = f.read().split("\n\n")
    except OSError:
        return None
    for block in blocks:
        if 'N: Name="Wireless Controller"' not in block:
            continue
        for line in block.split("\n"):
            if not line.startswith("H:"):
                continue
            handlers = line.split()
            has_js = any(t.startswith("js") for t in handlers)
            for t in handlers:
                name = t.split("=", 1)[-1]  # "Handlers=event10" -> "event10"
                if has_js and name.startswith("event") and name[5:].isdigit():
                    return "/dev/input/" + name
    return None


def find_mouse():
    """Find the haptic mouse through Solaar's enumeration (Centurion-aware)."""
    try:
        for dev_info in lr_base.receivers_and_devices():
            if not getattr(dev_info, "isDevice", False):
                continue
            try:
                if getattr(dev_info, "centurion", False):
                    d = lr_device.create_centurion_receiver(lr_base, dev_info)
                else:
                    d = lr_device.create_device(lr_base, dev_info)
            except Exception as e:
                print(f"device open failed for {dev_info.path}: {e}", flush=True)
                continue
            if d and MOUSE_NAME in (d.name or "").lower():
                if d.ping():
                    return d
    except Exception as e:
        print(f"enumerate failed: {e}", flush=True)
    return None


def play_wave(dev):
    try:
        dev.feature_request(HAPTIC_FEATURE, 0x40, WAVEFORM)
        return True
    except Exception as e:
        print(f"haptic play failed: {e}", flush=True)
        return False


def main():
    log(f"hidpp-haptic-relay starting (mouse='{MOUSE_NAME}' waveform={WAVEFORM:#04x})")
    gamepad_fd = None
    mouse = None
    last_trigger = 0.0
    active_effects = set()
    paused = False

    while True:
        # yield the mouse to Solaar while it runs - HID++ replies cannot be shared
        if solaar_running():
            if mouse is not None:
                log("Solaar detected; releasing the mouse until Solaar exits")
                mouse = None
                paused = True
            time.sleep(3)
            continue
        if paused:
            log("Solaar gone; reclaiming mouse (knock = relay active again)")
            paused = False

        # (re)acquire the mouse
        if mouse is None:
            mouse = find_mouse()
            if mouse is None:
                log(f"haptic mouse '{MOUSE_NAME}' not found yet, retrying in 5s")
                time.sleep(5)
                continue
            log(f"mouse found: {mouse.name}")
            play_wave(mouse)  # self-test: you should feel this
            log("self-test buzz sent")

        # (re)acquire the gamepad
        if gamepad_fd is None:
            gamepad_path = find_gamepad_event_node()
            if gamepad_path is None:
                log("gamepad not found yet, retrying in 5s")
                time.sleep(5)
                try:
                    if not mouse.ping():
                        mouse = None
                except Exception:
                    mouse = None
                continue
            try:
                gamepad_fd = os.open(gamepad_path, os.O_RDONLY | os.O_NONBLOCK)
                log(f"gamepad listening on {gamepad_path} (no grab; input untouched)")
            except OSError as e:
                log(f"cannot open {gamepad_path}: {e}")
                time.sleep(5)
                continue

        try:
            readable, _, _ = select.select([gamepad_fd], [], [], 2.0)
        except OSError:
            os.close(gamepad_fd)
            gamepad_fd = None
            continue

        if not readable:
            continue

        try:
            data = os.read(gamepad_fd, 4096)
        except BlockingIOError:
            continue
        except OSError:
            os.close(gamepad_fd)
            gamepad_fd = None
            log("gamepad gone; waiting for it to reconnect")
            continue

        for offset in range(0, len(data) - EVENT_STRUCT.size + 1, EVENT_STRUCT.size):
            _, _, ev_type, ev_code, ev_value = EVENT_STRUCT.unpack_from(data, offset)
            if ev_type != EV_FF_STATUS:
                continue
            if ev_value:
                active_effects.add(ev_code)
            else:
                active_effects.discard(ev_code)

            now = time.time()
            if active_effects and now - last_trigger >= MIN_INTERVAL_S:
                if play_wave(mouse):
                    last_trigger = now
                    log(f"rumble (effects: {sorted(active_effects)}) -> {WAVEFORM:#04x}")
                active_effects.clear()  # one buzz per burst


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
