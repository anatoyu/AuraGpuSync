# -*- coding: utf-8 -*-
r"""AuraGpuSync - follow ASUS Armoury Crate (Aura Sync) main color on a
Colorful iGame RTX 5070 Ti Ultra W OC light bar.

How it works
------------
* Watches LightingService's LastProfile.xml / script\LastScript.xml.
* Extracts the active Aura effect and its main color (see the gmk104-aura
  project's "ASUS Aura Sync internals" notes for the file formats).
* Sends that color to the GPU's RGB controller through NVIDIA NVAPI I2C
  (address 0x61, port 1), using the Colorful Direct packet documented by
  OpenRGB's ColorfulGPUController.

The GPU bar is single-zone: every LED takes the same color.  Animated Aura
effects are approximated by streaming one color/brightness value at ~20 Hz.
No driver installation, no service, no admin required.
"""
from __future__ import annotations

import argparse
import colorsys
import ctypes
import json
import logging
import math
import os
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from nvapi_i2c import NvApiI2C, NvApiError

try:
    import hid  # hidapi
    from pelta_headset import PeltaHeadset, restore_saved_headset
except Exception:  # headset sync is optional
    hid = None
    PeltaHeadset = None
    restore_saved_headset = None

APP_DIR = Path(__file__).resolve().parent
LS_DIR = Path(os.environ.get("AURA_LS_DIR", r"C:\Program Files (x86)\LightingService"))
PROFILE = LS_DIR / "LastProfile.xml"
SCRIPT = LS_DIR / "script" / "LastScript.xml"
LOG_FILE = APP_DIR / "AuraGpuSync.log"
CONFIG_FILE = APP_DIR / "config.json"

# Calibration carried over from gmk104-aura's ROG STRIX X570-E measurements.
# These affect only the speed/phase of program-driven animations; solid
# colors do not use them.
CYCLE_SECONDS_AT_DEFAULT = 12.5
CYCLE_DEFAULT_FREQ = 0.02
CYCLE_HUE_TABLE = [
    0.0, 24.0, 47.0, 72.0, 95.0, 126.0, 141.0, 148.0, 160.0, 185.0, 215.0, 252.0,
    267.0, 277.0, 288.0, 294.0, 299.0, 305.0, 314.0, 323.0, 331.0, 338.0, 345.0,
    352.0, 360.0,
]
RAINBOW_SECONDS_AT_DEFAULT = 14.5
RAINBOW_DEFAULT_FREQ = 0.2
# Rainbow is a multi-colour effect. The GPU bar is single-zone, so follow the
# ROG PELTA headset instead: it has a single LED (one color at a time), which
# sits at the wave origin of its Aura group (RainbowSingleEff1, length 16,
# phase 16 -> zero spatial offset). hue = offset + direction * t / period.
RAINBOW_HUE_OFFSET = 0.0
RAINBOW_DIRECTION = 1.0
# Optional constant RGB for Rainbow mode (e.g. copy a single-color headset
# whose color the Aura script does not expose as a live value).
RAINBOW_FIXED_RGB = None
REFRESH_SECONDS = 5.0
TICK_SECONDS = 0.05

log = logging.getLogger("AuraGpuSync")
_MUTEX_HANDLE = None


def acquire_single_instance() -> bool:
    """Return False when another AuraGpuSync process already owns the mutex."""
    global _MUTEX_HANDLE
    if _MUTEX_HANDLE is not None:
        return True
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    k32.CreateMutexW.restype = ctypes.c_void_p
    handle = k32.CreateMutexW(None, False, "Local\\AuraGpuSync_SingleInstance")
    if not handle:
        return False
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return False
    _MUTEX_HANDLE = handle
    return True


@dataclass(frozen=True)
class Hsl:
    h: float
    s: float
    l: float

    def is_black(self) -> bool:
        return self.l <= 0.0001 or self.s <= 0.0001 and self.l <= 0.0001

    def to_rgb(self) -> tuple[int, int, int]:
        r, g, b = colorsys.hls_to_rgb(self.h % 1.0, max(0.0, min(1.0, self.l)),
                                      max(0.0, min(1.0, self.s)))
        return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


@dataclass
class AuraState:
    mode: str = ""
    effect: str = "unknown"      # off / solid / breathing / colorcycle / rainbow / strobing / starry / unsupported
    color: Hsl | None = None
    freq: float = 0.0
    raw_key: str = ""
    changed_at: float = 0.0
    base_color: Hsl = Hsl(0.0, 1.0, 0.5)


def _f(text: str | None, default: float = 0.0) -> float:
    if text is None:
        return default
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return default


def _child_text(node: ET.Element, name: str) -> str | None:
    el = node.find(name)
    return (el.text or "").strip() if el is not None and el.text is not None else None


def _desc_text(node: ET.Element, name: str) -> str | None:
    el = node.find(".//" + name)
    return (el.text or "").strip() if el is not None and el.text is not None else None


def _sorted_scenes(root: ET.Element) -> list[ET.Element]:
    scenes = list(root.iter("scene"))
    return sorted(scenes, key=lambda s: 0 if s.get("key", "").startswith("S0") else 1)


def parse_profile(path: Path) -> AuraState:
    root = ET.parse(str(path)).getroot()
    st = AuraState()
    scene = next((s for s in root.iter("scene") if s.get("key") == "S0"), None)
    if scene is None:
        scene = next(root.iter("scene"), None)
    if scene is None:
        raise ValueError("profile has no scene")
    mode = scene.find("mode")
    if mode is None:
        raise ValueError("profile has no mode")
    st.mode = mode.get("key", "")
    color = None
    for led in mode.iter("led"):
        if _child_text(led, "DeviceName") == "Mainboard_Master":
            h = _f(led.findtext("hue"))
            s = _f(led.findtext("saturation"))
            l = _f(led.findtext("lightness"))
            if s > 0 or l > 0:
                color = Hsl(h, s, l)
            else:
                raw = int((led.findtext("color") or "0").strip())
                r, gg, b = raw & 0xFF, (raw >> 8) & 0xFF, (raw >> 16) & 0xFF
                hh, ll, ss = colorsys.rgb_to_hls(r / 255.0, gg / 255.0, b / 255.0)
                color = Hsl(hh, ss, ll)
            break
    if color is None:
        color = Hsl(0.0, 1.0, 0.5)
    st.base_color = color
    if st.mode != "100":
        st.effect = "off" if (color.l <= 0.0001) else "solid"
        st.color = color
    else:
        st.effect = "solid"
        st.color = color
    return st


def _init_color(node: ET.Element) -> Hsl | None:
    ic = node.find("initColor")
    if ic is None:
        return None
    h = _f(ic.findtext("hue"), float("nan"))
    s = _f(ic.findtext("saturation"), float("nan"))
    l = _f(ic.findtext("lightness"), float("nan"))
    if any(math.isnan(v) for v in (h, s, l)):
        return None
    return Hsl(h, s, l)


def _first_wave_freq(node: ET.Element) -> float:
    wave = node.find(".//wave")
    if wave is None:
        return 0.0
    return _f(wave.findtext("freq"), 0.0)


def parse_script(st: AuraState, path: Path) -> AuraState:
    if st.mode != "100" or not path.exists():
        return st
    root = ET.parse(str(path)).getroot()
    all_effects = list(root.iter("effect"))

    # Smart (thermal) mode: keep the main color as a static approximation for now.
    smart = any(e.get("key") == "Smartmode" for e in all_effects)
    if smart:
        st.effect = "solid"
        st.color = st.base_color
        st.raw_key = "Smartmode"
        return st

    mb_keys = []
    for g in root.iter("group"):
        k = g.get("key")
        if not k:
            continue
        for d in g.iter("device"):
            t = _child_text(d, "type")
            if t == "Mainboard_Master":
                mb_keys.append(k)
                break
    effect_list = root.find("effectList")
    list_effects = list(effect_list.iter("effect")) if effect_list is not None else []
    by_key = {e.get("key"): e for e in list_effects}
    chosen = None
    # prefer Star* when present (starry night has background + stars)
    for k in mb_keys:
        if k and k.startswith("Star") and k in by_key:
            chosen = by_key[k]
            break
    if chosen is None:
        for k in mb_keys:
            if k in by_key:
                chosen = by_key[k]
                break
    if chosen is None:
        for e in list_effects:
            k = e.get("key") or ""
            if k.endswith("0"):
                chosen = e
                break
    if chosen is None:
        st.effect = "unsupported"
        st.raw_key = "script without mainboard effect"
        st.color = st.base_color
        return st
    key = chosen.get("key") or ""
    st.raw_key = key
    prefix = key.rstrip("0123456789")
    color = _init_color(chosen)
    freq = _first_wave_freq(chosen)
    st.freq = freq
    if prefix == "StaticSingleEff":
        st.effect = "off" if (color is not None and color.l <= 0.0001) else "solid"
        st.color = color if color is not None else st.base_color
    elif prefix == "BreathSingleEff":
        st.effect = "breathing"
        st.color = color if color is not None else st.base_color
    elif prefix == "ColorCycleSingleEff":
        st.effect = "colorcycle"
        st.color = color if color is not None else st.base_color
    elif prefix == "RainbowSingleEff":
        st.effect = "rainbow"
        st.color = color
    elif prefix == "StrobingSingleEff":
        st.effect = "strobing"
        st.color = color if color is not None else st.base_color
    elif prefix == "StarSingleEff":
        st.effect = "starry"
        st.color = color if color is not None else st.base_color
    else:
        st.effect = "unsupported"
        st.color = color
    return st


class AuraWatcher:
    def __init__(self, profile: Path = PROFILE, script: Path = SCRIPT) -> None:
        self.profile = profile
        self.script = script
        self._mtimes: tuple[float, float] = (-1.0, -1.0)
        self.state = AuraState()

    @staticmethod
    def _mtime(p: Path) -> float:
        try:
            return os.path.getmtime(p)
        except OSError:
            return -1.0

    def poll(self) -> bool:
        m = (self._mtime(self.profile), self._mtime(self.script))
        if m == self._mtimes:
            return False
        if m[0] < 0:
            return False
        try:
            st = parse_script(parse_profile(self.profile), self.script)
        except Exception as exc:  # files may be mid-rewrite; retry next tick
            log.debug("Aura profile read failed (will retry): %s", exc)
            return False
        st.changed_at = max(m)
        self.state = st
        self._mtimes = m
        log.info("Aura state: mode=%s effect=%s key=%s color=%s freq=%.3f",
                 st.mode, st.effect, st.raw_key, st.color, st.freq)
        return True


def _cycle_hue(phase: float) -> float:
    p = (phase % 1.0) * 24.0
    i = min(int(math.floor(p)), 23)
    f = p - i
    a = CYCLE_HUE_TABLE[i]
    b = CYCLE_HUE_TABLE[i + 1]
    return (a + (b - a) * f) / 360.0


def _cycle_seconds(freq: float) -> float:
    return max(2.0, min(300.0, CYCLE_SECONDS_AT_DEFAULT * CYCLE_DEFAULT_FREQ / max(abs(freq), 0.001)))


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        log.warning("config.json invalid, using defaults: %s", exc)
        return {}


@dataclass
class Target:
    r: int = 0
    g: int = 0
    b: int = 0
    brightness: int = 255
    off: bool = False
    note: str = ""


def compute_target(st: AuraState, now: float, last: Target | None) -> Target:
    if st.effect == "off" or st.color is None and st.effect != "rainbow":
        return Target(off=True, note="off")
    t = max(0.0, now - st.changed_at) if st.changed_at else 0.0
    color = st.color or Hsl(0.0, 1.0, 0.5)
    if st.effect == "solid":
        r, g, b = color.to_rgb()
        return Target(r, g, b, 255, False, "solid")
    if st.effect == "breathing":
        r, g, b = color.to_rgb()
        period = 1.0 / max(abs(st.freq), 0.01)
        alpha = 0.5 - 0.5 * math.cos(2.0 * math.pi * t / period)
        return Target(r, g, b, max(0, min(255, int(round(alpha * 255)))), False, "breathing")
    if st.effect == "strobing":
        r, g, b = color.to_rgb()
        f = max(abs(st.freq), 0.05)
        phase = (t * f) % 1.0
        return Target(r, g, b, max(0, min(255, int(round((1.0 - phase) * 255)))), False, "strobing")
    if st.effect == "colorcycle":
        secs = _cycle_seconds(st.freq)
        direction = 1.0 if st.freq < 0 else -1.0
        c = _cycle_hue(direction * t / secs)
        rr, gg, bb = Hsl(c, st.color.s if st.color and st.color.s > 0 else 1.0,
                         st.color.l if st.color and st.color.l > 0 else 0.5).to_rgb()
        return Target(rr, gg, bb, 255, False, "colorcycle")
    if st.effect == "rainbow":
        if RAINBOW_FIXED_RGB is not None:
            rr, gg, bb = RAINBOW_FIXED_RGB
            return Target(rr, gg, bb, 255, False, "rainbow-headset-fixed")
        period = RAINBOW_SECONDS_AT_DEFAULT * RAINBOW_DEFAULT_FREQ / max(abs(st.freq), 0.01)
        h = (RAINBOW_HUE_OFFSET + RAINBOW_DIRECTION * (t / period)) % 1.0
        rr, gg, bb = Hsl(h, 1.0, 0.5).to_rgb()
        return Target(rr, gg, bb, 255, False, "rainbow")
    if st.effect == "starry":
        r, g, b = color.to_rgb()
        return Target(r, g, b, 255, False, "starry-base")
    # unsupported: use the script's base color when it is not black, otherwise keep last
    if color.l > 0.0001:
        r, g, b = color.to_rgb()
        return Target(r, g, b, 255, False, "unsupported-base")
    if last is not None:
        return last
    return Target(0, 0, 0, 0, True, "unsupported-idle")


def setup_logging(verbose: bool = True) -> None:
    log.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > 2_000_000:
            backup = LOG_FILE.with_suffix(".log.old")
            try:
                backup.unlink()
            except OSError:
                pass
            LOG_FILE.rename(backup)
        fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except OSError:
        pass
    if verbose and sys.stdout is not None:
        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        sh.setFormatter(fmt)
        log.addHandler(sh)


def main() -> int:
    global RAINBOW_HUE_OFFSET, RAINBOW_DIRECTION, RAINBOW_FIXED_RGB
    ap = argparse.ArgumentParser(description="Aura main color -> Colorful GPU light follower")
    ap.add_argument("--dump", action="store_true", help="print parsed Aura state and target, then exit")
    ap.add_argument("--dry-run", action="store_true", help="do not write to the GPU")
    ap.add_argument("--duration", type=float, default=0.0, help="run for N seconds, then exit (0 = forever)")
    ap.add_argument("--off", action="store_true", help="turn the GPU light off and exit")
    ap.add_argument("--rainbow-offset", type=float, default=None,
                    help="rainbow sample hue offset, 0..1 (overrides config.json)")
    ap.add_argument("--rainbow-direction", type=float, default=None,
                    help="rainbow hue direction: 1 or -1 (overrides config.json)")
    args = ap.parse_args()
    setup_logging(verbose=True)
    cfg = load_config()
    if cfg.get("rainbow_hue_offset") is not None:
        RAINBOW_HUE_OFFSET = float(cfg["rainbow_hue_offset"])
    if cfg.get("rainbow_direction") is not None:
        RAINBOW_DIRECTION = 1.0 if float(cfg["rainbow_direction"]) >= 0 else -1.0
    if args.rainbow_offset is not None:
        RAINBOW_HUE_OFFSET = args.rainbow_offset
    if args.rainbow_direction is not None:
        RAINBOW_DIRECTION = 1.0 if args.rainbow_direction >= 0 else -1.0
    fixed = cfg.get("rainbow_fixed_rgb")
    if isinstance(fixed, (list, tuple)) and len(fixed) == 3:
        RAINBOW_FIXED_RGB = tuple(max(0, min(255, int(v))) for v in fixed)
    log.info("rainbow sample: fixed_rgb=%s hue_offset=%.3f direction=%+.0f",
             RAINBOW_FIXED_RGB, RAINBOW_HUE_OFFSET, RAINBOW_DIRECTION)
    if not args.dump and not acquire_single_instance():
        log.error("AuraGpuSync is already running - not starting a second copy")
        return 1

    watcher = AuraWatcher()
    watcher.poll()
    if args.dump:
        st = watcher.state
        target = compute_target(st, time.time(), None)
        print("Aura state:", st)
        print("Target:", target)
        return 0
    if args.off:
        api = NvApiI2C()
        ok = api.handshake()
        log.info("handshake=%s device_id=%s", ok, hex(api.device_id) if api.device_id is not None else None)
        rc = api.set_off()
        log.info("GPU off rc=%s", rc)
        api.close()
        return 0 if rc == 0 else 1

    api = None
    if not args.dry_run:
        try:
            api = NvApiI2C()
            ok = api.handshake()
            log.info("NVAPI ready; handshake=%s device_id=%s", ok,
                     hex(api.device_id) if api.device_id is not None else None)
            if not ok:
                log.error("Colorful handshake failed - GPU light untouched")
                return 1
        except Exception as exc:
            log.error("NVAPI init failed: %s", exc)
            return 1
    else:
        log.info("dry-run: no GPU writes")

    headset = None
    if not args.dry_run and hid is not None and PeltaHeadset is not None:
        try:
            restore_saved_headset(hid)
        except Exception as exc:
            log.warning("ROG PELTA saved-state restore failed: %s", exc)
        try:
            headset = PeltaHeadset(hid)
            if headset.device is None:
                log.warning("ROG PELTA HID not found; continuing with GPU only")
                headset = None
            else:
                log.info("ROG PELTA HID ready for Rainbow sync")
        except Exception as exc:
            log.warning("ROG PELTA HID init failed: %s", exc)
            headset = None

    start = time.monotonic()
    last_target: Target | None = None
    last_sent_at = -1e9
    last_sent_key = None
    last_log_note = None
    last_log_at = 0.0
    error_logged_at = -1e9
    try:
        while True:
            watcher.poll()
            st = watcher.state
            if headset is not None and headset.taken_over and st.effect != "rainbow":
                headset.abandon()
                log.info("ROG PELTA released to Aura (effect is now %s)", st.effect)
            now_epoch = time.time()
            target = compute_target(st, now_epoch, last_target)
            key = (target.off, target.r, target.g, target.b, target.brightness)
            due_refresh = (time.monotonic() - last_sent_at) >= REFRESH_SECONDS
            if key != last_sent_key or due_refresh:
                if args.dry_run:
                    if key != last_sent_key:
                        log.info("DRY would send: off=%s rgb=(%d,%d,%d) brightness=%d note=%s effect=%s",
                                 target.off, target.r, target.g, target.b, target.brightness, target.note, st.effect)
                    last_sent_key = key
                    last_sent_at = time.monotonic()
                else:
                    try:
                        if target.off:
                            rc = api.set_off()
                        else:
                            rc = api.set_color(target.r, target.g, target.b, target.brightness)
                        if rc == 0:
                            if st.effect == "rainbow" and headset is not None and not target.off:
                                if not headset.taken_over:
                                    if headset.take_over():
                                        log.info("ROG PELTA taken over for Rainbow sync (orig mode=%d bri=%d rgb=%d,%d,%d)",
                                                 headset.orig[0], headset.orig[1], headset.orig[2],
                                                 headset.orig[3], headset.orig[4])
                                    elif time.time() - error_logged_at > 5:
                                        log.warning("ROG PELTA takeover failed: %s", headset.last_error)
                                        error_logged_at = time.time()
                                if headset.taken_over and not headset.set_rgb(target.r, target.g, target.b):
                                    if time.time() - error_logged_at > 5:
                                        log.warning("ROG PELTA write failed: %s", headset.last_error)
                                        error_logged_at = time.time()
                            if key != last_sent_key:
                                animated = st.effect in ("rainbow", "colorcycle", "breathing", "strobing")
                                now_mono = time.monotonic()
                                if (not animated) or target.note != last_log_note or (now_mono - last_log_at) > 30.0:
                                    log.info("GPU <- %s rgb=(%d,%d,%d) brightness=%d effect=%s",
                                             target.note, target.r, target.g, target.b, target.brightness, st.effect)
                                    last_log_note = target.note
                                    last_log_at = now_mono
                            last_sent_key = key
                            last_sent_at = time.monotonic()
                        else:
                            if time.time() - error_logged_at > 5:
                                log.warning("GPU write rc=%s (will retry)", rc)
                                error_logged_at = time.time()
                    except Exception as exc:
                        if time.time() - error_logged_at > 5:
                            log.warning("GPU write failed: %s (will retry)", exc)
                            error_logged_at = time.time()
                last_target = target
            if args.duration and (time.monotonic() - start) >= args.duration:
                break
            time.sleep(TICK_SECONDS)
    except KeyboardInterrupt:
        log.info("stopped by user")
    finally:
        if headset is not None:
            if headset.taken_over:
                if headset.restore():
                    log.info("ROG PELTA restored to original lighting")
                else:
                    log.warning("ROG PELTA restore failed: %s", headset.last_error)
            headset.close()
        if api is not None:
            api.close()
    log.info("AuraGpuSync exit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
