# PhoneLink Cam & Mic

**把手机变成 Windows 电脑的原生摄像头与麦克风** — 无需在手机上安装任何 App，浏览器扫码或插 USB 数据线即可用，支持 **QQ / 微信 / 飞书会议 / 腾讯会议 / Zoom / OBS** 直接选用。

> Turn any smartphone (Android / iPhone) into a native Windows webcam & microphone via Wi-Fi or USB cable — zero mobile app required, with real-time beauty filter, AI virtual background, system tray, and up to 2K / 120fps streaming.

![许可证](https://img.shields.io/badge/License-MIT-blue.svg)
![平台](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)

---

## 🎯 本软件的用途与适用场景

很多台式机电脑没有摄像头或麦克风，或者笔记本自带镜头画质太糊、收音差。**PhoneLink Cam & Mic** 直接调用你手边手机的高清摄像头与麦克风，将其桥接为 Windows **系统原生输入设备**，非常适合：

- **日常语音 / 视频通话**：在 QQ、微信、Discord 等软件中直接接打电话、视频聊天。
- **线上会议与远程办公**：在飞书会议、腾讯会议、Zoom、Teams 中使用手机高清画面 + 美颜 / AI 背景虚化。
- **线上网课 / 面试 / 直播**：搭配 `OBS Studio` 使用 `OBS Virtual Camera` 或本地 `MJPEG` 直连流，省去额外购买外接摄像头和麦克风。
- **旧手机废物利用**：让闲置的安卓或 iPhone 变身电脑专用高清摄像头与桌面麦克风（支持黑屏省电常亮）。

---

## 🖼️ 界面预览（试用图）

### 1. 电脑端控制台（连接与 USB 有线模式）
扫码配对、局域网/USB 网卡智能优选、原生摄像头与麦克风就绪检测、1080p60 / 2K 一键模式。
![电脑控制台主界面](docs/images/pc-dashboard.png)

### 2. 美颜滤镜与 AI 虚拟背景
内置皮肤遮罩美颜（磨皮 / 美白 / 红润 / 亮度 / 对比度 / 锐化）及轻量化 **ONNX MediaPipe Selfie Segmentation** 人像抠像，实时同步到 QQ / 微信 / 飞书画面。
![美颜滤镜与虚拟背景面板](docs/images/pc-effects.png)

### 3. 系统原生虚拟设备与回环自检
支持 `OBS Virtual Camera`（最高 2K / 120fps、竖屏 9:16）与 `VB-Cable` 真实音频回环自检（自动检测默认设备冲突）。
![虚拟设备与音频回环面板](docs/images/pc-devices.png)

### 4. 手机采集端（免装 App，扫码即开）
支持 Android Chrome / 国产浏览器 / iOS Safari，提供 480p / 720p / 1080p / 2K 画质预设、补光灯、变焦、屏幕常亮及 OLED 黑屏省电模式。
<p align="center">
  <img src="docs/images/phone-ui.png" alt="手机采集端界面" width="320" />
</p>

---

## ✨ 核心特性

- **手机免装 App**：扫码即开 HTTPS 网页端，自动生成本地 Root CA + 自签名 SAN 证书，支持 **6 位数字 PIN** 配对保护。
- **真正的系统原生输入**：
  - **摄像头**：通过 `pyvirtualcam` 推送至 **`OBS Virtual Camera`**（64 位 / 32 位通用），支持横竖屏（含 `720×1280`、`1080×1920`、`1440×2560`）。
  - **麦克风**：独立 `/ws/phone/audio` 低延迟 WebSocket 音频通道（48kHz Int16 PCM + 自适应抖动缓冲 + 噪声门限 + 增益），路由至 **`VB-Audio Virtual Cable`** 实现系统级真回环（`CABLE Input` → `CABLE Output`）。
- **高清晰度与高帧率上限**：
  - 分辨率最高支持 **`2K (2560×1440)`**，帧率最高支持 **`120 fps`**（`15 / 24 / 30 / 60 / 90 / 120 fps`），JPEG 画质最高 **`98%`**。
  - `TCP_NODELAY`、1MB 收发缓冲、异步非阻塞预览扇出、`vack` 即刻驱动与智能自适应画质（Wi-Fi 6 / USB 下自动上探 88%，拥堵时平滑回落）。
  - `INTER_AREA` 锐利缩图 + `INTER_CUBIC` 放图 + 电脑端实时截图 / WebM 录屏 / MJPEG 流（`http://127.0.0.1:18080/video.mjpg`）。
- **美颜滤镜 & AI 虚拟背景**：
  - 仅 **`451 KB`** 的 ONNX 人像分割模型，CPU 即可流畅运行（纯 AI 背景虚化在 720p 下约 **`7 ms/帧`**）。
  - 支持背景虚化、纯色（含绿幕）、3 张内置程序化工作室背景、以及自定义上传图片。
- **USB 有线低延迟模式**：
  - **安卓**：自动检测 `adb.exe`，一键开启 `adb reverse` 极速隧道（约 **2–5 ms** 延迟，边充边用，无 Wi-Fi 干扰）。
  - **iPhone / 通用**：支持 USB 网络共享（RNDIS / Apple Mobile Device Ethernet）并自动置顶 USB 网卡。
- **Windows 系统托盘图标**：
  - 右键托盘可快速切换美颜、背景虚化、30/60fps、持续彩条测试、USB 模式、打开控制台或退出。
  - 支持 **`start_tray.bat`** 无黑框后台静默运行。
- **实用诊断工具**：
  - 真实音频回环自检（自动识别 `CABLE Input/Output` 与无回环的第三方虚拟声卡）+ 默认扬声器被劫持警告。
  - 持续动态彩条测试与独立浏览器直测页（`http://127.0.0.1:18080/static/camtest.html`）。
  - Hyper-V 保留端口自动回退（默认 `18080` / `18443`，避开被占用的 `8080`）。

---

## 🏗️ 工作原理

```mermaid
flowchart LR
    Phone["手机浏览器 / USB 有线"] -->|"WSS 视频帧 (JPEG)"| Server["PhoneLink 后端 (Python aiohttp)"]
    Phone -->|"独立 WSS 音频 (48kHz PCM)"| Server
    Server --> FX["美颜 & ONNX AI 虚拟背景"]
    FX --> VCam["OBS Virtual Camera"]
    Server --> VAudio["VB-Cable (CABLE Input -> CABLE Output)"]
    VCam --> Apps["QQ / 微信 / 飞书会议 / 腾讯会议 / Zoom / OBS"]
    VAudio --> Apps
    Server --> UI["电脑控制台 + 系统托盘 + MJPEG 流"]
```

---

## 🚀 快速开始（Windows 10 / 11）

### 前置依赖
1. **Python 3.10+**（安装时勾选 `Add Python to PATH`）。
2. **虚拟摄像头驱动**：安装官方 [OBS Studio](https://obsproject.com/)（会自动注册 **`OBS Virtual Camera`**，无需打开 OBS 主程序）。
3. **虚拟麦克风驱动（可选但推荐）**：从官网 [VB-Audio Virtual Cable](https://vb-audio.com/Cable/) 获取 **`VBCABLE_Driver_Pack*.zip`**。

### 安装与启动
```bat
git clone https://github.com/hp92467/PhoneLink-Cam-Mic.git
cd PhoneLink-Cam-Mic
```

1. **一键初始化环境**：双击运行 [`setup.bat`](./setup.bat)（自动创建 `.venv`、安装 `requirements.txt` 依赖，并下载约 451 KB 的 AI 抠像模型）。
2. **安装虚拟麦克风驱动（如要让 QQ/微信/飞书使用手机麦克风）**：
   - 双击 [`install_vbcable.bat`](./install_vbcable.bat)（自动下载或自动扫描 `Downloads\`、`drivers\vbcable\` 里的官方 zip，**强制校验 Authenticode 数字签名 Valid** 后拉起安装）。
   - 点击 **`Install Driver`**，完成后**重启电脑一次**。
3. **启动应用**：
   - [`start_tray.bat`](./start_tray.bat)：**无黑框后台托盘运行**（推荐日常使用，日志写入 `data/phonelink.log`）。
   - [`start.bat`](./start.bat)：带实时日志窗口 + 系统托盘运行（推荐首次调试使用）。
4. **连接手机**：
   - **Wi-Fi 模式**：确保手机与电脑同一 Wi-Fi，扫码控制台右侧二维码（首次自签名 HTTPS 提示点「高级 → 继续前往」；iOS Safari 点「显示详细信息 → 访问此网站」）。
   - **USB 有线模式（推荐更稳更快）**：安卓插线并开启「USB 调试」后，在控制台「连接 → USB 有线低延迟模式」点击 **「开启安卓 USB 隧道」**；iPhone 插线开启「个人热点 / USB 网络共享」并选择 USB 网卡。

---

## 🎥 在 QQ / 微信 / 飞书会议 / 腾讯会议 中使用

1. **检查 Windows 默认声音设备（安装 VB-Cable 后必看！）**：
   - 点击控制台顶部 **「经典声音面板」**（`mmsys.cpl`）：
     - **「播放」选项卡**：确保默认设备是你的**真实扬声器/耳机**（例如 `扬声器 (Realtek(R) Audio)`），**不要**留在 `CABLE Input`，否则会听不到对方声音。
     - **「录制」选项卡**：将 **`CABLE Output (VB-Audio Virtual Cable)`** 设为默认设备（或在各软件内单独选用）。
2. **在目标软件中选择设备**：
   - **摄像头**：**`OBS Virtual Camera`**
   - **麦克风**：**`CABLE Output (VB-Audio Virtual Cable)`**
   - **扬声器**：你的物理音箱或耳机

> **提示**：关闭浏览器控制台网页**不会**中断推流，只需让 PhoneLink 留在系统托盘即可持续为其他软件提供摄像头和麦克风。

---

## 🔧 常见问题排查

- **手机打不开扫码页面？**
  - 检查控制台「选择电脑局域网地址」是否选成了代理/TUN（如 `198.18.x.x`）或 VMware 虚拟网卡，务必选 `WLAN / 以太网`（如 `192.168.x.x`）。
  - 首次弹出 Windows 防火墙提示请允许「专用网络」；也可右键以管理员身份运行 [`setup_firewall.bat`](./setup_firewall.bat) 放行 TCP `18443, 28443, 38443, 8443`。
- **QQ 选了 `OBS Virtual Camera` 但黑屏？**
  - 先点控制台「**持续彩条测试**」并打开「**浏览器直测**」（`http://127.0.0.1:18080/static/camtest.html`）确认驱动正常。
  - 若浏览器有彩条但 QQ 黑屏，请先将 **QQ 升级到最新版本**（实测旧版 `9.9.28` 存在兼容性黑屏问题，升级重启后正常），并尽量使用 `30 fps` / `60 fps`。
  - 如电脑还装了其他虚拟摄像头（如直播伴侣 `WebcastMate VirtualCamera`），请在软件中确认勾选的是 **`OBS Virtual Camera`**。
- **对方听不到声音？**
  - 点击控制台「**检测真实回环**」，确认显示绿灯及正值 dB（如 `-10 dB` 左右）。
  - 部分软件自带的虚拟音频设备（如某些语音工具的虚拟麦克风）没有系统级回环，必须安装 **VB-Audio Virtual Cable** 并选用 `CABLE Input` → `CABLE Output`。
- **`vb-audio.com` 打不开或超时？**
  - 若使用了代理，请切换节点或直连后再运行 `install_vbcable.bat`；也可以用手机流量下载官方 `VBCABLE_Driver_Pack*.zip` 传到电脑 `Downloads\` 目录后双击 `install_vbcable.bat` 自动识别校验并安装。
- **Wi-Fi 下 1080p/2K 帧率偏低？**
  - 开启手机端「**自动画质**」（默认已开），或改用 **USB 有线低延迟模式**。高帧率（`90 / 120 fps`）建议搭配 USB 或 Wi-Fi 6。

---

## 🔒 隐私与安全

- **100% 本地局域网 / USB 传输**，不经过任何第三方云服务器，不收集任何数据。
- 每次运行自动在本地生成自签名 TLS 证书与随机 6 位配对码（`data/certs/` 已被 `.gitignore` 忽略，**仓库不包含任何私钥或个人配置**）。
- 本仓库不包含第三方闭源驱动程序（VB-Cable 请通过官方渠道获取，`install_vbcable.bat` 会校验其微软/官方 Authenticode 数字签名）。

---

## 📂 目录结构

```text
PhoneLink-Cam-Mic/
├── app/
│   ├── server.py           # aiohttp 双端服务（HTTP 控制台 + HTTPS/WSS 手机端 + 独立音频通道）
│   ├── virtual_devices.py  # OBS Virtual Camera 推送 + VB-Cable 音频回环与抖动缓冲
│   ├── video_effects.py    # 美颜滤镜 + ONNX Selfie Segmentation AI 虚拟背景
│   ├── usb_mode.py         # 安卓 ADB reverse 隧道与 USB 网卡探测
│   ├── tray.py             # Windows 系统托盘图标与快捷菜单
│   ├── certs.py            # 本地 Root CA 与 SAN 叶子证书自动生成
│   └── net_utils.py        # 智能局域网/USB 网卡识别排序
├── static/
│   ├── pc/                 # 电脑端控制台 UI + camtest.html 浏览器直测页
│   └── phone/              # 手机端免装 App 采集界面
├── docs/images/            # README 试用截图
├── main.py                 # 程序入口
├── download_model.py       # 轻量化 AI 抠像模型下载脚本
├── setup.bat               # 一键创建环境与安装依赖
├── start.bat               # 带日志窗口 + 托盘启动
├── start_tray.bat          # 无黑框后台托盘启动
├── install_vbcable.bat     # 官方 VB-Cable 校验安装引导
├── setup_firewall.bat      # 防火墙端口放行脚本
└── requirements.txt        # Python 依赖清单
```

---

## 🙏 致谢与许可证

- 基于 [aiohttp](https://github.com/aio-libs/aiohttp)、[pyvirtualcam](https://github.com/letmaik/pyvirtualcam)、[python-sounddevice](https://github.com/spatialaudio/python-sounddevice)、[OpenCV](https://opencv.org/)、[ONNX Runtime](https://onnxruntime.ai/)、[pystray](https://github.com/moses-palmer/pystray)、[MediaPipe Selfie Segmentation](https://huggingface.co/onnx-community/mediapipe_selfie_segmentation) 构建。
- 本项目采用 **[MIT License](./LICENSE)** 开源，欢迎 Star、提 Issue 或 PR！
