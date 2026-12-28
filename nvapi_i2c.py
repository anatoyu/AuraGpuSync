# -*- coding: utf-8 -*-
"""Minimal NVAPI I2C access + Colorful iGame GPU RGB protocol.

The NVAPI function-pointer interface IDs and the Colorful packet format
(CRC = 16-bit sum of all bytes before the CRC, little-endian) follow the
OpenRGB ColorfulGPUController / i2c_smbus_nvapi implementations.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

NVAPI_OK = 0

# NVAPI interface IDs (from OpenRGB dependencies/NVFC/nvapi.cpp)
_ID_INITIALIZE = 0x0150E828
_ID_UNLOAD = 0xD22BDD7E
_ID_ENUM_PHYSICAL_GPUS = 0xE5AC921F
_ID_GET_PCI_IDENTIFIERS = 0x2DDFB66E
_ID_I2C_WRITE_EX = 0x283AC65A
_ID_I2C_READ_EX = 0x4D7B0709

COLORFUL_I2C_ADDR = 0x61
COLORFUL_PORT_ID = 1

# Colorful GPU modes (V1 packet family, used by the RTX 5070 Ti Ultra W OC)
COLORFUL_MODE_OFF = 0x00
COLORFUL_MODE_DIRECT = 0x01
COLORFUL_MODE_BREATHING = 0x02
COLORFUL_MODE_SPECTRUM_CYCLE = 0x03


class NV_I2C_INFO_V3(ctypes.Structure):
    _fields_ = [
        ("version", wintypes.UINT),
        ("display_mask", wintypes.UINT),
        ("is_ddc_port", wintypes.BYTE),
        ("i2c_dev_address", wintypes.BYTE),
        ("i2c_reg_address", ctypes.c_void_p),
        ("reg_addr_size", wintypes.UINT),
        ("data", ctypes.c_void_p),
        ("size", wintypes.UINT),
        ("i2c_speed", wintypes.UINT),
        ("i2c_speed_khz", wintypes.UINT),
        ("port_id", wintypes.BYTE),
        ("is_port_id_set", wintypes.UINT),
    ]


NV_I2C_INFO_V3_VERSION = (3 << 16) | ctypes.sizeof(NV_I2C_INFO_V3)


def colorful_crc(data: bytearray) -> int:
    crc = 0
    for b in data[:-2]:
        crc += b
    return crc & 0xFFFF


def colorful_direct_packet(r: int, g: int, b: int, brightness: int = 0xFF) -> bytes:
    """Single-color (Direct) packet for the whole light bar."""
    pkt = bytearray([
        0xAA, 0xEF, 0x12, 0x03, COLORFUL_MODE_DIRECT, brightness & 0xFF,
        r & 0xFF, g & 0xFF, b & 0xFF, 0x00, 0x00,
    ])
    crc = colorful_crc(pkt)
    pkt[9] = crc & 0xFF
    pkt[10] = (crc >> 8) & 0xFF
    return bytes(pkt)


def colorful_off_packet() -> bytes:
    pkt = bytearray([0xAA, 0xEF, 0x12, 0x03, COLORFUL_MODE_OFF, 0x00, 0x00])
    crc = colorful_crc(pkt)
    pkt[5] = crc & 0xFF
    pkt[6] = (crc >> 8) & 0xFF
    return bytes(pkt)


class NvApiError(RuntimeError):
    pass


class NvApiI2C:
    """Owns the nvapi64.dll function pointers and a GPU physical handle."""

    def __init__(self) -> None:
        self.dll = ctypes.WinDLL("nvapi64.dll")
        query = self.dll.nvapi_QueryInterface
        query.argtypes = [ctypes.c_uint32]
        query.restype = ctypes.c_void_p
        self._query = query
        self._fn = {}
        self._get(_ID_INITIALIZE, "NvAPI_Initialize", [], ctypes.c_int32)
        self._get(_ID_UNLOAD, "NvAPI_Unload", [], ctypes.c_int32)
        self._get(
            _ID_ENUM_PHYSICAL_GPUS, "NvAPI_EnumPhysicalGPUs",
            [ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int32)], ctypes.c_int32,
        )
        self._get(
            _ID_GET_PCI_IDENTIFIERS, "NvAPI_GPU_GetPCIIdentifiers",
            [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32),
             ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int32,
        )
        self._get(
            _ID_I2C_WRITE_EX, "NvAPI_I2CWriteEx",
            [ctypes.c_void_p, ctypes.POINTER(NV_I2C_INFO_V3), ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int32,
        )
        self._get(
            _ID_I2C_READ_EX, "NvAPI_I2CReadEx",
            [ctypes.c_void_p, ctypes.POINTER(NV_I2C_INFO_V3), ctypes.POINTER(ctypes.c_uint32)], ctypes.c_int32,
        )
        rc = self._fn["NvAPI_Initialize"]()
        if rc != NVAPI_OK:
            raise NvApiError("NvAPI_Initialize failed: %s" % rc)
        self.handle = self._find_colorful_gpu()
        self.handshaken = False
        self.device_id = None

    def _get(self, iid: int, name: str, argtypes, restype) -> None:
        addr = self._query(iid)
        if not addr:
            raise NvApiError("nvapi_QueryInterface(0x%08X) returned NULL for %s" % (iid, name))
        self._fn[name] = ctypes.CFUNCTYPE(restype, *argtypes)(addr)

    def _find_colorful_gpu(self):
        handles = (ctypes.c_void_p * 64)()
        count = ctypes.c_int32(0)
        rc = self._fn["NvAPI_EnumPhysicalGPUs"](handles, ctypes.byref(count))
        if rc != NVAPI_OK:
            raise NvApiError("NvAPI_EnumPhysicalGPUs failed: %s" % rc)
        get_pci = self._fn["NvAPI_GPU_GetPCIIdentifiers"]
        for i in range(count.value):
            h = handles[i]
            dev = ctypes.c_uint32(0)
            sub = ctypes.c_uint32(0)
            rev = ctypes.c_uint32(0)
            ext = ctypes.c_uint32(0)
            rc = get_pci(h, ctypes.byref(dev), ctypes.byref(sub), ctypes.byref(rev), ctypes.byref(ext))
            if rc != NVAPI_OK:
                continue
            if (dev.value & 0xFFFF) == 0x10DE and (dev.value >> 16) == 0x2C05 \
                    and (sub.value & 0xFFFF) == 0x7377 and (sub.value >> 16) == 0x1500:
                return h
        raise NvApiError("Colorful RTX 5070 Ti Ultra W OC (10DE:2C05 / 7377:1500) not found")

    def _base_info(self, addr: int, buf, size: int) -> NV_I2C_INFO_V3:
        info = NV_I2C_INFO_V3()
        info.version = NV_I2C_INFO_V3_VERSION
        info.display_mask = 0
        info.is_ddc_port = 0
        info.i2c_dev_address = (addr << 1) & 0xFF
        info.i2c_reg_address = None
        info.reg_addr_size = 0
        info.data = ctypes.cast(buf, ctypes.c_void_p)
        info.size = size
        info.i2c_speed = 0xFFFF
        info.i2c_speed_khz = 0
        info.port_id = COLORFUL_PORT_ID
        info.is_port_id_set = 1
        return info

    def write(self, data: bytes, addr: int = COLORFUL_I2C_ADDR) -> int:
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        info = self._base_info(addr, buf, len(data))
        unknown = ctypes.c_uint32(0)
        rc = self._fn["NvAPI_I2CWriteEx"](self.handle, ctypes.byref(info), ctypes.byref(unknown))
        return rc

    def read(self, size: int = 64, addr: int = COLORFUL_I2C_ADDR) -> tuple[int, bytes]:
        buf = (ctypes.c_ubyte * size)()
        info = self._base_info(addr, buf, size)
        unknown = ctypes.c_uint32(0)
        rc = self._fn["NvAPI_I2CReadEx"](self.handle, ctypes.byref(info), ctypes.byref(unknown))
        n = min(int(info.size), size)
        return rc, bytes(buf[:n])

    def handshake(self) -> bool:
        """Colorful identification exchange (query only, no color change)."""
        rc = self.write(bytes([0xAA, 0xEF, 0x81, 0x02, 0x1C, 0x02]))
        if rc != NVAPI_OK:
            return False
        rc, resp = self.read(64)
        if rc != NVAPI_OK or len(resp) < 6:
            return False
        ok = resp[0:3] == b"\xAA\xEF\x81"
        if ok:
            self.device_id = resp[4] | (resp[5] << 8)
            self.handshaken = True
        return ok

    def set_color(self, r: int, g: int, b: int, brightness: int = 0xFF) -> int:
        if not self.handshaken and not self.handshake():
            raise NvApiError("Colorful handshake failed")
        return self.write(colorful_direct_packet(r, g, b, brightness))

    def set_off(self) -> int:
        if not self.handshaken and not self.handshake():
            raise NvApiError("Colorful handshake failed")
        return self.write(colorful_off_packet())

    def close(self) -> None:
        try:
            self._fn["NvAPI_Unload"]()
        except Exception:
            pass


if __name__ == "__main__":
    print("sizeof(NV_I2C_INFO_V3) =", ctypes.sizeof(NV_I2C_INFO_V3),
          "version=0x%X" % NV_I2C_INFO_V3_VERSION)
    api = NvApiI2C()
    ok = api.handshake()
    print("handshake:", ok, "device_id:", hex(api.device_id) if api.device_id is not None else None)
    api.close()
