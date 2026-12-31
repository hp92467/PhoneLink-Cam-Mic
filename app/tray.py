"""Windows system tray controller for PhoneLink Cam & Mic."""

from __future__ import annotations

import threading
import webbrowser
from typing import Any, Callable

from PIL import Image, ImageDraw

try:
    import pystray  # type: ignore

    HAS_PYSTRAY = True
except Exception:
    pystray = None
    HAS_PYSTRAY = False


def _render_tray_icon(status_color: tuple[int, int, int]) -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Rounded blue camera badge
    draw.rounded_rectangle([4, 4, size - 4, size - 4], radius=16, fill=(37, 99, 235, 255))
    # Camera body
    draw.rounded_rectangle([14, 21, 41, 43], radius=6, fill=(255, 255, 255, 255))
    # Camera lens triangle
    draw.polygon([(41, 28), (52, 22), (52, 42), (41, 36)], fill=(255, 255, 255, 255))
    # Inner lens dot
    draw.ellipse([23, 27, 33, 37], fill=(37, 99, 235, 255))
    # Live status dot (bottom-right)
    draw.ellipse([42, 42, 61, 61], fill=(15, 23, 42, 255))
    draw.ellipse([45, 45, 58, 58], fill=status_color + (255,))
    return img


class SystemTrayController:
    def __init__(
        self,
        dashboard_url: str,
        get_state_fn: Callable[[], dict[str, Any]],
        on_action_fn: Callable[[str, Any], None],
        on_quit_fn: Callable[[], None],
    ) -> None:
        self.dashboard_url = dashboard_url
        self.get_state_fn = get_state_fn
        self.on_action_fn = on_action_fn
        self.on_quit_fn = on_quit_fn
        self._icon: Any = None
        self._thread: threading.Thread | None = None
        self._last_mode = ""

    def _build_menu(self) -> Any:
        Item = pystray.MenuItem
        return pystray.Menu(
            Item(lambda _i: self._status_label(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            Item("打开控制台", lambda _i, _it: webbrowser.open(self.dashboard_url), default=True),
            Item("浏览器直测摄像头", lambda _i, _it: webbrowser.open(f"{self.dashboard_url}/static/camtest.html")),
            pystray.Menu.SEPARATOR,
            Item(
                "美颜滤镜",
                lambda _i, _it: self.on_action_fn("toggle_beauty", None),
                checked=lambda _i: bool(self.get_state_fn().get("effects", {}).get("beauty", {}).get("enabled")),
            ),
            Item(
                "背景虚化",
                lambda _i, _it: self.on_action_fn("toggle_bg_blur", None),
                checked=lambda _i: self.get_state_fn().get("effects", {}).get("background", {}).get("mode") == "blur",
            ),
            Item(
                "虚拟摄像头 30 fps",
                lambda _i, _it: self.on_action_fn("set_vcam_fps", 30),
                checked=lambda _i: int(self.get_state_fn().get("vcam", {}).get("fps", 30)) == 30,
                radio=True,
            ),
            Item(
                "虚拟摄像头 60 fps",
                lambda _i, _it: self.on_action_fn("set_vcam_fps", 60),
                checked=lambda _i: int(self.get_state_fn().get("vcam", {}).get("fps", 30)) == 60,
                radio=True,
            ),
            Item(
                "持续彩条测试",
                lambda _i, _it: self.on_action_fn("toggle_test_pattern", None),
                checked=lambda _i: bool(self.get_state_fn().get("vcam", {}).get("test_pattern_active")),
            ),
            pystray.Menu.SEPARATOR,
            Item("启用 USB 有线隧道 (ADB)", lambda _i, _it: self.on_action_fn("usb_enable", None)),
            pystray.Menu.SEPARATOR,
            Item("退出 PhoneLink", lambda _i, _it: self._quit()),
        )

    def _status_label(self) -> str:
        s = self.get_state_fn()
        ph = s.get("phone", {})
        if ph.get("connected"):
            fps = ph.get("recv_fps", 0)
            rtt = ph.get("rtt_ms")
            rtt_s = f" · {round(rtt)}ms" if rtt is not None else ""
            return f"已连接: {ph.get('device_name') or '手机'} ({fps}fps{rtt_s})"
        return "等待手机连接..."

    def update_visual(self) -> None:
        if self._icon is None:
            return
        s = self.get_state_fn()
        ph = s.get("phone", {})
        if ph.get("connected") and ph.get("video_active"):
            mode = "live"
            color = (34, 197, 94)  # emerald
        elif ph.get("connected"):
            mode = "paused"
            color = (245, 158, 11)  # amber
        else:
            mode = "idle"
            color = (148, 163, 184)  # slate
        try:
            self._icon.title = f"PhoneLink - {self._status_label()}"
            if mode != self._last_mode:
                self._last_mode = mode
                self._icon.icon = _render_tray_icon(color)
        except Exception:
            pass

    def _quit(self) -> None:
        try:
            if self._icon is not None:
                self._icon.stop()
        except Exception:
            pass
        self.on_quit_fn()

    def start(self) -> bool:
        if not HAS_PYSTRAY:
            return False
        self._icon = pystray.Icon(
            "PhoneLink",
            _render_tray_icon((148, 163, 184)),
            "PhoneLink - 正在启动...",
            self._build_menu(),
        )
        self._thread = threading.Thread(target=self._icon.run, name="PhoneLinkTray", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
