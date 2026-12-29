# -*- coding: utf-8 -*-
"""Minimal ROG PELTA lighting control over HID (USB-C or 2.4 GHz dongle).

Protocol reverse-engineered by the pelta-control project:
  64-byte HID report id 0xCC
  GET  0x12 0x03                      -> mode, brightness, R, G, B at bytes 5..9
  SET  0x51 0x28 0x00 0x00 mode bri R G B
Modes: 1 static, 2 breathing, 3 strobing, 4 colour cycle.

Aura's Rainbow hands the single-zone headset to its own hardware colour-cycle
mode (4), whose live hue is not exposed anywhere. To keep the GPU bar exactly
in step with the headset we briefly take the headset out of that cycle and
stream it the same static colour as the GPU; the original state is restored
when synchronization ends. Requires `pip install hidapi`.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

log = logging.getLogger("AuraGpuSync.headset")

APP_DIR = Path(__file__).resolve().parent
STATE_FILE = APP_DIR / "headset_original.json"

ASUS_VID = 0x0B05
PELTA_USB_PID = 0x1B82
PELTA_DONGLE_PID = 0x1B84
VENDOR_USAGE_PAGE = 0xFF00
REPORT_ID = 0xCC
GET = 0x12
SET = 0x51
MODE_STATIC = 1
MODE_COLOR_CYCLE = 4


class PeltaHeadset:
    def __init__(self, hid_module, state_file: Path = STATE_FILE):
        self.hid = hid_module
        self.state_file = state_file
        self.device = None
        self.orig = None          # (mode, brightness, r, g, b)
        self.taken_over = False
        self.last_error = None
        self._open()

    def _open(self) -> bool:
        for pid in (PELTA_USB_PID, PELTA_DONGLE_PID):
            try:
                infos = self.hid.enumerate(ASUS_VID, pid)
            except Exception as exc:
                self.last_error = str(exc)
                continue
            # prefer the vendor-defined collection (usage page 0xFF00)
            infos = [d for d in infos if d.get("interface_number") == 3]
            infos.sort(key=lambda d: 0 if d.get("usage_page") == VENDOR_USAGE_PAGE else 1)
            for d in infos:
                dev = self.hid.device()
                try:
                    dev.open_path(d["path"])
                except Exception as exc:
                    self.last_error = str(exc)
                    continue
                state = self._get_lighting(dev)
                if state is not None:
                    self.device = dev
                    return True
                try:
                    dev.close()
                except Exception:
                    pass
        return False

    def _get_lighting(self, dev=None):
        dev = dev or self.device
        if dev is None:
            return None
        try:
            payload = bytes([REPORT_ID, GET, 0x03, 0, 0]) + bytes(59)
            dev.write(payload)
            reply = dev.read(64, 1500)
            if not reply or len(reply) < 10 or reply[0] != REPORT_ID or reply[1] != GET or reply[2] != 0x03:
                return None
            mode, bri, r, g, b = reply[5], reply[6], reply[7], reply[8], reply[9]
            return int(mode), int(bri), int(r), int(g), int(b)
        except Exception as exc:
            self.last_error = str(exc)
            return None

    def _set(self, mode, bri, r, g, b) -> bool:
        if self.device is None:
            return False
        try:
            payload = bytes([REPORT_ID, SET, 0x28, 0, 0, mode & 0xFF, bri & 0xFF, r & 0xFF, g & 0xFF, b & 0xFF]) + bytes(54)
            self.device.write(payload)
            return True
        except Exception as exc:
            self.last_error = str(exc)
            return False

    def take_over(self) -> bool:
        """Save the headset's current lighting state and enter static mode."""
        if self.device is None:
            return False
        state = self._get_lighting()
        if state is None:
            return False
        self.orig = state
        try:
            self.state_file.write_text(json.dumps({"mode": state[0], "brightness": state[1],
                                                    "r": state[2], "g": state[3], "b": state[4]}), encoding="utf-8")
        except OSError:
            pass
        self.taken_over = True
        return True

    def set_rgb(self, r: int, g: int, b: int) -> bool:
        if not self.taken_over or self.orig is None:
            return False
        bri = self.orig[1] if self.orig[1] > 0 else 50
        return self._set(MODE_STATIC, bri, r, g, b)

    def restore(self) -> bool:
        if self.orig is None:
            return False
        ok = self._set(*self.orig)
        if ok:
            self.taken_over = False
            self.orig = None
            try:
                self.state_file.unlink()
            except OSError:
                pass
        return ok

    def abandon(self) -> None:
        """Stop overriding without restoring (Aura has taken the headset back)."""
        self.taken_over = False
        self.orig = None
        try:
            self.state_file.unlink()
        except OSError:
            pass

    def close(self) -> None:
        if self.device is not None:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None


def restore_saved_headset(hid_module) -> bool:
    """Restore the saved lighting state after an unclean previous exit."""
    if not STATE_FILE.exists():
        return False
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return False
    hs = PeltaHeadset(hid_module)
    if hs.device is None:
        return False
    ok = hs._set(int(data["mode"]), int(data["brightness"]), int(data["r"]), int(data["g"]), int(data["b"]))
    if ok:
        try:
            STATE_FILE.unlink()
        except OSError:
            pass
    hs.close()
    return ok
