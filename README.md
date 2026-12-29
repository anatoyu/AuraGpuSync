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
| 彩虹 | 显卡按实测的 ROG PELTA 硬件颜色循环曲线（周期 20.0s）只读跟随；不写耳机，耳机照常自己变色 |
| 频闪 | 按脚本频率做亮度频闪（近似） |
| 音乐律动 / 屏幕取色 / Smart 等 | 用脚本基色兜底；没有基色时保持上一个颜色 |

显卡灯带是单区，整条只能一个颜色；逐灯珠、多色分区的效果做不了。动画类效果是“着色近似”，不是逐帧同步，速度常数来自其他主板的公开校准数据，换主板可能有偏差。

## 环境要求

- Windows 10/11 x64
- 已安装华硕 Armoury Crate / Aura Sync（`LightingService` 正在运行），并已在奥创里设置过灯效
- NVIDIA 显卡驱动（系统自带 `nvapi64.dll`）；当前版本只匹配七彩虹 RTX 5070 Ti Ultra W OC：`VEN 10DE / DEV 2C05 / SUBVEN 7377 / SUBDEV 1500`
- Python 3.10+，安装时勾选 “Add Python to PATH”（需要 `pythonw.exe` 在 PATH 中）
- 只用 Python 标准库，无需 `pip install`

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

奥创的 Rainbow 会把单灯区的 ROG PELTA 耳机设成耳机自己的硬件颜色循环（HID `GET 0x03` 返回 `mode=4/cycle`、基色 `0x696400`、亮度 50；实时色相只在耳机固件内部，系统里读不到）。之前的 HID 20Hz 接管会让耳机每帧重启灯效而频闪，所以已弃用；现在耳机完全不动，程序只在显卡侧按实测曲线跟随：

`headset_cycle.py` 里的 `HUE_TABLE` 是从一段 31.76s 的耳机实拍视频（Redmi K70 Ultra，30fps）逐帧测出来的：色相随时间按一个 20.0s 的闭合曲线循环（在青蓝/黄色区慢、经过红紫区快），`EPOCH` 对应视频第一帧（2026-12-29 21:48:37.219 +08:00），当时耳机处在原生 color cycle。程序每帧计算 `phase=(now-EPOCH)/20.0 mod 1`，查表得到当前耳机色相，再写同一个色给显卡的单一灯区。耳机保持原生变色、不被写入，所以不会闪。

注意：这个相位是以那次视频为基准的；如果之后重启电脑、重新应用奥创灯效或动过耳机灯光，耳机的硬件循环会从新的时刻开始，需要重新对齐（可以重新拍一小段视频，或微调下面的 `headset_cycle_epoch` / `headset_hue_shift`）。

`config.json`：

```json
{
  "rainbow_source": "headset_cycle",
  "headset_cycle_period": 20.0,
  "headset_hue_shift": 0.0,
  "rainbow_fixed_rgb": null
}
```

- `rainbow_source`：默认 `headset_cycle`（用查表曲线）；改成 `phase` 则回退到旧的正弦相位模型（需同时设 `rainbow_hue_offset` / `rainbow_direction`）。
- `headset_cycle_period`：实测循环周期 20.0s；若发现越跟越偏可微调。
- `headset_hue_shift`：整体色相偏移（度），默认 0；如果实拍对比觉得偏色，可以微调。
- `headset_cycle_epoch`（可选）：覆盖 `headset_cycle.py` 的 `EPOCH`（Unix 秒），用于重新对齐相位。
- `rainbow_fixed_rgb`：一般保持 `null`；填 `[r,g,b]` 则彩虹模式固定成该颜色（调试用）。

改完 `config.json` 后重开同步（先 `停止同步.cmd` 再 `启动同步.cmd`）。可用 `python aura_gpu_sync.py --dump` 看当前目标色，`--rainbow-offset` 可在不改文件的情况下临时试值。

## 文件

| 文件 | 作用 |
|---|---|
| `aura_gpu_sync.py` | 主程序：解析奥创状态、计算目标颜色、20Hz 跟随循环、单实例保护 |
| `nvapi_i2c.py` | NVIDIA NVAPI I2C + 七彩虹 Direct/Off 灯控协议 |
| `headset_cycle.py` | 从实测视频提取的 ROG PELTA 20.0s 硬件颜色循环查表 |
| `启动同步.cmd` | 手动启动后台进程（需要 `pythonw.exe` 在 PATH） |
| `停止同步.cmd` | 停止后台进程（显卡停在最后一个颜色） |
| `安装开机自启.cmd` / `卸载开机自启.cmd` | 管理登录启动快捷方式 |
| `config.json` | 彩虹模式来源/周期/色相偏移/固定色配置 |
| `README.md` | 本文档 |
| `THIRD_PARTY_NOTICES.md` | 第三方致谢与许可 |

## 安全与恢复

- 不安装驱动、不注册服务、不读改 vBIOS；只发 NVIDIA NVAPI 的 I2C 数据包到显卡灯控芯片，不再通过 HID 写耳机。
- 停止程序后显卡停在最后一个颜色；想恢复默认灯效，重启电脑或装回七彩虹 iGameCenter 手动选一个灯效。
- 不同批次/其他型号的显卡灯控协议可能不同；`nvapi_i2c.py` 目前写死为已测试型号的子系统 ID，不匹配时会直接退出，不写入。
- 逆向协议存在极低概率的灯控风险，请自担风险使用。

## 适配其他显卡

在 `nvapi_i2c.py` 的 `_find_colorful_gpu()` 中，把 `0x2C05`、`0x7377`、`0x1500` 改成目标卡的值；如果目标卡不是同一套 Colorful V1 协议，还需要调整 `colorful_direct_packet()`。没有实机验证的型号请不要直接照搬。

## 许可

本项目采用 **MITNC-1.0（MIT + NO CLAUDE License，`LicenseRef-MITNC-1.0`）**，全文见 [`LICENSE`](LICENSE)。该许可证不是 OSI 认可的开源许可证，也不等同于“仅限非商业使用”的许可证；使用前请阅读原文。

第三方思路、协议研究与校准数据的致谢见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
