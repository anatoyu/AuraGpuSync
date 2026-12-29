# -*- coding: utf-8 -*-
"""Measured ROG PELTA (AURA Rainbow) hardware colour-cycle curve.

Sampled from a 31.76 s Redmi K70 Ultra video of the two ROG logos (2026-12-29).
The headset had been put back into its own color-cycle mode (HID mode=4) at that point.
Period 20.0 s; the cycle runs clockwise around the hue wheel (hue decreasing).
HUE_TABLE holds 200 samples of HSV hue (degrees) at 0.05 s intervals.
Phase zero is the first frame of the video; EPOCH is that frame in Unix time (UTC).
"""
from __future__ import annotations
import math

EPOCH = 1798552117.218854  # 2026-12-29 21:48:37.219 +08:00
PERIOD = 20.0
HUE_TABLE = [
    197.9, 196.4, 196.1, 194.4, 193.2, 191.7, 191.2, 190.5, 190.0, 189.2,
    188.5, 188.2, 188.1, 187.9, 187.6, 187.2, 186.9, 186.4, 186.0, 185.5,
    185.0, 184.4, 183.9, 183.4, 182.9, 182.3, 181.7, 181.1, 180.6, 180.1,
    179.6, 179.0, 178.5, 177.8, 177.2, 176.3, 175.4, 174.3, 173.3, 172.1,
    171.1, 169.9, 168.5, 167.0, 164.9, 162.9, 160.3, 158.0, 155.2, 152.4,
    149.6, 146.9, 144.8, 142.5, 140.4, 137.7, 134.8, 131.1, 127.8, 124.4,
    121.1, 117.6, 114.3, 110.9, 107.9, 105.2, 102.9, 100.9, 98.5, 96.7,
    94.6, 92.5, 90.2, 87.7, 76.4, 64.7, 54.1, 52.8, 51.5, 50.0,
    48.8, 48.9, 49.3, 48.6, 46.4, 44.5, 44.0, 44.2, 44.4, 45.3,
    46.2, 47.6, 47.0, 48.6, 46.7, 46.5, 44.7, 45.7, 44.1, 42.7,
    41.5, 42.2, 41.7, 41.2, 41.0, 40.8, 40.3, 39.3, 38.1, 36.5,
    34.9, 33.7, 32.7, 31.5, 30.3, 29.1, 28.2, 27.2, 25.7, 23.7,
    21.3, 18.9, 13.4, 2.5, 349.6, 338.9, 333.5, 330.0, 327.3, 324.9,
    322.8, 320.7, 318.9, 317.3, 315.6, 314.2, 312.8, 311.8, 310.7, 309.2,
    308.1, 307.3, 306.9, 306.2, 305.6, 304.9, 304.2, 303.5, 303.0, 302.3,
    301.5, 300.8, 300.1, 299.4, 298.6, 297.7, 297.0, 296.2, 295.4, 294.4,
    293.5, 292.3, 291.3, 290.4, 290.1, 289.9, 289.6, 288.8, 287.5, 285.8,
    284.0, 281.8, 279.8, 277.8, 275.9, 273.8, 271.2, 268.4, 265.4, 262.4,
    259.2, 256.1, 252.3, 247.2, 241.1, 234.8, 228.9, 223.5, 219.4, 216.1,
    213.6, 211.3, 209.6, 208.0, 206.7, 205.5, 204.2, 202.8, 201.5, 199.4,
]


def hue_at(timestamp: float, epoch: float | None = None, period: float | None = None, shift_deg: float = 0.0) -> float:
    """Return the headset LED hue in degrees (0-360) at an absolute Unix time."""
    ep = EPOCH if epoch is None else epoch
    per = PERIOD if period is None else period
    n = len(HUE_TABLE)
    phase = ((timestamp - ep) / per) % 1.0
    x = phase * n
    i = int(math.floor(x)) % n
    f = x - math.floor(x)
    a = HUE_TABLE[i]
    b = HUE_TABLE[(i + 1) % n]
    delta = ((b - a + 180.0) % 360.0) - 180.0
    return (a + delta * f + shift_deg) % 360.0
