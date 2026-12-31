"""Dual aiohttp server: PC dashboard (HTTP localhost) and Phone sender (HTTPS/WSS LAN)."""

from __future__ import annotations

import asyncio
import datetime
import io
import json
import os
import secrets
import socket
import struct
import subprocess
import time
import webbrowser
from collections import deque
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from .certs import create_server_ssl_context, ensure_tls_certificates
from .net_utils import discover_lan_interfaces, get_preferred_ip
from .tray import HAS_PYSTRAY
from .usb_mode import UsbModeManager
from .video_effects import VideoEffectsProcessor
from .virtual_devices import (
    HAS_CV2,
    HAS_PYVIRTUALCAM,
    HAS_SOUNDDEVICE,
    VirtualAudioManager,
    VirtualCameraManager,
    detect_obs_arch_status,
    get_system_default_audio,
    list_audio_output_devices,
    verify_virtual_loopback,
)

try:
    import qrcode  # type: ignore
    import qrcode.image.svg  # type: ignore

    HAS_QRCODE = True
except Exception:
    qrcode = None
    HAS_QRCODE = False


HEADER_STRUCT = struct.Struct("<BBHd")
PKT_VIDEO = 0x01
PKT_AUDIO = 0x02


def _make_pin() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class _RollingRate:
    def __init__(self, window_sec: float = 2.0) -> None:
        self.window_sec = window_sec
        self._events: deque[tuple[float, int]] = deque()

    def add(self, size_bytes: int = 1) -> None:
        now = time.monotonic()
        self._events.append((now, size_bytes))
        self._prune(now)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_sec
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()

    def rate_count(self) -> float:
        now = time.monotonic()
        self._prune(now)
        if not self._events:
            return 0.0
        span = max(0.35, min(self.window_sec, now - self._events[0][0] + 0.05))
        return round(len(self._events) / span, 1)

    def rate_kbps(self) -> float:
        now = time.monotonic()
        self._prune(now)
        if not self._events:
            return 0.0
        total_bytes = sum(b for _, b in self._events)
        span = max(0.35, min(self.window_sec, now - self._events[0][0] + 0.05))
        return round((total_bytes * 8.0 / 1000.0) / span, 0)


class PhoneLinkServer:
    def __init__(
        self,
        base_dir: Path,
        http_port: int = 8080,
        https_port: int = 8443,
        bind_dashboard_host: str = "127.0.0.1",
        auto_start_devices: bool = True,
    ) -> None:
        self.base_dir = base_dir
        self.static_pc = base_dir / "static" / "pc"
        self.static_phone = base_dir / "static" / "phone"
        self.data_dir = base_dir / "data"
        self.cert_dir = self.data_dir / "certs"
        self.snapshot_dir = self.data_dir / "snapshots"
        self.config_path = self.data_dir / "config.json"

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

        self.http_port = http_port
        self.https_port = https_port
        self.bind_dashboard_host = bind_dashboard_host
        self.auto_start_devices = auto_start_devices

        self.interfaces = discover_lan_interfaces()
        self.selected_ip = get_preferred_ip(self.interfaces)
        self.pin = _make_pin()
        self.cert_paths: dict[str, Path] = {}

        self.effects = VideoEffectsProcessor(self.data_dir)
        self.vcam = VirtualCameraManager(effects=self.effects)
        self.vaudio = VirtualAudioManager()
        self.usb = UsbModeManager(self.base_dir, self.https_port)
        self.preview_processed = True

        # Phone & Viewer WS state
        self._phone_ws: web.WebSocketResponse | None = None
        self._phone_audio_ws: web.WebSocketResponse | None = None
        self._phone_meta: dict[str, Any] = {}
        self._phone_device_name = ""
        self._phone_connected_at: float | None = None
        self._phone_session_id = ""
        self._phone_remote_ip = ""
        self._phone_last_audio_ts = 0.0
        self._phone_last_video_ts = 0.0

        self._viewer_sockets: set[web.WebSocketResponse] = set()
        self._viewer_frame_queues: dict[web.WebSocketResponse, asyncio.Queue[bytes]] = {}
        self._mjpeg_queues: set[asyncio.Queue[bytes]] = set()
        self._latest_raw_jpeg: bytes | None = None
        self._latest_video_dims: tuple[int, int] = (0, 0)

        self._video_fps = _RollingRate(2.0)
        self._video_kbps = _RollingRate(2.0)
        self._audio_kbps = _RollingRate(2.0)

        self._logs: deque[dict[str, str]] = deque(maxlen=80)
        self._state_task: asyncio.Task[None] | None = None
        self._runners: list[web.AppRunner] = []

        self.config: dict[str, Any] = self._load_config()
        self._apply_config()

    # ------------------------------------------------------------------
    # Config & Logging
    # ------------------------------------------------------------------

    def _default_config(self) -> dict[str, Any]:
        return {
            "vcam_width": 1280,
            "vcam_height": 720,
            "vcam_fps": 30,
            "vcam_backend": "obs",
            "transform": {"rotation": 0, "mirror": False, "flip_v": False, "fit_mode": "contain"},
            "audio_gain": 1.0,
            "monitor_gain": 0.65,
            "audio_jitter_ms": 60,
            "audio_noise_gate_db": -60.0,
            "preferred_virtual_audio_name": "",
            "preferred_monitor_audio_name": "",
            "beauty": {"enabled": False, "preset": "off", "smooth": 38, "whiten": 18, "rosy": 14, "brightness": 0, "contrast": 0, "sharpen": 20},
            "background": {"mode": "none", "blur_strength": 31, "color_hex": "#16324f", "preset_id": "studio_dark", "custom_file": "", "edge_smooth": 7},
        }

    def _load_config(self) -> dict[str, Any]:
        cfg = self._default_config()
        if self.config_path.exists():
            try:
                loaded = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg

    def _save_config(self) -> None:
        try:
            self.config_path.write_text(
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _apply_config(self) -> None:
        tf = self.config.get("transform") or {}
        self.vcam.transform.rotation = int(tf.get("rotation", 0))
        self.vcam.transform.mirror = bool(tf.get("mirror", False))
        self.vcam.transform.flip_v = bool(tf.get("flip_v", False))
        self.vcam.transform.fit_mode = str(tf.get("fit_mode", "contain"))
        self.vcam.transform.normalize()

        self.vcam.width = int(self.config.get("vcam_width", 1280))
        self.vcam.height = int(self.config.get("vcam_height", 720))
        self.vcam.fps = int(self.config.get("vcam_fps", 30))
        self.vcam.backend = str(self.config.get("vcam_backend", "obs"))

        self.vaudio.gain = float(self.config.get("audio_gain", 1.0))
        self.vaudio.monitor_gain = float(self.config.get("monitor_gain", 0.65))
        self.vaudio.noise_gate_db = float(self.config.get("audio_noise_gate_db", -60.0))
        self.vaudio.set_jitter_ms(int(self.config.get("audio_jitter_ms", 80)))
        if isinstance(self.config.get("beauty"), dict):
            self.effects.apply_beauty_patch(self.config["beauty"])
        if isinstance(self.config.get("background"), dict):
            self.effects.apply_background_patch(self.config["background"])
        self._refresh_url_hint()

    def _log(self, level: str, message: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self._logs.append({"time": ts, "level": level, "msg": message})
        print(f"[{ts}] [{level.upper()}] {message}", flush=True)

    def _tune_ws_socket(self, request: web.Request) -> None:
        """Enable TCP_NODELAY and generous socket buffers for ultra-low-latency high-FPS streaming."""
        transport = request.transport
        if transport is None:
            return
        sock = transport.get_extra_info("socket")
        if sock is None:
            return
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024 * 1024)
        except OSError:
            pass

    def _refresh_url_hint(self) -> None:
        self.vcam.phone_url_hint = f"https://{self.selected_ip}:{self.https_port}/phone"

    def phone_url(self, include_pin: bool = True) -> str:
        base = f"https://{self.selected_ip}:{self.https_port}/phone"
        return f"{base}?pin={self.pin}" if include_pin else base

    def mjpeg_url(self) -> str:
        return f"http://127.0.0.1:{self.http_port}/video.mjpg"

    # ------------------------------------------------------------------
    # State Snapshot
    # ------------------------------------------------------------------

    def build_state(self) -> dict[str, Any]:
        phone_connected = self._phone_ws is not None and not self._phone_ws.closed
        audio_ws_connected = self._phone_audio_ws is not None and not self._phone_audio_ws.closed
        uptime_s = (
            int(time.monotonic() - self._phone_connected_at)
            if (phone_connected and self._phone_connected_at is not None)
            else 0
        )
        vcam_st = self.vcam.status()
        vaudio_st = self.vaudio.status()
        outputs = vaudio_st.get("output_devices", [])
        inputs = vaudio_st.get("virtual_input_devices", [])
        has_vb_cable_in = any(d.get("is_vb_cable") for d in inputs)
        has_vb_cable_out = any(d.get("is_vb_cable") for d in outputs)
        has_voicemeeter = any(d.get("is_voicemeeter") for d in outputs)
        selected_out = next((d for d in outputs if d.get("index") == vaudio_st.get("virtual_device_index")), None)
        selected_is_netease = bool(selected_out and selected_out.get("is_netease"))
        loopback_res = vaudio_st.get("last_loopback_result")
        loopback_ok = bool(loopback_res and loopback_res.get("ok"))
        obs_arch = vcam_st.get("obs_arch", {})
        res_w, res_h = self._latest_video_dims if phone_connected else (0, 0)
        v_kbps = self._video_kbps.rate_kbps() if phone_connected else 0.0
        sys_defaults = get_system_default_audio()
        def_in = sys_defaults.get("input", "")
        def_out = sys_defaults.get("output", "")
        def_speaker_is_cable = "cable input" in def_out.lower() or "cable in 16ch" in def_out.lower()
        def_mic_is_cable = "cable output" in def_in.lower()
        def_mic_is_netease = "网易虚拟音频设备" in def_in.lower()

        return {
            "network": {
                "selected_ip": self.selected_ip,
                "interfaces": [i.to_dict() for i in self.interfaces],
                "http_port": self.http_port,
                "https_port": self.https_port,
                "phone_url": self.phone_url(include_pin=True),
                "phone_url_no_pin": self.phone_url(include_pin=False),
                "mjpeg_url": self.mjpeg_url(),
                "pin": self.pin,
            },
            "phone": {
                "connected": phone_connected,
                "audio_ws_connected": audio_ws_connected,
                "device_name": self._phone_device_name,
                "remote_ip": self._phone_remote_ip,
                "uptime_sec": uptime_s,
                "video_active": bool(self._phone_meta.get("videoActive", False)) if phone_connected else False,
                "audio_active": bool(self._phone_meta.get("audioActive", False)) if phone_connected else False,
                "rtt_ms": self._phone_meta.get("rttMs", None) if phone_connected else None,
                "send_fps": self._phone_meta.get("fps", 0) if phone_connected else 0,
                "recv_fps": self._video_fps.rate_count() if phone_connected else 0.0,
                "video_kbps": v_kbps,
                "audio_kbps": self._audio_kbps.rate_kbps() if phone_connected else 0.0,
                "resolution": [res_w, res_h],
                "is_portrait": bool(res_h > res_w and res_w > 0),
                "high_bitrate_warning": bool(v_kbps > 55000 and (self._phone_meta.get("rttMs") or 0) > 75),
                "cameras": self._phone_meta.get("cameras", []) if phone_connected else [],
                "capabilities": self._phone_meta.get("capabilities", {}) if phone_connected else {},
                "settings": self._phone_meta.get("settings", {}) if phone_connected else {},
            },
            "native": {
                "video_ready": bool(vcam_st.get("running") and obs_arch.get("x64_registered")),
                "video_32bit_ready": bool(obs_arch.get("x86_registered")),
                "video_device_name": vcam_st.get("device_name") or "OBS Virtual Camera",
                "has_vb_cable": bool(has_vb_cable_in and has_vb_cable_out),
                "has_voicemeeter": has_voicemeeter,
                "selected_is_netease": selected_is_netease,
                "loopback_verified_ok": loopback_ok,
                "audio_ready": bool(vaudio_st.get("virtual_running") and (loopback_ok or (selected_out and selected_out.get("is_vb_cable") and not loopback_res))),
                "recommended_mic_name": (
                    next((d["name"] for d in inputs if d.get("is_vb_cable")), "")
                    or next((d["name"] for d in inputs if d.get("is_voicemeeter")), "")
                    or (inputs[0]["name"] if inputs else "")
                ),
                "default_mic_name": def_in,
                "default_speaker_name": def_out,
                "default_speaker_is_cable": def_speaker_is_cable,
                "default_mic_is_cable": def_mic_is_cable,
                "default_mic_is_netease": def_mic_is_netease,
            },
            "vcam": vcam_st,
            "vaudio": vaudio_st,
            "effects": self.effects.status(),
            "usb": self.usb.status([i.to_dict() for i in self.interfaces], pin=self.pin),
            "preview_processed": self.preview_processed,
            "env": {
                "cv2_installed": HAS_CV2,
                "pyvirtualcam_installed": HAS_PYVIRTUALCAM,
                "sounddevice_installed": HAS_SOUNDDEVICE,
                "qrcode_installed": HAS_QRCODE,
                "tray_installed": HAS_PYSTRAY,
                "viewers": len(self._viewer_sockets),
            },
            "logs": list(self._logs)[-25:],
        }

    async def _broadcast_state(self) -> None:
        if not self._viewer_sockets:
            return
        payload = json.dumps({"type": "state", "data": self.build_state()}, ensure_ascii=False)
        dead: list[web.WebSocketResponse] = []
        for ws in list(self._viewer_sockets):
            try:
                if ws.closed:
                    dead.append(ws)
                else:
                    await ws.send_str(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._viewer_sockets.discard(ws)

    async def _state_loop(self) -> None:
        tick = 0
        while True:
            await asyncio.sleep(0.18)
            now = time.monotonic()
            if now - self._phone_last_audio_ts > 0.25:
                self.vaudio.decay_meter_if_idle()
            # Keep PC dashboard meters/stats fresh (~5.5 Hz when viewers connected).
            if self._viewer_sockets:
                await self._broadcast_state()
            # Ping phone every ~2s to measure accurate RTT without clock skew.
            tick += 1
            if tick % 11 == 0 and self._phone_ws is not None and not self._phone_ws.closed:
                try:
                    await self._phone_ws.send_str(
                        json.dumps({"type": "ping", "ts": time.time() * 1000.0})
                    )
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Phone WebSocket Handler (HTTPS/WSS :8443)
    # ------------------------------------------------------------------

    async def _send_to_phone(self, obj: dict[str, Any]) -> bool:
        ws = self._phone_ws
        if ws is None or ws.closed:
            return False
        try:
            await ws.send_str(json.dumps(obj, ensure_ascii=False))
            return True
        except Exception:
            return False

    async def _disconnect_phone(self, reason: str = "电脑端已断开连接") -> None:
        ws = self._phone_ws
        aws = self._phone_audio_ws
        self._phone_ws = None
        self._phone_audio_ws = None
        self._phone_meta = {}
        self._phone_connected_at = None
        self._phone_device_name = ""
        self._phone_remote_ip = ""
        self._latest_raw_jpeg = None
        self._latest_video_dims = (0, 0)
        self.vcam.phone_connected = False
        self.vcam.video_paused = False
        self.vcam.clear_frame()
        for sock in (ws, aws):
            if sock is not None and not sock.closed:
                try:
                    await sock.send_str(json.dumps({"type": "kicked", "reason": reason}, ensure_ascii=False))
                    await sock.close()
                except Exception:
                    pass
        await self._broadcast_state()

    async def handle_ws_phone_audio(self, request: web.Request) -> web.WebSocketResponse:
        """Dedicated low-latency audio WebSocket so heavy JPEG frames never block voice packets."""
        self._tune_ws_socket(request)
        ws = web.WebSocketResponse(max_msg_size=512 * 1024, heartbeat=20.0, compress=False)
        await ws.prepare(request)
        authenticated = False
        my_session = ""

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except json.JSONDecodeError:
                        continue
                    if data.get("type") == "auth":
                        supplied_pin = str(data.get("pin") or "").strip()
                        if supplied_pin != self.pin:
                            await ws.send_str(json.dumps({"type": "auth_err", "reason": "配对码错误"}))
                            await ws.close()
                            break
                        prev = self._phone_audio_ws
                        if prev is not None and prev is not ws and not prev.closed:
                            try:
                                await prev.close()
                            except Exception:
                                pass
                        authenticated = True
                        my_session = self._phone_session_id or secrets.token_hex(6)
                        self._phone_audio_ws = ws
                        await ws.send_str(json.dumps({"type": "auth_ok", "channel": "audio"}))
                        self._log("ok", "独立低延迟音频通道已建立")
                elif msg.type == WSMsgType.BINARY and authenticated:
                    raw: bytes = msg.data
                    if len(raw) <= HEADER_STRUCT.size:
                        continue
                    pkt_type, _flags, meta_u16, _ts_ms = HEADER_STRUCT.unpack_from(raw, 0)
                    if pkt_type == PKT_AUDIO:
                        payload = raw[HEADER_STRUCT.size :]
                        self._phone_last_audio_ts = time.monotonic()
                        self._audio_kbps.add(len(payload))
                        sr = meta_u16 if 8000 <= meta_u16 <= 65535 else 48000
                        self.vaudio.push_pcm16(payload, sample_rate=sr)
                elif msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            if self._phone_audio_ws is ws:
                self._phone_audio_ws = None
                self._log("info", "独立音频通道已断开")
        return ws

    async def handle_ws_phone(self, request: web.Request) -> web.WebSocketResponse:
        self._tune_ws_socket(request)
        ws = web.WebSocketResponse(max_msg_size=16 * 1024 * 1024, heartbeat=25.0, compress=False)
        await ws.prepare(request)

        remote_ip = request.remote or "unknown"
        authenticated = False
        my_session = ""

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except json.JSONDecodeError:
                        continue
                    mtype = data.get("type")

                    if mtype == "auth":
                        supplied_pin = str(data.get("pin") or "").strip()
                        if supplied_pin != self.pin:
                            await ws.send_str(
                                json.dumps({"type": "auth_err", "reason": "配对码错误，请核对电脑端 6 位数字 PIN"})
                            )
                            self._log("warn", f"手机 {remote_ip} 配对码错误")
                            await ws.close()
                            break

                        # Disconnect existing phone if replacing session.
                        if self._phone_ws is not None and self._phone_ws is not ws:
                            await self._disconnect_phone("另一台设备已连接，当前会话已断开")

                        authenticated = True
                        my_session = secrets.token_hex(8)
                        self._phone_ws = ws
                        self._phone_session_id = my_session
                        self._phone_device_name = str(data.get("deviceName") or "手机设备")[:60]
                        self._phone_remote_ip = remote_ip
                        self._phone_connected_at = time.monotonic()
                        self._phone_meta = {"videoActive": False, "audioActive": False}
                        self.vcam.phone_connected = True
                        self.vcam.video_paused = False
                        await ws.send_str(json.dumps({"type": "auth_ok", "sessionId": my_session}))
                        self._log("ok", f"手机已连接：{self._phone_device_name} ({remote_ip})")
                        await self._broadcast_state()
                        continue

                    if not authenticated or self._phone_session_id != my_session:
                        continue

                    if mtype == "meta":
                        if isinstance(data.get("settings"), dict):
                            self._phone_meta["settings"] = data["settings"]
                        for key in ("cameras", "capabilities", "videoActive", "audioActive", "fps"):
                            if key in data:
                                self._phone_meta[key] = data[key]
                        if "width" in data and "height" in data:
                            self._latest_video_dims = (int(data["width"] or 0), int(data["height"] or 0))
                        self.vcam.video_paused = not bool(self._phone_meta.get("videoActive", True))
                        await self._broadcast_state()
                    elif mtype == "pong":
                        sent_ts = data.get("ts")
                        if isinstance(sent_ts, (int, float)):
                            rtt = max(0.0, round(time.time() * 1000.0 - float(sent_ts), 1))
                            self._phone_meta["rttMs"] = rtt

                elif msg.type == WSMsgType.BINARY:
                    if not authenticated or self._phone_session_id != my_session:
                        continue
                    raw: bytes = msg.data
                    if len(raw) <= HEADER_STRUCT.size:
                        continue
                    pkt_type, _flags, meta_u16, ts_ms = HEADER_STRUCT.unpack_from(raw, 0)
                    payload = raw[HEADER_STRUCT.size :]

                    if pkt_type == PKT_VIDEO:
                        self._phone_last_video_ts = time.monotonic()
                        self._latest_raw_jpeg = payload
                        self._video_fps.add(1)
                        self._video_kbps.add(len(payload))
                        self.vcam.submit_jpeg(payload)
                        # Acknowledge immediately BEFORE fan-out so 60fps pacing stays crisp.
                        try:
                            await ws.send_str(f'{{"type":"vack","seq":{meta_u16},"ts":{ts_ms}}}')
                        except Exception:
                            pass
                        # Non-blocking fan-out to viewer WS queues (slow browser tabs drop stale frames, NEVER stall phone!).
                        if self._viewer_frame_queues:
                            out_jpg = (
                                self.vcam._latest_processed_jpeg
                                if (self.preview_processed and self.effects.is_active() and self.vcam._latest_processed_jpeg is not None)
                                else payload
                            )
                            viewer_pkt = raw if out_jpg is payload else (HEADER_STRUCT.pack(PKT_VIDEO, 0, meta_u16, ts_ms) + out_jpg)
                            for q in list(self._viewer_frame_queues.values()):
                                if q.full():
                                    try:
                                        q.get_nowait()
                                    except asyncio.QueueEmpty:
                                        pass
                                try:
                                    q.put_nowait(viewer_pkt)
                                except asyncio.QueueFull:
                                    pass
                        # Fan-out to MJPEG stream consumers (drop old frame if slow).
                        if self._mjpeg_queues:
                            for q in list(self._mjpeg_queues):
                                if q.full():
                                    try:
                                        q.get_nowait()
                                    except asyncio.QueueEmpty:
                                        pass
                                try:
                                    q.put_nowait(payload)
                                except asyncio.QueueFull:
                                    pass

                    elif pkt_type == PKT_AUDIO:
                        self._phone_last_audio_ts = time.monotonic()
                        self._audio_kbps.add(len(payload))
                        sr = meta_u16 if 8000 <= meta_u16 <= 65535 else 48000
                        self.vaudio.push_pcm16(payload, sample_rate=sr)

                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break
        finally:
            if authenticated and self._phone_ws is ws:
                self._log("info", f"手机已断开：{self._phone_device_name or remote_ip}")
                self._phone_ws = None
                self._phone_meta = {}
                self._phone_connected_at = None
                self._phone_device_name = ""
                self._phone_remote_ip = ""
                self._latest_raw_jpeg = None
                self._latest_video_dims = (0, 0)
                self.vcam.phone_connected = False
                self.vcam.video_paused = False
                self.vcam.clear_frame()
                await self._broadcast_state()

        return ws

    # ------------------------------------------------------------------
    # PC Viewer WebSocket Handler (HTTP :8080)
    # ------------------------------------------------------------------

    async def handle_ws_viewer(self, request: web.Request) -> web.WebSocketResponse:
        self._tune_ws_socket(request)
        ws = web.WebSocketResponse(max_msg_size=16 * 1024 * 1024, heartbeat=25.0, compress=False)
        await ws.prepare(request)
        frame_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=2)
        self._viewer_sockets.add(ws)
        self._viewer_frame_queues[ws] = frame_q
        self.vcam.has_viewers = True

        async def _drain_frames() -> None:
            try:
                while not ws.closed:
                    pkt = await frame_q.get()
                    await ws.send_bytes(pkt)
            except (asyncio.CancelledError, ConnectionResetError, Exception):
                pass

        writer_task = asyncio.create_task(_drain_frames())
        try:
            await ws.send_str(json.dumps({"type": "state", "data": self.build_state()}, ensure_ascii=False))
            if self._latest_raw_jpeg is not None:
                hdr = HEADER_STRUCT.pack(PKT_VIDEO, 0, 0, time.time() * 1000.0)
                await ws.send_bytes(hdr + self._latest_raw_jpeg)
            async for msg in ws:
                if msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            writer_task.cancel()
            try:
                await writer_task
            except asyncio.CancelledError:
                pass
            self._viewer_sockets.discard(ws)
            self._viewer_frame_queues.pop(ws, None)
            self.vcam.has_viewers = bool(self._viewer_frame_queues)
        return ws

    # ------------------------------------------------------------------
    # HTTP Handlers — Phone Side (:8443)
    # ------------------------------------------------------------------

    async def handle_phone_root(self, request: web.Request) -> web.StreamResponse:
        raise web.HTTPFound("/phone")

    async def handle_phone_page(self, request: web.Request) -> web.FileResponse:
        return web.FileResponse(self.static_phone / "index.html")

    async def handle_ca_cert(self, request: web.Request) -> web.Response:
        ca_path = self.cert_paths.get("ca_cert")
        if ca_path is None or not ca_path.exists():
            raise web.HTTPNotFound(text="CA certificate not found")
        return web.Response(
            body=ca_path.read_bytes(),
            content_type="application/x-x509-ca-cert",
            headers={"Content-Disposition": 'attachment; filename="PhoneLink-Local-CA.crt"'},
        )

    # ------------------------------------------------------------------
    # HTTP Handlers — PC Dashboard (:8080)
    # ------------------------------------------------------------------

    async def handle_pc_page(self, request: web.Request) -> web.FileResponse:
        return web.FileResponse(self.static_pc / "index.html")

    async def handle_api_status(self, request: web.Request) -> web.Response:
        return web.json_response(self.build_state())

    async def handle_api_qr_svg(self, request: web.Request) -> web.Response:
        url = request.query.get("url") or self.phone_url(include_pin=True)
        if not HAS_QRCODE:
            svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 220">'
                '<rect width="220" height="220" rx="14" fill="#0f172a"/>'
                '<text x="110" y="106" text-anchor="middle" fill="#cbd5e1" font-size="13">未安装 qrcode</text>'
                '<text x="110" y="128" text-anchor="middle" fill="#64748b" font-size="11">请直接复制下方链接</text>'
                "</svg>"
            )
            return web.Response(text=svg, content_type="image/svg+xml")
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        svg_text = buf.getvalue().decode("utf-8")
        return web.Response(
            text=svg_text,
            content_type="image/svg+xml",
            headers={"Cache-Control": "no-store"},
        )

    async def handle_api_refresh_pin(self, request: web.Request) -> web.Response:
        self.pin = _make_pin()
        self._log("info", f"已更新配对码：{self.pin}")
        await self._broadcast_state()
        return web.json_response({"ok": True, "pin": self.pin, "phone_url": self.phone_url(True)})

    async def handle_api_select_ip(self, request: web.Request) -> web.Response:
        body = await request.json()
        ip = str(body.get("ip") or "").strip()
        self.interfaces = discover_lan_interfaces()
        valid_ips = {i.ip for i in self.interfaces}
        if ip and ip in valid_ips:
            self.selected_ip = ip
        elif ip:
            self.selected_ip = ip
        self._refresh_url_hint()
        self._log("info", f"已切换手机连接地址：{self.selected_ip}")
        await self._broadcast_state()
        return web.json_response({"ok": True, "selected_ip": self.selected_ip, "phone_url": self.phone_url(True)})

    async def handle_api_refresh_network(self, request: web.Request) -> web.Response:
        self.interfaces = discover_lan_interfaces()
        if not any(i.ip == self.selected_ip for i in self.interfaces):
            self.selected_ip = get_preferred_ip(self.interfaces)
        self._refresh_url_hint()
        await self._broadcast_state()
        return web.json_response(self.build_state()["network"])

    async def handle_api_vcam(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        ok = True
        msg = ""

        if action == "start":
            width = int(body.get("width", self.vcam.width))
            height = int(body.get("height", self.vcam.height))
            fps = int(body.get("fps", self.vcam.fps))
            backend = str(body.get("backend", self.vcam.backend))
            ok, msg = await asyncio.to_thread(self.vcam.start, width, height, fps, backend)
            self._log("ok" if ok else "err", msg)
            if ok:
                self.config["vcam_width"] = width
                self.config["vcam_height"] = height
                self.config["vcam_fps"] = fps
                self.config["vcam_backend"] = backend
                self._save_config()
        elif action == "stop":
            await asyncio.to_thread(self.vcam.stop)
            msg = "虚拟摄像头已停止"
            self._log("info", msg)
        elif action == "test_pattern":
            mode = body.get("enabled")
            if mode is True:
                self.vcam.trigger_test_pattern(3600.0)
                msg = "已开启持续动态彩条测试，请切换到 QQ/微信/飞书查看画面；测完再点一次关闭"
            elif mode is False:
                self.vcam.test_pattern_until = 0.0
                msg = "已关闭彩条测试，恢复手机画面"
            else:
                secs = float(body.get("seconds", 15.0))
                self.vcam.trigger_test_pattern(secs)
                msg = f"已向虚拟摄像头输出 {int(secs)} 秒动态彩条，请查看 QQ/微信/飞书画面是否显示彩条"
            self._log("ok", msg)
        elif action == "transform":
            tf = self.vcam.transform
            if "rotation" in body:
                tf.rotation = int(body["rotation"])
            if "mirror" in body:
                tf.mirror = bool(body["mirror"])
            if "flip_v" in body:
                tf.flip_v = bool(body["flip_v"])
            if "fit_mode" in body:
                tf.fit_mode = str(body["fit_mode"])
            tf.normalize()
            self.config["transform"] = tf.to_dict()
            self._save_config()
            msg = "画面变换已更新"
        else:
            ok = False
            msg = f"未知操作：{action}"

        await self._broadcast_state()
        return web.json_response({"ok": ok, "message": msg, "vcam": self.vcam.status()})

    async def handle_api_vaudio(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "")
        ok = True
        msg = ""

        if action == "start_virtual":
            dev_idx = body.get("device_index")
            dev_idx = int(dev_idx) if dev_idx is not None and str(dev_idx) != "" else None
            ok, msg = await asyncio.to_thread(self.vaudio.start_virtual, dev_idx)
            self._log("ok" if ok else "err", msg)
            if ok:
                self.config["preferred_virtual_audio_name"] = self.vaudio.virtual_device_name
                self._save_config()
        elif action == "stop_virtual":
            await asyncio.to_thread(self.vaudio.stop_virtual)
            msg = "虚拟麦克风输出已停止"
            self._log("info", msg)
        elif action == "start_monitor":
            dev_idx = body.get("device_index")
            dev_idx = int(dev_idx) if dev_idx is not None and str(dev_idx) != "" else None
            ok, msg = await asyncio.to_thread(self.vaudio.start_monitor, dev_idx)
            self._log("ok" if ok else "err", msg)
            if ok:
                self.config["preferred_monitor_audio_name"] = self.vaudio.monitor_device_name
                self._save_config()
        elif action == "stop_monitor":
            await asyncio.to_thread(self.vaudio.stop_monitor)
            msg = "本地监听已关闭"
            self._log("info", msg)
        elif action == "settings":
            if "gain" in body:
                self.vaudio.gain = max(0.0, min(2.5, float(body["gain"])))
                self.config["audio_gain"] = round(self.vaudio.gain, 2)
            if "monitor_gain" in body:
                self.vaudio.monitor_gain = max(0.0, min(1.5, float(body["monitor_gain"])))
                self.config["monitor_gain"] = round(self.vaudio.monitor_gain, 2)
            if "muted" in body:
                self.vaudio.muted = bool(body["muted"])
            if "noise_gate_db" in body:
                self.vaudio.noise_gate_db = max(-60.0, min(-10.0, float(body["noise_gate_db"])))
                self.config["audio_noise_gate_db"] = round(self.vaudio.noise_gate_db, 1)
            if "jitter_ms" in body:
                self.vaudio.set_jitter_ms(int(body["jitter_ms"]))
                self.config["audio_jitter_ms"] = self.vaudio.jitter_ms
            self._save_config()
            msg = "音频参数已更新"
        elif action == "test_tone":
            ok, msg = self.vaudio.play_test_tone()
            self._log("ok" if ok else "warn", msg)
        elif action == "verify_loopback":
            dev_idx = body.get("device_index", self.vaudio.virtual_device_index)
            dev_idx = int(dev_idx) if dev_idx is not None and str(dev_idx) != "" else None
            # Pause active stream briefly if verifying the same device to avoid exclusive conflicts.
            was_running = self.vaudio.virtual_running
            prev_idx = self.vaudio.virtual_device_index
            if was_running and (dev_idx is None or dev_idx == prev_idx):
                await asyncio.to_thread(self.vaudio.stop_virtual)
            result = await asyncio.to_thread(verify_virtual_loopback, dev_idx)
            self.vaudio.last_loopback_result = result
            if was_running and prev_idx is not None:
                await asyncio.to_thread(self.vaudio.start_virtual, prev_idx)
            ok = bool(result.get("ok"))
            msg = str(result.get("message") or "")
            self._log("ok" if ok else "warn", msg)
            await self._broadcast_state()
            return web.json_response({"ok": ok, "message": msg, "loopback": result, "vaudio": self.vaudio.status()})
        elif action == "preset_call":
            self.vaudio.set_jitter_ms(60)
            self.vaudio.noise_gate_db = -52.0
            self.vaudio.gain = 1.1
            self.config["audio_jitter_ms"] = 60
            self.config["audio_noise_gate_db"] = -52.0
            self.config["audio_gain"] = 1.1
            self._save_config()
            msg = "已切换为通话推荐参数（缓冲 60ms / 降噪门限 -52dB / 增益 110%）"
            self._log("ok", msg)
        else:
            ok = False
            msg = f"未知音频操作：{action}"

        await self._broadcast_state()
        return web.json_response({"ok": ok, "message": msg, "vaudio": self.vaudio.status()})

    async def handle_api_open_settings(self, request: web.Request) -> web.Response:
        body = await request.json()
        target = str(body.get("target") or "")
        try:
            if target == "sound":
                os.startfile("ms-settings:sound")  # type: ignore[attr-defined]
                return web.json_response({"ok": True, "message": "已打开 Windows 声音设置"})
            if target == "mmsys":
                subprocess.Popen(["control.exe", "mmsys.cpl"])
                return web.json_response({"ok": True, "message": "已打开经典声音控制面板（mmsys.cpl）"})
            if target == "camera":
                os.startfile("ms-settings:privacy-webcam")  # type: ignore[attr-defined]
                return web.json_response({"ok": True, "message": "已打开 Windows 相机权限设置"})
            if target == "vb_cable_url":
                webbrowser.open("https://vb-audio.com/Cable/")
                return web.json_response({"ok": True, "message": "已打开 VB-Cable 官网下载页"})
            if target == "drivers_folder":
                drv_dir = self.base_dir / "drivers"
                drv_dir.mkdir(parents=True, exist_ok=True)
                os.startfile(str(drv_dir))  # type: ignore[attr-defined]
                return web.json_response({"ok": True, "message": "已打开驱动目录"})
            return web.json_response({"ok": False, "message": "不支持的系统入口"})
        except Exception as exc:
            return web.json_response({"ok": False, "message": f"打开失败：{exc}"})

    async def handle_api_effects(self, request: web.Request) -> web.Response:
        body = await request.json()
        msg = "效果已更新"
        if isinstance(body.get("beauty"), dict):
            self.effects.apply_beauty_patch(body["beauty"])
            self.config["beauty"] = self.effects.status()["beauty"]
            self._save_config()
            msg = "美颜设置已更新"
        if isinstance(body.get("background"), dict):
            self.effects.apply_background_patch(body["background"])
            self.config["background"] = self.effects.status()["background"]
            self._save_config()
            msg = "虚拟背景设置已更新"
        if "preview_processed" in body:
            self.preview_processed = bool(body["preview_processed"])
        if body.get("action") == "delete_bg":
            fname = Path(str(body.get("filename") or "")).name
            fp = self.effects.bg_dir / fname
            if fname and fp.exists():
                fp.unlink()
                if self.effects.background.custom_file == fname:
                    self.effects.apply_background_patch({"mode": "none", "custom_file": ""})
                    self.config["background"] = self.effects.status()["background"]
                    self._save_config()
                msg = f"已删除背景图：{fname}"
        elif body.get("action") == "reload_model":
            ok = await asyncio.to_thread(self.effects.reload_model)
            msg = "AI 抠像模型已就绪" if ok else "未找到 AI 抠像模型"
        await self._broadcast_state()
        return web.json_response({"ok": True, "message": msg, "effects": self.effects.status()})

    async def handle_api_upload_bg(self, request: web.Request) -> web.Response:
        reader = await request.multipart()
        field = await reader.next()
        if field is None:
            return web.json_response({"ok": False, "message": "未收到图片文件"}, status=400)
        orig_name = Path(field.filename or "bg.jpg").name
        ext = Path(orig_name).suffix.lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
            return web.json_response({"ok": False, "message": "仅支持 JPG/PNG/WebP/BMP 图片"}, status=400)
        data = await field.read(decode=False)
        if len(data) > 8 * 1024 * 1024:
            return web.json_response({"ok": False, "message": "图片不能超过 8 MB"}, status=400)
        safe_name = f"bg_{int(time.time())}{ext}"
        out_path = self.effects.bg_dir / safe_name
        try:
            from PIL import Image as _PILImage

            with _PILImage.open(io.BytesIO(data)) as im:
                im.convert("RGB").save(out_path)
        except Exception as exc:
            return web.json_response({"ok": False, "message": f"图片解析失败：{exc}"}, status=400)
        self.effects.apply_background_patch({"mode": "custom", "custom_file": safe_name})
        self.config["background"] = self.effects.status()["background"]
        self._save_config()
        self._log("ok", f"已上传并启用虚拟背景：{safe_name}")
        await self._broadcast_state()
        return web.json_response({"ok": True, "filename": safe_name, "effects": self.effects.status()})

    async def handle_api_bg_preview(self, request: web.Request) -> web.Response:
        kind = request.match_info.get("kind", "")
        name = Path(request.match_info.get("name", "")).name
        if kind == "custom":
            fp = self.effects.bg_dir / name
            if not fp.exists():
                raise web.HTTPNotFound()
            return web.FileResponse(fp)
        from .video_effects import _generate_preset_bg_bgr, HAS_CV2 as _CV2

        bgr = _generate_preset_bg_bgr(name, 320, 180)
        buf = io.BytesIO()
        from PIL import Image as _PILImage

        _PILImage.fromarray(bgr[:, :, ::-1], mode="RGB").save(buf, format="JPEG", quality=85)
        return web.Response(body=buf.getvalue(), content_type="image/jpeg")

    async def handle_api_usb(self, request: web.Request) -> web.Response:
        body = await request.json()
        action = str(body.get("action") or "status")
        ok = True
        msg = ""
        extra: dict[str, Any] = {}
        if action == "enable":
            ok, msg, usb_url = await asyncio.to_thread(self.usb.enable_reverse, self.https_port, self.pin)
            extra["usb_url"] = usb_url
            self._log("ok" if ok else "warn", msg)
        elif action == "disable":
            ok, msg = await asyncio.to_thread(self.usb.disable_reverse, self.https_port)
            self._log("info" if ok else "warn", msg)
        elif action == "open_phone":
            usb_url = f"https://127.0.0.1:{self.https_port}/phone?pin={self.pin}"
            ok, msg = await asyncio.to_thread(self.usb.open_on_phone, usb_url)
            self._log("ok" if ok else "warn", msg)
        elif action == "refresh":
            self.interfaces = discover_lan_interfaces()
            msg = "已刷新 USB 与网络状态"
        usb_status = self.usb.status([i.to_dict() for i in self.interfaces], pin=self.pin)
        await self._broadcast_state()
        return web.json_response({"ok": ok, "message": msg, "usb": usb_status, **extra})

    async def handle_tray_action(self, action: str, value: Any) -> None:
        if action == "toggle_beauty":
            cur = self.effects.beauty.enabled
            self.effects.apply_beauty_patch({"enabled": not cur, "preset": "natural" if not cur else "off"})
            self.config["beauty"] = self.effects.status()["beauty"]
            self._save_config()
            self._log("ok", "托盘已切换美颜：" + ("开启" if not cur else "关闭"))
        elif action == "toggle_bg_blur":
            is_blur = self.effects.background.mode == "blur"
            self.effects.apply_background_patch({"mode": "none" if is_blur else "blur"})
            self.config["background"] = self.effects.status()["background"]
            self._save_config()
            self._log("ok", "托盘已切换背景虚化：" + ("关闭" if is_blur else "开启"))
        elif action == "set_vcam_fps":
            fps = int(value or 30)
            ok, msg = await asyncio.to_thread(self.vcam.start, self.vcam.width, self.vcam.height, fps, self.vcam.backend)
            if ok:
                self.config["vcam_fps"] = fps
                self._save_config()
            self._log("ok" if ok else "warn", msg)
        elif action == "toggle_test_pattern":
            if time.monotonic() < self.vcam.test_pattern_until:
                self.vcam.test_pattern_until = 0.0
                self._log("info", "托盘已关闭彩条测试")
            else:
                self.vcam.trigger_test_pattern(3600.0)
                self._log("ok", "托盘已开启持续彩条测试")
        elif action == "usb_enable":
            ok, msg, _url = await asyncio.to_thread(self.usb.enable_reverse, self.https_port, self.pin)
            self._log("ok" if ok else "warn", msg)
        await self._broadcast_state()

    async def handle_api_phone_cmd(self, request: web.Request) -> web.Response:
        body = await request.json()
        cmd_action = str(body.get("action") or "")
        if cmd_action == "disconnect":
            await self._disconnect_phone("电脑端主动断开连接")
            self._log("info", "已断开手机连接")
            return web.json_response({"ok": True, "message": "已断开手机"})
        sent = await self._send_to_phone({"type": "cmd", "action": cmd_action, "value": body.get("value")})
        return web.json_response({"ok": sent, "message": "指令已发送" if sent else "当前未连接手机"})

    async def handle_snapshot(self, request: web.Request) -> web.Response:
        jpeg = self.vcam.get_transformed_jpeg(self._latest_raw_jpeg, quality=96)
        if request.query.get("save") == "1":
            fname = f"snapshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
            out_path = self.snapshot_dir / fname
            out_path.write_bytes(jpeg)
            self._log("ok", f"已保存截图：{out_path.name}")
            return web.json_response({"ok": True, "path": str(out_path), "filename": fname})
        return web.Response(
            body=jpeg,
            content_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )

    async def handle_mjpeg(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "multipart/x-mixed-replace; boundary=frame",
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )
        await resp.prepare(request)
        q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=2)
        self._mjpeg_queues.add(q)
        try:
            # Push initial frame immediately so OBS/VLC opens instantaneously.
            init_jpeg = self.vcam.get_transformed_jpeg(self._latest_raw_jpeg, quality=85)
            await resp.write(
                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                + str(len(init_jpeg)).encode()
                + b"\r\n\r\n"
                + init_jpeg
                + b"\r\n"
            )
            while True:
                try:
                    raw = await asyncio.wait_for(q.get(), timeout=1.0)
                    jpg = (
                        raw
                        if (self.vcam.transform.is_identity() and not self.effects.is_active())
                        else self.vcam.get_transformed_jpeg(raw, quality=92)
                    )
                except asyncio.TimeoutError:
                    jpg = self.vcam.get_transformed_jpeg(self._latest_raw_jpeg, quality=80)
                await resp.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpg)).encode()
                    + b"\r\n\r\n"
                    + jpg
                    + b"\r\n"
                )
        except (ConnectionResetError, asyncio.CancelledError, BrokenPipeError):
            pass
        finally:
            self._mjpeg_queues.discard(q)
        return resp

    # ------------------------------------------------------------------
    # App Construction & Lifecycle
    # ------------------------------------------------------------------

    def _build_pc_app(self) -> web.Application:
        app = web.Application(client_max_size=10 * 1024 * 1024)
        app.router.add_get("/", self.handle_pc_page)
        app.router.add_get("/ws/viewer", self.handle_ws_viewer)
        app.router.add_get("/api/status", self.handle_api_status)
        app.router.add_get("/api/qr.svg", self.handle_api_qr_svg)
        app.router.add_post("/api/pin/refresh", self.handle_api_refresh_pin)
        app.router.add_post("/api/network/select", self.handle_api_select_ip)
        app.router.add_post("/api/network/refresh", self.handle_api_refresh_network)
        app.router.add_post("/api/vcam", self.handle_api_vcam)
        app.router.add_post("/api/vaudio", self.handle_api_vaudio)
        app.router.add_post("/api/effects", self.handle_api_effects)
        app.router.add_post("/api/effects/upload_bg", self.handle_api_upload_bg)
        app.router.add_get("/api/effects/bg/{kind}/{name}", self.handle_api_bg_preview)
        app.router.add_post("/api/usb", self.handle_api_usb)
        app.router.add_post("/api/system/open_settings", self.handle_api_open_settings)
        app.router.add_post("/api/phone/cmd", self.handle_api_phone_cmd)
        app.router.add_get("/snapshot.jpg", self.handle_snapshot)
        app.router.add_get("/video.mjpg", self.handle_mjpeg)
        app.router.add_static("/static", self.static_pc, show_index=False)
        return app

    def _build_phone_app(self) -> web.Application:
        app = web.Application(client_max_size=10 * 1024 * 1024)
        app.router.add_get("/", self.handle_phone_root)
        app.router.add_get("/phone", self.handle_phone_page)
        app.router.add_get("/phone/", self.handle_phone_page)
        app.router.add_get("/ca.crt", self.handle_ca_cert)
        app.router.add_get("/ws/phone", self.handle_ws_phone)
        app.router.add_get("/ws/phone/audio", self.handle_ws_phone_audio)
        app.router.add_static("/static", self.static_phone, show_index=False)
        return app

    def _auto_start_virtual_bridges(self) -> None:
        if not self.auto_start_devices:
            return
        # 1) Start OBS Virtual Camera automatically if installed.
        if HAS_PYVIRTUALCAM:
            ok, msg = self.vcam.start(
                width=int(self.config.get("vcam_width", 1280)),
                height=int(self.config.get("vcam_height", 720)),
                fps=int(self.config.get("vcam_fps", 30)),
                backend=str(self.config.get("vcam_backend", "obs")),
            )
            self._log("ok" if ok else "warn", msg)
        # 2) Start virtual microphone output automatically only when a real loopback cable exists.
        if HAS_SOUNDDEVICE:
            preferred_name = str(self.config.get("preferred_virtual_audio_name") or "").strip().lower()
            outputs = list_audio_output_devices()
            target_dev: dict[str, Any] | None = None
            # Prefer VB-Cable / Voicemeeter always over non-loopback virtual devices.
            for d in outputs:
                if d.get("is_vb_cable") or d.get("is_voicemeeter"):
                    target_dev = d
                    break
            if target_dev is None and preferred_name:
                for d in outputs:
                    if d["name"].lower() == preferred_name:
                        target_dev = d
                        break
            if target_dev is not None:
                if target_dev.get("is_vb_cable") or target_dev.get("is_voicemeeter"):
                    lb_res = verify_virtual_loopback(target_dev["index"])
                    self.vaudio.last_loopback_result = lb_res
                    self._log("ok" if lb_res.get("ok") else "warn", str(lb_res.get("message") or ""))
                ok, msg = self.vaudio.start_virtual(target_dev["index"])
                self._log("ok" if ok else "warn", msg)
                if ok and target_dev.get("is_netease"):
                    self._log("warn", "注意：网易虚拟音频设备实测无系统级回环，QQ/微信/飞书可能收不到声音，建议运行 install_vbcable.bat 安装 VB-Cable。")
            else:
                self._log("warn", "未检测到真回环虚拟麦克风（VB-Cable），请在控制台查看安装指引或运行 install_vbcable.bat。")

    async def start(self) -> None:
        lan_ips = [i.ip for i in self.interfaces]
        self.cert_paths = ensure_tls_certificates(self.cert_dir, lan_ips)
        ssl_ctx = create_server_ssl_context(
            self.cert_paths["server_cert"],
            self.cert_paths["server_key"],
        )

        pc_runner = web.AppRunner(self._build_pc_app())
        await pc_runner.setup()
        pc_site = web.TCPSite(pc_runner, host=self.bind_dashboard_host, port=self.http_port)
        await pc_site.start()
        self._runners.append(pc_runner)

        phone_runner = web.AppRunner(self._build_phone_app())
        await phone_runner.setup()
        phone_site = web.TCPSite(phone_runner, host="0.0.0.0", port=self.https_port, ssl_context=ssl_ctx)
        await phone_site.start()
        self._runners.append(phone_runner)

        self._state_task = asyncio.create_task(self._state_loop())
        self._log("ok", f"控制台已就绪：http://127.0.0.1:{self.http_port}")
        self._log("ok", f"手机端入口：{self.phone_url(include_pin=True)}")
        await asyncio.to_thread(self._auto_start_virtual_bridges)

    async def stop(self) -> None:
        if self._state_task is not None:
            self._state_task.cancel()
            try:
                await self._state_task
            except asyncio.CancelledError:
                pass
        await self._disconnect_phone("服务器已关闭")
        await asyncio.to_thread(self.vcam.stop)
        await asyncio.to_thread(self.vaudio.stop_all)
        for runner in self._runners:
            await runner.cleanup()
        self._runners.clear()
