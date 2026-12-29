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
| 彩虹 | 与 ROG PELTA 耳机同步变色：程序通过 HID 把耳机切到静态并逐帧写入和显卡相同的颜色，退出时恢复耳机原灯光 |
| 频闪 | 按脚本频率做亮度频闪（近似） |
| 音乐律动 / 屏幕取色 / Smart 等 | 用脚本基色兜底；没有基色时保持上一个颜色 |

显卡灯带是单区，整条只能一个颜色；逐灯珠、多色分区的效果做不了。动画类效果是“着色近似”，不是逐帧同步，速度常数来自其他主板的公开校准数据，换主板可能有偏差。

## 环境要求

- Windows 10/11 x64
- 已安装华硕 Armoury Crate / Aura Sync（`LightingService` 正在运行），并已在奥创里设置过灯效
- NVIDIA 显卡驱动（系统自带 `nvapi64.dll`）；当前版本只匹配七彩虹 RTX 5070 Ti Ultra W OC：`VEN 10DE / DEV 2C05 / SUBVEN 7377 / SUBDEV 1500`
- Python 3.10+，安装时勾选 “Add Python to PATH”（需要 `pythonw.exe` 在 PATH 中）
- `pip install -r requirements.txt`（`hidapi`，用于彩虹模式下与 ROG PELTA 耳机同步；没装时彩虹只能驱动显卡本身）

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

奥创的 Rainbow 会把单灯区的 ROG PELTA 耳机设成耳机自己的硬件颜色循环（HID `GET 0x03` 返回 `mode=4/cycle`、基色 `0x696400`、亮度 50；实时色相只在耳机固件内部，系统里读不到）。所以 AuraGpuSync 的彩虹模式做法是**同时驱动耳机和显卡**：

1. 通过 HID 读取 ROG PELTA 的灯光状态（`VID 0B05`，USB `PID 1B82` / 2.4G dongle `PID 1B84`，usage page `0xFF00`）；
2. 把耳机短暂切到 static 模式，和显卡一起按 20Hz 写入同一个色相（`hue = direction * t / period`，周期来自奥创脚本的频率）；
3. 退出或奥创切到其他灯效时，把耳机恢复为原状态 / 交还奥创控制。

运行期间耳机的灯光由本程序驱动（不再是耳机自己的 cycle），但视觉上仍然是彩虹变色，并与显卡逐帧同色。若程序被强杀，原始耳机灯光会存到 `headset_original.json`，下次启动会先恢复；正常退出（Ctrl+C / `--duration`）也会自动恢复。

`config.json`：

```json
{
  "rainbow_hue_offset": 0.0,
  "rainbow_direction": 1,
  "rainbow_fixed_rgb": null
}
```

- `rainbow_hue_offset` / `rainbow_direction`：彩虹色相的偏移和方向（默认 0.0 / 1）；若想整体换个起始色相可调。
- `rainbow_fixed_rgb`：一般保持 `null`；填 `[r,g,b]` 则彩虹模式固定成该颜色（调试用），耳机也会被同步改成该固定色。

改完 `config.json` 后重开同步（先 `停止同步.cmd` 再 `启动同步.cmd`）。可用 `python aura_gpu_sync.py --dump` 看当前目标色，`--rainbow-offset` 可在不改文件的情况下临时试值。

## 文件

| 文件 | 作用 |
|---|---|
| `aura_gpu_sync.py` | 主程序：解析奥创状态、计算目标颜色、20Hz 跟随循环、单实例保护 |
| `nvapi_i2c.py` | NVIDIA NVAPI I2C + 七彩虹 Direct/Off 灯控协议 |
| `pelta_headset.py` | ROG PELTA HID 控制：读灯光状态、接管为 static 同步色、恢复原状态 |
| `requirements.txt` | 需要 `hidapi` 用于彩虹模式耳机同步 |
| `启动同步.cmd` | 手动启动后台进程（需要 `pythonw.exe` 在 PATH） |
| `停止同步.cmd` | 停止后台进程（显卡停在最后一个颜色） |
| `安装开机自启.cmd` / `卸载开机自启.cmd` | 管理登录启动快捷方式 |
| `config.json` | 彩虹模式相位/方向/固定色配置 |
| `README.md` | 本文档 |
| `THIRD_PARTY_NOTICES.md` | 第三方致谢与许可 |

## 安全与恢复

- 不安装驱动、不注册服务、不读改 vBIOS；显卡只发 NVIDIA NVAPI 的 I2C 数据包到灯控芯片。彩虹模式会通过 HID 改写 ROG PELTA 的灯光模式并在退出时恢复（`pip install hidapi`）。
- 停止程序后显卡停在最后一个颜色；想恢复默认灯效，重启电脑或装回七彩虹 iGameCenter 手动选一个灯效。停止脚本强杀进程时耳机可能停在最后的同步色，重开同步或切换奥创灯效即可恢复。
- 不同批次/其他型号的显卡灯控协议可能不同；`nvapi_i2c.py` 目前写死为已测试型号的子系统 ID，不匹配时会直接退出，不写入。
- 逆向协议存在极低概率的灯控风险，请自担风险使用。

## 适配其他显卡

在 `nvapi_i2c.py` 的 `_find_colorful_gpu()` 中，把 `0x2C05`、`0x7377`、`0x1500` 改成目标卡的值；如果目标卡不是同一套 Colorful V1 协议，还需要调整 `colorful_direct_packet()`。没有实机验证的型号请不要直接照搬。

## 许可

本项目采用 **MITNC-1.0（MIT + NO CLAUDE License，`LicenseRef-MITNC-1.0`）**，全文见 [`LICENSE`](LICENSE)。该许可证不是 OSI 认可的开源许可证，也不等同于“仅限非商业使用”的许可证；使用前请阅读原文。

第三方思路、协议研究与校准数据的致谢见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
