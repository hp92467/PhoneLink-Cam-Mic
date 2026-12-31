"""USB wired ultra-low-latency helper (Android ADB reverse + iPhone/Android USB tethering)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


def find_adb_path(base_dir: Path | None = None) -> str | None:
    """Locate adb.exe from PATH or common Android SDK locations."""
    in_path = shutil.which("adb")
    if in_path:
        return in_path
    candidates: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(Path(local_app) / "Android" / "Sdk" / "platform-tools" / "adb.exe")
    user_prof = os.environ.get("USERPROFILE")
    if user_prof:
        candidates.append(Path(user_prof) / "AppData" / "Local" / "Android" / "Sdk" / "platform-tools" / "adb.exe")
    candidates.extend(
        [
            Path(r"C:\platform-tools\adb.exe"),
            Path(r"D:\software\platform-tools\adb.exe"),
        ]
    )
    if base_dir is not None:
        candidates.append(base_dir / "tools" / "platform-tools" / "adb.exe")
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _run_adb(adb_path: str, args: list[str], timeout: float = 6.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            [adb_path] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
        return proc.returncode, out.strip()
    except Exception as exc:
        return -1, str(exc)


class UsbModeManager:
    def __init__(self, base_dir: Path, https_port: int) -> None:
        self.base_dir = base_dir
        self.https_port = https_port
        self.adb_path = find_adb_path(base_dir)
        self.last_error = ""

    def list_devices(self) -> list[dict[str, str]]:
        if not self.adb_path:
            return []
        rc, out = _run_adb(self.adb_path, ["devices", "-l"], timeout=5.0)
        if rc != 0:
            self.last_error = out
            return []
        devices: list[dict[str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line or line.startswith("List of devices") or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            model = ""
            for token in parts[2:]:
                if token.startswith("model:"):
                    model = token.split(":", 1)[1].replace("_", " ")
                    break
            devices.append({"serial": serial, "state": state, "model": model or serial})
        return devices

    def active_reverses(self) -> list[str]:
        if not self.adb_path:
            return []
        rc, out = _run_adb(self.adb_path, ["reverse", "--list"], timeout=4.0)
        if rc != 0:
            return []
        return [line.strip() for line in out.splitlines() if line.strip()]

    def enable_reverse(self, port: int | None = None, pin: str = "") -> tuple[bool, str, str]:
        p = int(port or self.https_port)
        if not self.adb_path:
            return False, "未找到 adb.exe（可安装 Android Platform-Tools）。iPhone / 安卓也可以直接用「USB 网络共享」实现有线低延迟！", ""
        devices = self.list_devices()
        online = [d for d in devices if d["state"] == "device"]
        if not online:
            if any(d["state"] == "unauthorized" for d in devices):
                return False, "手机已连接 USB，但尚未授权调试。请在手机弹窗中勾选「一律允许」并点击确定。", ""
            return False, "未检测到已开启「USB 调试」的安卓手机。请插好数据线并在开发者选项中开启 USB 调试（iPhone 请开启 USB 个人热点）。", ""
        rc, out = _run_adb(self.adb_path, ["reverse", f"tcp:{p}", f"tcp:{p}"], timeout=6.0)
        if rc != 0:
            return False, f"adb reverse 失败：{out}", ""
        usb_url = f"https://127.0.0.1:{p}/phone" + (f"?pin={pin}" if pin else "")
        return True, f"USB 有线隧道已建立（tcp:{p}）！手机端可直接打开 {usb_url}", usb_url

    def disable_reverse(self, port: int | None = None) -> tuple[bool, str]:
        p = int(port or self.https_port)
        if not self.adb_path:
            return False, "未找到 adb.exe"
        rc, out = _run_adb(self.adb_path, ["reverse", "--remove", f"tcp:{p}"], timeout=5.0)
        if rc != 0:
            return False, f"移除 USB 隧道失败：{out}"
        return True, f"已关闭 USB 有线隧道（tcp:{p}）"

    def open_on_phone(self, url: str) -> tuple[bool, str]:
        if not self.adb_path:
            return False, "未找到 adb.exe"
        rc, out = _run_adb(
            self.adb_path,
            ["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url],
            timeout=6.0,
        )
        if rc != 0:
            return False, f"无法在手机上拉起浏览器：{out}"
        return True, "已在手机浏览器中打开有线连接页面"

    def status(self, interfaces: list[dict[str, Any]] | None = None, pin: str = "") -> dict[str, Any]:
        self.adb_path = find_adb_path(self.base_dir)
        devices = self.list_devices() if self.adb_path else []
        reverses = self.active_reverses() if any(d["state"] == "device" for d in devices) else []
        target_token = f"tcp:{self.https_port}"
        reverse_active = any(target_token in line for line in reverses)
        usb_ifaces = [i for i in (interfaces or []) if i.get("kind") == "usb"]
        usb_url = f"https://127.0.0.1:{self.https_port}/phone" + (f"?pin={pin}" if pin else "")
        return {
            "adb_found": bool(self.adb_path),
            "adb_path": self.adb_path or "",
            "devices": devices,
            "reverse_active": reverse_active,
            "usb_url": usb_url,
            "usb_interfaces": usb_ifaces,
            "reverses": reverses,
        }
