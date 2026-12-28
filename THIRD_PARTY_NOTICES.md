# Third-party notices

AuraGpuSync 的最终代码只依赖 Python 标准库，没有打包或再分发下列项目的源代码；但它参考了这些项目的公开研究、协议资料和校准数据。在此致谢并保留相应声明。

## gmk104-aura

- 项目：https://github.com/fjorge9-arch/gmk104-aura
- 用途：ASUS Aura `LastProfile.xml` / `LastScript.xml` 文件格式解析、脚本灯效前缀映射、颜色循环/彩虹的速度与相位校准常数（`AuraGpuSync` 中的 `CYCLE_SECONDS_AT_DEFAULT`、`CYCLE_HUE_TABLE`、`RAINBOW_SECONDS_AT_DEFAULT` 等来自该项目的 `docs/aura-internals.md` 与 `docs/effects-and-calibration.md`）。
- 许可证：MIT

```
MIT License

Copyright (c) 2026 gmk104-aura contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## OpenRGB

- 项目：https://github.com/CalcProgrammer1/OpenRGB
- 用途：Colorful GPU 灯控协议与 Windows NVAPI I2C 访问方式的公开逆向成果（`Controllers/ColorfulGPUController/`、`i2c_smbus/Windows/i2c_smbus_nvapi.cpp`）。`nvapi_i2c.py` 是为此工具独立编写的 Python 实现，没有复制 OpenRGB 的 C++ 源文件。
- 许可证：GPL-2.0-or-later（仅作协议研究与互操作参考，本仓库不包含 OpenRGB 源代码）

## AuraSync-MQTT

- 项目：https://github.com/samuel95207/AuraSync-MQTT
- 用途：了解 `LightingService` 的 `AsRogAuraService.ServiceMediator.1` COM 通道，用于本研究阶段的只读探测；最终程序不依赖它，只读取 `LightingService` 写出的文件。

## 商标声明

ASUS、ROG、Armoury Crate、Aura Sync 是华硕电脑股份有限公司的商标；Colorful、iGame 是七彩虹的商标；NVIDIA、GeForce 是 NVIDIA Corporation 的商标。本项目与上述公司无关，未获其认可或背书。
