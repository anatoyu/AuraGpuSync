# AuraGpuSync

让 **华硕奥创 Armoury Crate（Aura Sync）的主色** 跟随到 **七彩虹 iGame RTX 5070 Ti Ultra W OC** 的灯带。

你在奥创里换主色，显卡自动跟着变。不用 iGameCenter，不装内核驱动，不需要管理员权限，也不修改奥创本体。

> **测试环境**：Windows 11 / Armoury Crate 6.7.6.0 / LightingService 3.11.08 / 七彩虹 iGame GeForce RTX 5070 Ti Ultra W OC 16GB（非 SFF，`7377:1500`）/ 华硕 B850M AYW GAMING WIFI。其他型号未验证。

## 为什么需要它

iGame RTX 5070 Ti Ultra W OC 没有 5V 3Pin ARGB 同步口，灯带只连在显卡自己的控制芯片上，所以奥创 Aura Sync 的设备列表里认不到它。

奥创也不会把内部渲染出来的逐帧灯光数据公开给其他程序。不过它每次改灯效时，都会把当前配置写进 `LightingService` 的两个文件：

- `C:\Program Files (x86)\LightingService\LastProfile.xml` — 当前模式、主色
- `C:\Program Files (x86)\LightingService\script\LastScript.xml` — 脚本灯效类型、频率、基色

AuraGpuSync 盯着这两个文件，解析出主色，再通过 NVIDIA NVAPI 的 I2C 通道发给七彩虹灯控。对“奥创变主色、显卡跟着变”这个目标，所见效果和原生神光同步一致。

## 工作原理

```
奥创里换灯效 / 换颜色
        ↓
LightingService 重写 LastProfile.xml + LastScript.xml
        ↓
AuraGpuSync 轮询文件 → 解析主色
        ↓
NVIDIA NVAPI I2C（GPU 端口 1、灯控地址 0x61）
        ↓
七彩虹显卡灯带（单区，整条一个颜色）
```

## 功能与限制

| 奥创灯效 | 显卡表现 |
|---|---|
| 常亮 / 静态颜色 | 精准跟随同一个主色（核心功能） |
| 黑暗 / 关灯 | 显卡灯带一起关 |
| 呼吸 | 同色，按脚本频率做亮度呼吸（近似） |
| 颜色循环 | 同色相循环（近似，周期来自公开校准数据） |
| 彩虹 | 锁定为 ROG PELTA 耳机的单色（当前测试耳机实测为纯黄；由 `config.json` 的 `rainbow_fixed_rgb: [255,255,0]` 配置） |
| 频闪 | 按脚本频率做亮度频闪（近似） |
| 音乐律动 / 屏幕取色 / Smart 等 | 用脚本基色兜底；没有基色时保持上一个颜色 |

显卡灯带是单区，整条只能一个颜色；逐灯珠、多色分区的效果做不了。动画类效果是“着色近似”，不是逐帧同步，速度常数来自其他主板的公开校准数据，换主板可能有偏差。

## 环境要求

- Windows 10/11 x64
- 已安装华硕 Armoury Crate / Aura Sync（`LightingService` 正在运行），并已在奥创里设置过灯效
- NVIDIA 显卡驱动（系统自带 `nvapi64.dll`）；当前版本只匹配七彩虹 RTX 5070 Ti Ultra W OC：`VEN 10DE / DEV 2C05 / SUBVEN 7377 / SUBDEV 1500`
- Python 3.10+，安装时勾选 “Add Python to PATH”（需要 `pythonw.exe` 在 PATH 中）
- 只使用 Python 标准库，无需 `pip install`

## 快速开始

1. 把本目录放到任意位置（不要放在中文用户名限制的路径外就行，当前已在中文路径下测试通过）。
2. 打开奥创，先设好任意灯效（比如常亮蓝色）。
3. 双击 `启动同步.cmd`，程序在后台运行。
4. 在奥创里换主色，看显卡是否跟随。
5. 可选：双击 `安装开机自启.cmd`，之后登录 Windows 自动启动；双击 `卸载开机自启.cmd` 取消。

> 本仓库脚本的文件名是中文；不喜欢的话可以自行改成英文。

## 命令行

```powershell
# 只看奥创当前解析结果和目标颜色（不写卡）
python aura_gpu_sync.py --dump

# 运行但不写卡，观察会发送什么
python aura_gpu_sync.py --dry-run

# 运行 5 秒后退出
python aura_gpu_sync.py --duration 5

# 关闭显卡灯带并退出
python aura_gpu_sync.py --off

# 临时覆盖彩虹采样相位 / 方向（不改 config.json）
python aura_gpu_sync.py --rainbow-offset 0.0 --rainbow-direction 1
```

日志：`AuraGpuSync.log`（自动轮换到约 2MB）。

## 彩虹模式：跟耳机同色

奥创的彩虹会让主板/内存/灯带各自显示多色渐变，但 ROG PELTA 耳机只有一个灯区，实际是固定的单色（2026-12-29 两张实拍里耳机标志都是黄色，像素采样约 `255,255,0`；而奥创脚本里 Headset 组的 `initColor` 是红色，读不到耳机实际单色）。所以彩虹模式下 AuraGpuSync 用 `config.json` 的 `rainbow_fixed_rgb` 把显卡锁成同款黄色：

```json
{
  "rainbow_hue_offset": 0.0,
  "rainbow_direction": 1,
  "rainbow_fixed_rgb": [255, 255, 0]
}
```

- `rainbow_fixed_rgb`：彩虹模式下显卡的固定 RGB，改成耳机实际颜色即可（例如 `[255, 220, 0]`）。删掉这个键或设为 `null`，就会回退到下面的色相相位模型。
- `rainbow_hue_offset`：相位模型下相对脚本起点的色相偏移（0~1，每 0.028 约 10°）。
- `rainbow_direction`：`1` 或 `-1`，控制色相是顺时针还是逆时针流动；若发现颜色反向漂移就改成 `-1`。

改完 `config.json` 后重开同步（先 `停止同步.cmd` 再 `启动同步.cmd`）。可用 `python aura_gpu_sync.py --dump` 看当前目标色，`--rainbow-offset` 可在不改文件的情况下临时试值。

## 文件

| 文件 | 作用 |
|---|---|
| `aura_gpu_sync.py` | 主程序：解析奥创状态、计算目标颜色、20Hz 跟随循环、单实例保护 |
| `nvapi_i2c.py` | NVIDIA NVAPI I2C + 七彩虹 Direct/Off 灯控协议 |
| `启动同步.cmd` | 手动启动后台进程（需要 `pythonw.exe` 在 PATH） |
| `停止同步.cmd` | 停止后台进程（显卡停在最后一个颜色） |
| `安装开机自启.cmd` / `卸载开机自启.cmd` | 管理登录启动快捷方式 |
| `config.json` | 彩虹模式采样相位/方向配置 |
| `README.md` | 本文档 |
| `THIRD_PARTY_NOTICES.md` | 第三方致谢与许可 |

## 安全与恢复

- 不安装驱动、不注册服务、不读改 vBIOS，只发 NVIDIA 官方 NVAPI 的 I2C 数据包到灯控芯片。
- 停止程序后显卡停在最后一个颜色；想恢复默认灯效，重启电脑或装回七彩虹 iGameCenter 手动选一个灯效。
- 不同批次/其他型号的显卡灯控协议可能不同；`nvapi_i2c.py` 目前写死为已测试型号的子系统 ID，不匹配时会直接退出，不写入。
- 逆向协议存在极低概率的灯控风险，请自担风险使用。

## 适配其他显卡

在 `nvapi_i2c.py` 的 `_find_colorful_gpu()` 中，把 `0x2C05`、`0x7377`、`0x1500` 改成目标卡的值；如果目标卡不是同一套 Colorful V1 协议，还需要调整 `colorful_direct_packet()`。没有实机验证的型号请不要直接照搬。

## 许可

本项目采用 **MITNC-1.0（MIT + NO CLAUDE License，`LicenseRef-MITNC-1.0`）**，全文见 [`LICENSE`](LICENSE)。该许可证不是 OSI 认可的开源许可证，也不等同于“仅限非商业使用”的许可证；使用前请阅读原文。

第三方思路、协议研究与校准数据的致谢见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
