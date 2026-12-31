"""Virtual camera and virtual microphone bridges for Windows."""

from __future__ import annotations

import io
import math
import sys
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import cv2  # type: ignore

    HAS_CV2 = True
except Exception:
    cv2 = None
    HAS_CV2 = False

try:
    import pyvirtualcam  # type: ignore

    HAS_PYVIRTUALCAM = True
except Exception:
    pyvirtualcam = None
    HAS_PYVIRTUALCAM = False

try:
    import sounddevice as sd  # type: ignore

    HAS_SOUNDDEVICE = True
except Exception:
    sd = None
    HAS_SOUNDDEVICE = False


# ---------------------------------------------------------------------------
# System device detection
# ---------------------------------------------------------------------------


def detect_windows_cameras() -> list[dict[str, str]]:
    """Inspect Windows DirectShow virtual camera registry entries."""
    cameras: list[dict[str, str]] = []
    if sys.platform != "win32":
        return cameras
    try:
        import winreg

        base_path = r"SOFTWARE\Classes\CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_path) as key:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(key, idx)
                    idx += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(key, sub_name) as sub_key:
                        friendly, _ = winreg.QueryValueEx(sub_key, "FriendlyName")
                        clsid, _ = winreg.QueryValueEx(sub_key, "CLSID")
                        cameras.append({"name": str(friendly), "clsid": str(clsid)})
                except OSError:
                    continue
    except OSError:
        pass
    return cameras


def detect_obs_arch_status() -> dict[str, Any]:
    """Verify both 64-bit and 32-bit OBS Virtual Camera registration (needed by QQ/WeChat/Feishu)."""
    result: dict[str, Any] = {
        "x64_registered": False,
        "x64_dll": "",
        "x86_registered": False,
        "x86_dll": "",
    }
    if sys.platform != "win32":
        return result
    import os
    import winreg

    clsid_path = r"SOFTWARE\Classes\CLSID\{A3FCE0F5-3493-419F-958A-ABA1250EC20B}\InprocServer32"
    for prefix, flag in (("x64", winreg.KEY_WOW64_64KEY), ("x86", winreg.KEY_WOW64_32KEY)):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, clsid_path, 0, winreg.KEY_READ | flag) as k:
                dll, _ = winreg.QueryValueEx(k, "")
                dll_str = str(dll or "")
                result[f"{prefix}_dll"] = dll_str
                result[f"{prefix}_registered"] = bool(dll_str and os.path.exists(dll_str))
        except OSError:
            continue
    return result


def get_available_cam_backends() -> list[dict[str, Any]]:
    installed = detect_windows_cameras()
    names_lower = [c["name"].lower() for c in installed]
    obs_ok = any("obs virtual camera" in n for n in names_lower)
    unity_ok = any("unity" in n for n in names_lower)

    return [
        {
            "id": "obs",
            "label": "OBS Virtual Camera",
            "available": bool(HAS_PYVIRTUALCAM and obs_ok),
            "driver_installed": obs_ok,
            "hint": "在 QQ / 微信 / 飞书会议 / 腾讯会议 中选择「OBS Virtual Camera」",
        },
        {
            "id": "unitycapture",
            "label": "Unity Video Capture",
            "available": bool(HAS_PYVIRTUALCAM and unity_ok),
            "driver_installed": unity_ok,
            "hint": "可选的 UnityCapture 虚拟摄像头驱动",
        },
    ]


# ---------------------------------------------------------------------------
# Image decoding & transforms
# ---------------------------------------------------------------------------


@dataclass
class VideoTransform:
    rotation: int = 0  # 0, 90, 180, 270
    mirror: bool = False
    flip_v: bool = False
    fit_mode: str = "contain"  # "contain" (letterbox) or "cover" (crop fill)

    def normalize(self) -> None:
        self.rotation = int(self.rotation) % 360
        if self.rotation not in (0, 90, 180, 270):
            self.rotation = 0
        self.mirror = bool(self.mirror)
        self.flip_v = bool(self.flip_v)
        self.fit_mode = "cover" if self.fit_mode == "cover" else "contain"

    def is_identity(self) -> bool:
        return self.rotation == 0 and not self.mirror and not self.flip_v

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _decode_jpeg_to_bgr(jpeg_bytes: bytes) -> np.ndarray | None:
    if not jpeg_bytes:
        return None
    if HAS_CV2:
        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    try:
        with Image.open(io.BytesIO(jpeg_bytes)) as img:
            rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
            return rgb[:, :, ::-1]
    except Exception:
        return None


def _decode_jpeg_to_rgb(jpeg_bytes: bytes) -> np.ndarray | None:
    if not jpeg_bytes:
        return None
    if HAS_CV2:
        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            return None
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    try:
        with Image.open(io.BytesIO(jpeg_bytes)) as img:
            return np.asarray(img.convert("RGB"), dtype=np.uint8)
    except Exception:
        return None


def _encode_rgb_to_jpeg(rgb: np.ndarray, quality: int = 90) -> bytes:
    quality = max(40, min(98, int(quality)))
    if HAS_CV2:
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if ok:
            return buf.tobytes()
    out = io.BytesIO()
    Image.fromarray(rgb, mode="RGB").save(out, format="JPEG", quality=quality)
    return out.getvalue()


def _apply_orientation(frame: np.ndarray, tf: VideoTransform) -> np.ndarray:
    if tf.is_identity():
        return frame
    out = frame
    if tf.rotation == 90:
        out = np.rot90(out, k=3)
    elif tf.rotation == 180:
        out = np.rot90(out, k=2)
    elif tf.rotation == 270:
        out = np.rot90(out, k=1)
    if tf.mirror:
        out = np.fliplr(out)
    if tf.flip_v:
        out = np.flipud(out)
    return np.ascontiguousarray(out)


def _resize_rgb(rgb: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    h, w = rgb.shape[:2]
    if w == target_w and h == target_h:
        return rgb
    if HAS_CV2:
        # INTER_AREA gives sharpest aliasing-free downscaling; INTER_CUBIC gives crisper upscaling.
        interp = cv2.INTER_AREA if (target_w < w or target_h < h) else cv2.INTER_CUBIC
        return cv2.resize(rgb, (target_w, target_h), interpolation=interp)
    return np.asarray(
        Image.fromarray(rgb, mode="RGB").resize((target_w, target_h), Image.Resampling.BICUBIC),
        dtype=np.uint8,
    )


def fit_frame_to_canvas(rgb: np.ndarray, target_w: int, target_h: int, mode: str) -> np.ndarray:
    src_h, src_w = rgb.shape[:2]
    if src_w == target_w and src_h == target_h:
        return rgb

    src_ratio = src_w / max(1, src_h)
    dst_ratio = target_w / max(1, target_h)

    if mode == "cover":
        if src_ratio > dst_ratio:
            new_w = max(1, int(round(src_h * dst_ratio)))
            x0 = (src_w - new_w) // 2
            cropped = rgb[:, x0 : x0 + new_w]
        else:
            new_h = max(1, int(round(src_w / dst_ratio)))
            y0 = (src_h - new_h) // 2
            cropped = rgb[y0 : y0 + new_h, :]
        return _resize_rgb(cropped, target_w, target_h)

    # contain (letterbox on dark studio canvas)
    if src_ratio > dst_ratio:
        new_w = target_w
        new_h = max(1, int(round(target_w / src_ratio)))
    else:
        new_h = target_h
        new_w = max(1, int(round(target_h * src_ratio)))
    resized = _resize_rgb(rgb, new_w, new_h)
    canvas = np.full((target_h, target_w, 3), (12, 16, 24), dtype=np.uint8)
    y0 = (target_h - new_h) // 2
    x0 = (target_w - new_w) // 2
    canvas[y0 : y0 + new_h, x0 : x0 + new_w] = resized
    return canvas


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for fp in candidates:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            continue
    return ImageFont.load_default()


def build_standby_frame(width: int, height: int, title: str, subtitle: str) -> np.ndarray:
    img = Image.new("RGB", (width, height), (11, 15, 23))
    draw = ImageDraw.Draw(img)

    # Subtle radial-like frame accent
    pad = max(24, min(width, height) // 12)
    draw.rounded_rectangle(
        [pad, pad, width - pad, height - pad],
        radius=28,
        fill=(18, 24, 38),
        outline=(44, 58, 86),
        width=2,
    )

    # Minimal camera icon in center-top
    cx, cy = width // 2, height // 2 - int(height * 0.08)
    icon_r = max(28, min(width, height) // 14)
    draw.ellipse(
        [cx - icon_r - 18, cy - icon_r - 18, cx + icon_r + 18, cy + icon_r + 18],
        fill=(28, 42, 68),
        outline=(79, 140, 255),
        width=2,
    )
    body_w = int(icon_r * 1.15)
    body_h = int(icon_r * 0.78)
    draw.rounded_rectangle(
        [cx - body_w // 2 - 4, cy - body_h // 2, cx + body_w // 2 - 4, cy + body_h // 2],
        radius=8,
        fill=(96, 165, 250),
    )
    lens_x = cx + body_w // 2 - 2
    draw.polygon(
        [
            (lens_x, cy - body_h // 4),
            (lens_x + icon_r // 2, cy - body_h // 2 + 2),
            (lens_x + icon_r // 2, cy + body_h // 2 - 2),
            (lens_x, cy + body_h // 4),
        ],
        fill=(96, 165, 250),
    )

    title_font = _load_font(max(20, min(width, height) // 19))
    sub_font = _load_font(max(14, min(width, height) // 32))

    tb = draw.textbbox((0, 0), title, font=title_font)
    tw = tb[2] - tb[0]
    draw.text((cx - tw // 2, cy + icon_r + 36), title, font=title_font, fill=(235, 242, 255))

    sb = draw.textbbox((0, 0), subtitle, font=sub_font)
    sw = sb[2] - sb[0]
    draw.text((cx - sw // 2, cy + icon_r + 36 + (tb[3] - tb[1]) + 14), subtitle, font=sub_font, fill=(148, 163, 184))

    return np.asarray(img, dtype=np.uint8)


# ---------------------------------------------------------------------------
# Virtual Camera Manager
# ---------------------------------------------------------------------------


class VirtualCameraManager:
    """Pushes transformed phone video frames to OBS Virtual Camera / UnityCapture."""

    def __init__(self, effects: Any = None) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self.effects = effects
        self.width = 1280
        self.height = 720
        self.fps = 30
        self.backend = "obs"
        self.device_name = ""
        self.transform = VideoTransform()
        self.last_error = ""
        self.frames_sent = 0
        self.phone_connected = False
        self.video_paused = False
        self.phone_url_hint = ""
        self.test_pattern_until = 0.0
        self.has_viewers = False

        self._latest_jpeg: bytes | None = None
        self._latest_processed_jpeg: bytes | None = None
        self._latest_seq = 0
        self._last_frame_ts = 0.0
        self._cached_seq = -1
        self._cached_rgb: np.ndarray | None = None
        self._standby_cache: dict[tuple[int, int, str, str], np.ndarray] = {}

    def submit_jpeg(self, jpeg_bytes: bytes) -> None:
        with self._lock:
            self._latest_jpeg = jpeg_bytes
            self._latest_seq += 1
            self._last_frame_ts = time.monotonic()

    def clear_frame(self) -> None:
        with self._lock:
            self._latest_jpeg = None
            self._latest_seq += 1
            self._cached_rgb = None
            self._cached_seq = -1

    def get_transformed_jpeg(self, raw_jpeg: bytes | None = None, quality: int = 85) -> bytes:
        with self._lock:
            tf = VideoTransform(
                rotation=self.transform.rotation,
                mirror=self.transform.mirror,
                flip_v=self.transform.flip_v,
                fit_mode=self.transform.fit_mode,
            )
            data = raw_jpeg if raw_jpeg is not None else self._latest_jpeg
            w, h = self.width, self.height
            connected = self.phone_connected
            paused = self.video_paused
            hint = self.phone_url_hint

        if data is None or not connected or paused:
            title = "视频已暂停" if (connected and paused) else "等待手机连接..."
            subtitle = "请在手机端开启摄像头" if (connected and paused) else (hint or "扫描电脑控制台二维码连接")
            standby = self._get_standby(w, h, title, subtitle)
            return _encode_rgb_to_jpeg(standby, quality=82)

        if tf.is_identity() and self._latest_processed_jpeg is None:
            return data
        if self._latest_processed_jpeg is not None and self.effects is not None and self.effects.is_active():
            return self._latest_processed_jpeg

        rgb = _decode_jpeg_to_rgb(data)
        if rgb is None:
            return data
        return _encode_rgb_to_jpeg(_apply_orientation(rgb, tf), quality=quality)

    def _get_standby(self, w: int, h: int, title: str, subtitle: str) -> np.ndarray:
        key = (w, h, title, subtitle)
        cached = self._standby_cache.get(key)
        if cached is not None:
            return cached
        if len(self._standby_cache) > 6:
            self._standby_cache.clear()
        frame = build_standby_frame(w, h, title, subtitle)
        self._standby_cache[key] = frame
        return frame

    def start(
        self,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
        backend: str = "obs",
    ) -> tuple[bool, str]:
        if not HAS_PYVIRTUALCAM:
            self.last_error = "未安装 pyvirtualcam，请先运行 pip install pyvirtualcam"
            return False, self.last_error

        self.stop()

        self.width = max(320, min(2560, int(width)))
        self.height = max(240, min(2560, int(height)))
        self.fps = max(10, min(120, int(fps)))
        self.backend = backend or "obs"
        self.last_error = ""
        self.frames_sent = 0
        self._stop_event.clear()

        ready_event = threading.Event()
        start_result: dict[str, Any] = {"ok": False, "error": ""}

        def _worker() -> None:
            cam = None
            try:
                use_bgr = HAS_CV2
                pix_fmt = pyvirtualcam.PixelFormat.BGR if use_bgr else pyvirtualcam.PixelFormat.RGB
                kwargs: dict[str, Any] = {
                    "width": self.width,
                    "height": self.height,
                    "fps": self.fps,
                    "fmt": pix_fmt,
                    "backend": self.backend,
                }
                cam = pyvirtualcam.Camera(**kwargs)
                self.device_name = cam.device
                self._running = True
                start_result["ok"] = True
                ready_event.set()

                last_tf_sig: tuple[int, bool, bool, str] | None = None
                while not self._stop_event.is_set():
                    with self._lock:
                        seq = self._latest_seq
                        raw = self._latest_jpeg
                        connected = self.phone_connected
                        paused = self.video_paused
                        last_ts = self._last_frame_ts
                        hint = self.phone_url_hint
                        tf = VideoTransform(
                            rotation=self.transform.rotation,
                            mirror=self.transform.mirror,
                            flip_v=self.transform.flip_v,
                            fit_mode=self.transform.fit_mode,
                        )
                    tf_sig = (tf.rotation, tf.mirror, tf.flip_v, tf.fit_mode)
                    stale = (time.monotonic() - last_ts) > 3.0 if raw is not None else True

                    if time.monotonic() < self.test_pattern_until:
                        rgb_bar = self._build_test_pattern(self.width, self.height)
                        frame = np.ascontiguousarray(rgb_bar[:, :, ::-1]) if use_bgr else rgb_bar
                    elif raw is None or not connected or paused or stale:
                        if paused and connected:
                            title, subtitle = "视频已暂停", "在手机端或控制台点击恢复摄像头"
                        else:
                            title, subtitle = "等待手机连接...", (hint or "打开控制台扫描二维码即可使用")
                        rgb_standby = self._get_standby(self.width, self.height, title, subtitle)
                        frame = np.ascontiguousarray(rgb_standby[:, :, ::-1]) if use_bgr else rgb_standby
                    else:
                        effects_on = self.effects is not None and self.effects.is_active()
                        if effects_on or seq != self._cached_seq or tf_sig != last_tf_sig or self._cached_rgb is None:
                            if seq != self._cached_seq or tf_sig != last_tf_sig or self._cached_rgb is None:
                                decoded = _decode_jpeg_to_bgr(raw) if use_bgr else _decode_jpeg_to_rgb(raw)
                                if decoded is not None:
                                    oriented = _apply_orientation(decoded, tf)
                                    self._cached_rgb = fit_frame_to_canvas(
                                        oriented, self.width, self.height, tf.fit_mode
                                    )
                                    self._cached_seq = seq
                                    last_tf_sig = tf_sig
                        if self._cached_rgb is not None:
                            frame = self._cached_rgb
                            if effects_on:
                                bgr_in = frame if use_bgr else np.ascontiguousarray(frame[:, :, ::-1])
                                bgr_out = self.effects.process_bgr(bgr_in)
                                frame = bgr_out if use_bgr else np.ascontiguousarray(bgr_out[:, :, ::-1])
                                if self.has_viewers and (self.frames_sent % 2 == 0 or seq != getattr(self, "_last_enc_seq", -1)):
                                    self._last_enc_seq = seq
                                    rgb_for_jpg = bgr_out[:, :, ::-1] if use_bgr else frame
                                    self._latest_processed_jpeg = _encode_rgb_to_jpeg(rgb_for_jpg, quality=88)
                            else:
                                self._latest_processed_jpeg = None
                        else:
                            rgb_standby = self._get_standby(self.width, self.height, "等待画面...", hint)
                            frame = np.ascontiguousarray(rgb_standby[:, :, ::-1]) if use_bgr else rgb_standby

                    cam.send(frame)
                    self.frames_sent += 1
                    cam.sleep_until_next_frame()
            except Exception as exc:
                msg = str(exc)
                self.last_error = f"虚拟摄像头启动失败：{msg}"
                start_result["error"] = self.last_error
                ready_event.set()
            finally:
                self._running = False
                if cam is not None:
                    try:
                        cam.close()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_worker, name="VirtualCameraWorker", daemon=True)
        self._thread.start()
        ready_event.wait(timeout=4.0)
        if not start_result["ok"]:
            err = start_result["error"] or self.last_error or "虚拟摄像头初始化超时"
            return False, err
        return True, f"虚拟摄像头已启动：{self.device_name} ({self.width}x{self.height} @ {self.fps}fps)"

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None
        self._running = False

    def trigger_test_pattern(self, seconds: float = 6.0) -> None:
        self.test_pattern_until = time.monotonic() + max(1.0, float(seconds))

    def _build_test_pattern(self, w: int, h: int) -> np.ndarray:
        img = np.zeros((h, w, 3), dtype=np.uint8)
        colors = [
            (235, 235, 235),
            (235, 235, 16),
            (16, 235, 235),
            (16, 235, 16),
            (235, 16, 235),
            (235, 16, 16),
            (16, 16, 235),
        ]
        bw = max(1, w // len(colors))
        for i, col in enumerate(colors):
            x0 = i * bw
            x1 = w if i == len(colors) - 1 else (i + 1) * bw
            img[:, x0:x1] = col
        # Moving white indicator bar to prove real-time animation in QQ/WeChat/Feishu.
        bar_x = int((time.monotonic() * 240) % max(1, w - 40))
        img[h // 2 - 20 : h // 2 + 20, bar_x : bar_x + 40] = (255, 255, 255)
        pil_img = Image.fromarray(img, mode="RGB")
        draw = ImageDraw.Draw(pil_img)
        font = _load_font(max(22, min(w, h) // 16))
        label = f"PhoneLink OBS 彩条测试 {w}x{h}@{self.fps}fps"
        tb = draw.textbbox((0, 0), label, font=font)
        tw = tb[2] - tb[0]
        draw.rectangle([w // 2 - tw // 2 - 18, h // 2 + 44, w // 2 + tw // 2 + 18, h // 2 + 44 + (tb[3] - tb[1]) + 22], fill=(10, 15, 25))
        draw.text((w // 2 - tw // 2, h // 2 + 54), label, font=font, fill=(255, 255, 255))
        return np.asarray(pil_img, dtype=np.uint8)

    def status(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "pyvirtualcam_installed": HAS_PYVIRTUALCAM,
            "cv2_installed": HAS_CV2,
            "backend": self.backend,
            "device_name": self.device_name,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "frames_sent": self.frames_sent,
            "test_pattern_active": time.monotonic() < self.test_pattern_until,
            "last_error": self.last_error,
            "transform": self.transform.to_dict(),
            "backends": get_available_cam_backends(),
            "detected_cameras": detect_windows_cameras(),
            "obs_arch": detect_obs_arch_status(),
        }


# ---------------------------------------------------------------------------
# Virtual Microphone / Audio Router Manager
# ---------------------------------------------------------------------------


class _PcmJitterBuffer:
    """Thread-safe float32 mono ring buffer with drift trimming and smooth underruns."""

    def __init__(self, sample_rate: int = 48000, target_ms: int = 80) -> None:
        self.sample_rate = sample_rate
        self.target_samples = max(480, int(sample_rate * target_ms / 1000))
        self.max_samples = max(self.target_samples * 3, int(sample_rate * 0.28))
        self._buf = np.zeros(self.max_samples + sample_rate // 2, dtype=np.float32)
        self._cap = len(self._buf)
        self._read = 0
        self._write = 0
        self._count = 0
        self._primed = False
        self._last_sample = 0.0
        self._lock = threading.Lock()
        self.underruns = 0
        self.overruns = 0

    def set_target_ms(self, target_ms: int) -> None:
        target_ms = max(40, min(250, int(target_ms)))
        with self._lock:
            self.target_samples = max(480, int(self.sample_rate * target_ms / 1000))
            self.max_samples = max(self.target_samples * 3, int(self.sample_rate * 0.28))

    def clear(self) -> None:
        with self._lock:
            self._read = 0
            self._write = 0
            self._count = 0
            self._primed = False
            self._last_sample = 0.0

    def push(self, samples: np.ndarray) -> None:
        n = len(samples)
        if n == 0:
            return
        with self._lock:
            # Trim oldest samples if latency drifts above max_samples.
            if self._count + n > self.max_samples:
                keep_after = max(self.target_samples, self.max_samples // 2)
                drop = max(0, (self._count + n) - keep_after)
                if drop >= self._count:
                    self._read = 0
                    self._write = 0
                    self._count = 0
                else:
                    self._read = (self._read + drop) % self._cap
                    self._count -= drop
                self.overruns += 1
            if n >= self._cap:
                samples = samples[-self.target_samples :]
                n = len(samples)
                self._read = 0
                self._write = 0
                self._count = 0

            first = min(n, self._cap - self._write)
            self._buf[self._write : self._write + first] = samples[:first]
            rem = n - first
            if rem > 0:
                self._buf[:rem] = samples[first:]
            self._write = (self._write + n) % self._cap
            self._count += n
            # Fast re-prime threshold (35% of target) avoids choppy silence after brief jitter.
            if not self._primed and self._count >= int(self.target_samples * 0.35):
                self._primed = True

    def pop(self, frames: int) -> np.ndarray:
        out = np.zeros(frames, dtype=np.float32)
        with self._lock:
            if not self._primed:
                return out
            avail = self._count
            take = min(frames, avail)
            if take > 0:
                first = min(take, self._cap - self._read)
                out[:first] = self._buf[self._read : self._read + first]
                rem = take - first
                if rem > 0:
                    out[first:take] = self._buf[:rem]
                self._read = (self._read + take) % self._cap
                self._count -= take
                self._last_sample = float(out[take - 1])
            if take < frames:
                # Smooth fade-to-zero to eliminate clicks on Wi-Fi packet jitter.
                fade_len = min(frames - take, 96)
                if abs(self._last_sample) > 1e-5 and fade_len > 0:
                    out[take : take + fade_len] = np.linspace(
                        self._last_sample, 0.0, fade_len, endpoint=False, dtype=np.float32
                    )
                self._last_sample = 0.0
                self._primed = False
                self.underruns += 1
        return out

    def buffered_ms(self) -> float:
        with self._lock:
            return round(self._count / self.sample_rate * 1000.0, 1)


def _resample_mono(samples: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    if src_rate == dst_rate or len(samples) == 0:
        return samples
    dst_len = max(1, int(round(len(samples) * dst_rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
    x_new = np.linspace(0.0, 1.0, dst_len, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def _is_vb_cable_name(name: str) -> bool:
    low = name.lower()
    return "cable input" in low or "cable output" in low or "vb-audio" in low or "vbaudio" in low


def _is_netease_virtual_name(name: str) -> bool:
    low = name.lower()
    return "网易虚拟音频设备" in low or "netease" in low


def _is_voicemeeter_name(name: str) -> bool:
    return "voicemeeter" in name.lower()


def _is_virtual_audio_name(name: str) -> bool:
    low = name.lower()
    keywords = (
        "cable input",
        "cable output",
        "vb-audio",
        "vbaudio",
        "virtual audio",
        "虚拟音频",
        "voicemeeter",
        "blackhole",
        "scream",
        "soundflower",
        "hi-fi cable",
        "virtual cable",
    )
    return any(k in low for k in keywords)


def get_system_default_audio() -> dict[str, str]:
    if not HAS_SOUNDDEVICE:
        return {"input": "", "output": ""}
    res = {"input": "", "output": ""}
    try:
        in_dev = sd.query_devices(kind="input")
        if isinstance(in_dev, dict):
            res["input"] = str(in_dev.get("name") or "")
    except Exception:
        pass
    try:
        out_dev = sd.query_devices(kind="output")
        if isinstance(out_dev, dict):
            res["output"] = str(out_dev.get("name") or "")
    except Exception:
        pass
    return res


def _find_paired_virtual_input(out_name: str, host_api_name: str) -> tuple[int | None, str]:
    """Find matching virtual microphone capture endpoint on the same host API."""
    if not HAS_SOUNDDEVICE:
        return None, ""
    try:
        hostapis = sd.query_hostapis()
        devs = sd.query_devices()
    except Exception:
        return None, ""

    low_out = out_name.lower()
    want_tokens: list[str] = []
    if _is_vb_cable_name(out_name):
        # Match CABLE-A Input -> CABLE-A Output, or CABLE Input -> CABLE Output
        if "cable-a" in low_out:
            want_tokens = ["cable-a output"]
        elif "cable-b" in low_out:
            want_tokens = ["cable-b output"]
        elif "hi-fi" in low_out:
            want_tokens = ["hi-fi cable output"]
        else:
            want_tokens = ["cable output"]
    elif _is_voicemeeter_name(out_name):
        want_tokens = ["voicemeeter out"]
    elif _is_netease_virtual_name(out_name):
        want_tokens = ["网易虚拟音频设备"]
    elif "virtual audio" in low_out or "virtual cable" in low_out:
        want_tokens = ["virtual", "line 1"]

    if not want_tokens:
        return None, ""

    best: tuple[int | None, str] = (None, "")
    for idx, d in enumerate(devs):
        if int(d.get("max_input_channels") or 0) <= 0:
            continue
        iname = str(d.get("name") or "").strip()
        ilow = iname.lower()
        if not any(tok in ilow for tok in want_tokens):
            continue
        api = str(hostapis[int(d.get("hostapi") or 0)].get("name") or "")
        if host_api_name and api == host_api_name:
            return idx, iname
        if best[0] is None and "wdm-ks" not in api.lower():
            best = (idx, iname)
    return best


def verify_virtual_loopback(out_device_index: int | None = None) -> dict[str, Any]:
    """Play a short silent-to-speakers probe tone into a virtual output and verify real mic loopback."""
    if not HAS_SOUNDDEVICE:
        return {"ok": False, "tested": False, "message": "未安装 sounddevice", "input_name": "", "output_name": "", "measured_db": -180.0}

    outputs = list_audio_output_devices()
    chosen = None
    if out_device_index is not None:
        for d in outputs:
            if d["index"] == int(out_device_index):
                chosen = d
                break
    if chosen is None:
        for d in outputs:
            if d["is_vb_cable"] or d["is_voicemeeter"] or d["is_virtual"]:
                chosen = d
                break
    if chosen is None:
        return {
            "ok": False,
            "tested": False,
            "output_name": "",
            "input_name": "",
            "measured_db": -180.0,
            "message": "未检测到任何虚拟音频设备，请先安装 VB-Audio Virtual Cable。",
        }

    if not chosen["is_virtual"]:
        return {
            "ok": False,
            "tested": False,
            "output_name": chosen["name"],
            "input_name": "",
            "measured_db": -180.0,
            "message": "当前选择的是普通扬声器/耳机，不会作为系统麦克风输入。请安装并选择 VB-Cable 的「CABLE Input」。",
        }

    in_idx, in_name = _find_paired_virtual_input(chosen["name"], chosen["host_api"])
    if in_idx is None:
        return {
            "ok": False,
            "tested": False,
            "output_name": chosen["name"],
            "input_name": "",
            "measured_db": -180.0,
            "message": f"未找到与「{chosen['name']}」配对的虚拟麦克风输入端。",
        }

    try:
        hostapis = sd.query_hostapis()
        devs = sd.query_devices()
        # Build matching (in_idx, out_idx, api_name, sr) fallback pairs (WASAPI -> DirectSound -> MME).
        norm_out = chosen["name"].lower().replace(" ", "")[:24]
        pairs: list[tuple[int, int, str, int]] = [(in_idx, chosen["index"], chosen["host_api"], 48000 if "wasapi" in chosen["host_api"].lower() else int(chosen.get("default_samplerate") or 48000))]
        for api_pref in ("Windows WASAPI", "Windows DirectSound", "MME"):
            if api_pref == chosen["host_api"]:
                continue
            alt_out = None
            for idx_d, d in enumerate(devs):
                if int(d.get("max_output_channels") or 0) <= 0:
                    continue
                if str(hostapis[int(d.get("hostapi") or 0)].get("name") or "") != api_pref:
                    continue
                if str(d.get("name") or "").lower().replace(" ", "")[:24] == norm_out:
                    alt_out = idx_d
                    break
            if alt_out is not None:
                alt_in, _alt_in_name = _find_paired_virtual_input(chosen["name"], api_pref)
                if alt_in is not None:
                    alt_sr = 48000 if api_pref == "Windows WASAPI" else 48000
                    pairs.append((alt_in, alt_out, api_pref, alt_sr))

        last_exc: Exception | None = None
        for p_in, p_out, p_api, sr in pairs:
            if sr not in (44100, 48000):
                sr = 48000
            in_ch = min(2, max(1, int(devs[p_in].get("max_input_channels") or 1)))
            out_ch = min(2, max(1, int(devs[p_out].get("max_output_channels") or 1)))
            dur = 0.60
            t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
            tone = 0.45 * np.sin(2.0 * math.pi * 880.0 * t)
            out_buf = np.column_stack([tone] * out_ch) if out_ch > 1 else tone.reshape(-1, 1)
            try:
                rec = sd.playrec(out_buf, samplerate=sr, channels=in_ch, device=(p_in, p_out), dtype="float32")
                sd.wait()
            except Exception as exc:
                last_exc = exc
                continue
            start_offset = min(len(rec) // 2, int(sr * 0.18))
            tail = rec[start_offset:]
            rms = float(np.sqrt(np.mean(tail * tail) + 1e-18))
            db = round(max(-180.0, 20.0 * math.log10(rms)), 1)
            ok = db > -40.0
            if ok:
                msg = f"回环测试通过（{db} dB，{p_api} {sr}Hz）！QQ / 微信 / 飞书麦克风中选择「{in_name}」即可直接使用手机声音。"
            else:
                msg = (
                    f"实测无回环（{db} dB）：音频写入「{chosen['name']}」后无法到达「{in_name}」，"
                    "QQ / 微信 / 飞书将收不到声音！若已安装 VB-Cable，请确保选中的是「CABLE Input (VB-Audio Virtual Cable)」且录音端未静音。"
                )
            return {
                "ok": ok,
                "tested": True,
                "output_name": chosen["name"],
                "input_name": in_name,
                "measured_db": db,
                "host_api": p_api,
                "sample_rate": sr,
                "message": msg,
            }
        raise RuntimeError(str(last_exc) if last_exc else "回环测试未能打开音频流")
    except Exception as exc:
        return {
            "ok": False,
            "tested": False,
            "output_name": chosen["name"],
            "input_name": in_name,
            "measured_db": -180.0,
            "message": f"回环测试异常：{exc}",
        }


def list_audio_output_devices() -> list[dict[str, Any]]:
    """List Windows playback devices, deduplicating across host APIs."""
    if not HAS_SOUNDDEVICE:
        return []
    try:
        hostapis = sd.query_hostapis()
        raw_devices = sd.query_devices()
    except Exception:
        return []

    # Prefer WASAPI (native 48kHz exact unity gain & lowest latency) -> DirectSound -> MME.
    api_rank = {
        "Windows WASAPI": 0,
        "Windows DirectSound": 1,
        "MME": 2,
        "Windows WDM-KS": 3,
    }
    best_by_name: dict[str, dict[str, Any]] = {}

    for idx, dev in enumerate(raw_devices):
        max_out = int(dev.get("max_output_channels") or 0)
        if max_out <= 0:
            continue
        name = str(dev.get("name") or "").strip()
        if not name or name.lower() == "microsoft 声音映射器 - output" or "sound mapper" in name.lower():
            continue
        if "主声音驱动程序" in name or "primary sound driver" in name.lower():
            continue
        host_idx = int(dev.get("hostapi") or 0)
        host_name = str(hostapis[host_idx].get("name") or "") if host_idx < len(hostapis) else ""
        if "wdm-ks" in host_name.lower():
            continue

        rank = api_rank.get(host_name, 5)
        is_virtual = _is_virtual_audio_name(name)
        is_cable = _is_vb_cable_name(name) and "input" in name.lower()
        is_voicemeeter = _is_voicemeeter_name(name)
        is_netease = _is_netease_virtual_name(name)
        loopback_capable = bool(is_cable or is_voicemeeter)
        # MME truncates Windows device names at 31 chars; dedup on normalized prefix.
        norm_key = name.lower().replace(" ", "")[:26]

        if is_cable:
            tag = "原生推荐·真回环"
        elif is_voicemeeter:
            tag = "虚拟混音·支持回环"
        elif is_netease:
            tag = "无系统回环·不推荐"
        elif is_virtual:
            tag = "虚拟音频设备"
        else:
            tag = "扬声器/耳机"

        entry = {
            "index": idx,
            "name": name,
            "host_api": host_name,
            "rank": rank,
            "channels": min(2, max_out),
            "default_samplerate": int(round(float(dev.get("default_samplerate") or 48000))),
            "is_virtual": is_virtual,
            "is_vb_cable": is_cable,
            "is_voicemeeter": is_voicemeeter,
            "is_netease": is_netease,
            "loopback_capable": loopback_capable,
            "tag": tag,
        }
        prev = best_by_name.get(norm_key)
        if prev is None or rank < prev["rank"]:
            best_by_name[norm_key] = entry

    items = list(best_by_name.values())
    items.sort(
        key=lambda d: (
            0 if d["is_vb_cable"] else (1 if d["is_voicemeeter"] else (2 if (d["is_virtual"] and not d["is_netease"]) else (3 if d["is_netease"] else 4))),
            d["name"],
        )
    )
    for item in items:
        item.pop("rank", None)
    return items


def list_audio_input_devices() -> list[dict[str, Any]]:
    """Detect virtual microphone capture devices (skipping WDM-KS raw endpoints)."""
    if not HAS_SOUNDDEVICE:
        return []
    try:
        hostapis = sd.query_hostapis()
        raw_devices = sd.query_devices()
    except Exception:
        return []
    api_rank = {"Windows WASAPI": 0, "Windows DirectSound": 1, "MME": 2}
    best_by_key: dict[str, dict[str, Any]] = {}
    for idx, dev in enumerate(raw_devices):
        if int(dev.get("max_input_channels") or 0) <= 0:
            continue
        host_idx = int(dev.get("hostapi") or 0)
        host_name = str(hostapis[host_idx].get("name") or "") if host_idx < len(hostapis) else ""
        if "wdm-ks" in host_name.lower():
            continue
        name = str(dev.get("name") or "").strip()
        if not name or not _is_virtual_audio_name(name):
            continue
        norm = name.lower().replace(" ", "")[:26]
        rank = api_rank.get(host_name, 5)
        prev = best_by_key.get(norm)
        if prev is None or rank < prev["rank"]:
            is_cable = "cable output" in name.lower() or ("vb-audio" in name.lower() and "output" in name.lower())
            best_by_key[norm] = {
                "index": idx,
                "name": name,
                "host_api": host_name,
                "rank": rank,
                "is_vb_cable": is_cable,
                "is_voicemeeter": _is_voicemeeter_name(name),
                "is_netease": _is_netease_virtual_name(name),
            }
    found = list(best_by_key.values())
    found.sort(key=lambda d: (0 if d["is_vb_cable"] else (1 if d["is_voicemeeter"] else 2), d["name"]))
    for d in found:
        d.pop("rank", None)
    return found


class VirtualAudioManager:
    """Routes phone PCM audio into a virtual mic loopback cable and/or local monitor."""

    INTERNAL_RATE = 48000

    def __init__(self) -> None:
        self._virtual_buf = _PcmJitterBuffer(self.INTERNAL_RATE, target_ms=60)
        self._monitor_buf = _PcmJitterBuffer(self.INTERNAL_RATE, target_ms=60)
        self._lock = threading.Lock()

        self._virtual_stream: Any = None
        self._monitor_stream: Any = None
        self.virtual_device_index: int | None = None
        self.virtual_device_name = ""
        self.monitor_device_index: int | None = None
        self.monitor_device_name = ""

        self.virtual_running = False
        self.monitor_running = False
        self.last_error = ""
        self.last_loopback_result: dict[str, Any] | None = None

        self.gain = 1.0
        self.monitor_gain = 0.65
        self.muted = False
        self.noise_gate_db = -60.0  # -60 disables practically
        self.jitter_ms = 60

        self.input_rms_db = -96.0
        self.input_peak_db = -96.0
        self.clipping = False
        self.packets_received = 0
        self.phone_sample_rate = 48000
        self._gate_env = 1.0

    def push_pcm16(self, pcm_bytes: bytes, sample_rate: int = 48000) -> None:
        if len(pcm_bytes) < 2:
            return
        if len(pcm_bytes) % 2 == 1:
            pcm_bytes = pcm_bytes[:-1]
        samples = np.frombuffer(pcm_bytes, dtype="<i2").astype(np.float32) / 32768.0
        sample_rate = int(sample_rate) if 8000 <= int(sample_rate) <= 96000 else self.INTERNAL_RATE
        self.phone_sample_rate = sample_rate
        if sample_rate != self.INTERNAL_RATE:
            samples = _resample_mono(samples, sample_rate, self.INTERNAL_RATE)

        # Compute live meter before muting output so user sees mic signal even when muted.
        rms = float(np.sqrt(np.mean(samples * samples) + 1e-12))
        peak = float(np.max(np.abs(samples)) + 1e-12)
        rms_db = max(-96.0, 20.0 * math.log10(rms))
        peak_db = max(-96.0, 20.0 * math.log10(peak))
        self.input_rms_db = round(0.65 * self.input_rms_db + 0.35 * rms_db, 1)
        self.input_peak_db = round(peak_db, 1)
        self.clipping = peak >= 0.985
        self.packets_received += 1

        if self.muted:
            return

        # Smooth noise gate (only active when threshold > -59 dB)
        if self.noise_gate_db > -59.0:
            target_env = 1.0 if rms_db >= self.noise_gate_db else 0.0
            coeff = 0.45 if target_env > self._gate_env else 0.08
            self._gate_env = self._gate_env + coeff * (target_env - self._gate_env)
            if self._gate_env < 0.01:
                samples = np.zeros_like(samples)
            else:
                samples = samples * self._gate_env
        else:
            self._gate_env = 1.0

        # Apply virtual mic gain with gentle soft-limiter.
        gained = np.tanh(samples * float(self.gain)).astype(np.float32) if self.gain > 1.05 else np.clip(samples * float(self.gain), -0.99, 0.99)
        if self.virtual_running:
            self._virtual_buf.push(gained)
        if self.monitor_running:
            mon = np.clip(samples * float(self.monitor_gain), -0.99, 0.99).astype(np.float32)
            self._monitor_buf.push(mon)

    def play_test_tone(self) -> tuple[bool, str]:
        """Inject a short two-note chime into active outputs to verify routing."""
        if not (self.virtual_running or self.monitor_running):
            return False, "请先启动虚拟麦克风输出或开启本地监听"
        sr = self.INTERNAL_RATE
        t1 = np.linspace(0, 0.22, int(sr * 0.22), endpoint=False, dtype=np.float32)
        t2 = np.linspace(0, 0.30, int(sr * 0.30), endpoint=False, dtype=np.float32)
        env1 = np.sin(np.linspace(0, math.pi, len(t1), dtype=np.float32))
        env2 = np.sin(np.linspace(0, math.pi, len(t2), dtype=np.float32))
        chime = np.concatenate(
            [
                0.35 * np.sin(2.0 * math.pi * 523.25 * t1) * env1,
                np.zeros(int(sr * 0.04), dtype=np.float32),
                0.35 * np.sin(2.0 * math.pi * 659.25 * t2) * env2,
            ]
        ).astype(np.float32)
        if self.virtual_running:
            self._virtual_buf.push(chime)
        if self.monitor_running:
            self._monitor_buf.push(chime * 0.6)
        self.input_rms_db = -12.0
        return True, "已发送测试提示音"

    def set_jitter_ms(self, jitter_ms: int) -> None:
        self.jitter_ms = max(40, min(250, int(jitter_ms)))
        self._virtual_buf.set_target_ms(self.jitter_ms)
        self._monitor_buf.set_target_ms(self.jitter_ms)

    def _open_output_stream(
        self,
        device_index: int,
        buffer: _PcmJitterBuffer,
    ) -> tuple[Any, str, int]:
        dev_info = sd.query_devices(device_index)
        dev_name = str(dev_info.get("name") or f"Device #{device_index}")
        channels = min(2, max(1, int(dev_info.get("max_output_channels") or 1)))
        dev_sr = int(round(float(dev_info.get("default_samplerate") or self.INTERNAL_RATE)))

        # Try 48kHz first; fallback to device default sample rate if host API requires it.
        candidate_rates = [self.INTERNAL_RATE]
        if dev_sr != self.INTERNAL_RATE:
            candidate_rates.append(dev_sr)

        # Build fallback list: preferred device index first, then matching DirectSound / MME entry.
        candidate_devices: list[int] = [device_index]
        try:
            all_devs = sd.query_devices()
            apis = sd.query_hostapis()
            norm_prefix = dev_name.lower().replace(" ", "")[:24]
            for alt_idx, alt in enumerate(all_devs):
                if alt_idx == device_index or int(alt.get("max_output_channels") or 0) <= 0:
                    continue
                alt_api = str(apis[int(alt.get("hostapi") or 0)].get("name") or "")
                if "wdm-ks" in alt_api.lower():
                    continue
                if str(alt.get("name") or "").lower().replace(" ", "")[:24] == norm_prefix:
                    candidate_devices.append(alt_idx)
        except Exception:
            pass

        last_exc: Exception | None = None
        for cand_idx in candidate_devices:
            try:
                c_info = sd.query_devices(cand_idx)
                c_ch = min(2, max(1, int(c_info.get("max_output_channels") or 1)))
                c_sr = int(round(float(c_info.get("default_samplerate") or self.INTERNAL_RATE)))
                c_name = str(c_info.get("name") or dev_name)
                rates = [self.INTERNAL_RATE] + ([c_sr] if c_sr != self.INTERNAL_RATE else [])
            except Exception as exc:
                last_exc = exc
                continue

            for sr in rates:
                def _make_cb(target_sr: int):
                    def _callback(outdata: np.ndarray, frames: int, _time: Any, _status: Any) -> None:
                        if target_sr == self.INTERNAL_RATE:
                            mono = buffer.pop(frames)
                        else:
                            need = max(1, int(round(frames * self.INTERNAL_RATE / target_sr)))
                            raw_mono = buffer.pop(need)
                            mono = _resample_mono(raw_mono, self.INTERNAL_RATE, target_sr)
                            if len(mono) < frames:
                                mono = np.pad(mono, (0, frames - len(mono)))
                            elif len(mono) > frames:
                                mono = mono[:frames]
                        outdata[:, 0] = mono
                        if outdata.shape[1] > 1:
                            outdata[:, 1] = mono
                    return _callback

                try:
                    stream = sd.OutputStream(
                        device=cand_idx,
                        samplerate=sr,
                        channels=c_ch,
                        dtype="float32",
                        blocksize=480 if sr == 48000 else 441,
                        latency="low",
                        callback=_make_cb(sr),
                    )
                    stream.start()
                    return stream, c_name, sr
                except Exception as exc:
                    last_exc = exc
                    continue
        raise RuntimeError(str(last_exc) if last_exc else "无法打开音频输出设备")

    def start_virtual(self, device_index: int | None = None) -> tuple[bool, str]:
        if not HAS_SOUNDDEVICE:
            self.last_error = "未安装 sounddevice，请先运行 pip install sounddevice"
            return False, self.last_error

        self.stop_virtual()
        devices = list_audio_output_devices()
        if not devices:
            self.last_error = "未检测到可用的音频输出设备"
            return False, self.last_error

        chosen = None
        if device_index is not None:
            for d in devices:
                if d["index"] == int(device_index):
                    chosen = d
                    break
        if chosen is None:
            # Auto-pick true loopback drivers first (VB-Cable -> Voicemeeter -> other virtual).
            for d in devices:
                if d["is_vb_cable"] or d.get("is_voicemeeter") or d["is_virtual"]:
                    chosen = d
                    break
        if chosen is None:
            chosen = devices[0]

        try:
            self._virtual_buf.clear()
            stream, name, sr = self._open_output_stream(chosen["index"], self._virtual_buf)
            with self._lock:
                self._virtual_stream = stream
                self.virtual_device_index = chosen["index"]
                self.virtual_device_name = name
                self.virtual_running = True
                self.last_error = ""
            return True, f"虚拟麦克风输出已启动：{name} ({sr}Hz)"
        except Exception as exc:
            self.last_error = f"音频输出启动失败：{exc}"
            return False, self.last_error

    def stop_virtual(self) -> None:
        with self._lock:
            stream = self._virtual_stream
            self._virtual_stream = None
            self.virtual_running = False
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        self._virtual_buf.clear()

    def start_monitor(self, device_index: int | None = None) -> tuple[bool, str]:
        if not HAS_SOUNDDEVICE:
            return False, "未安装 sounddevice"
        self.stop_monitor()
        devices = list_audio_output_devices()
        if not devices:
            return False, "未检测到可用的监听输出设备"
        chosen = None
        if device_index is not None:
            for d in devices:
                if d["index"] == int(device_index):
                    chosen = d
                    break
        if chosen is None:
            # Prefer physical speaker/headphones for monitoring to avoid feedback loops.
            for d in devices:
                if not d["is_virtual"]:
                    chosen = d
                    break
        if chosen is None:
            chosen = devices[0]
        try:
            self._monitor_buf.clear()
            stream, name, _sr = self._open_output_stream(chosen["index"], self._monitor_buf)
            with self._lock:
                self._monitor_stream = stream
                self.monitor_device_index = chosen["index"]
                self.monitor_device_name = name
                self.monitor_running = True
            return True, f"本地监听已开启：{name}"
        except Exception as exc:
            return False, f"本地监听启动失败：{exc}"

    def stop_monitor(self) -> None:
        with self._lock:
            stream = self._monitor_stream
            self._monitor_stream = None
            self.monitor_running = False
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        self._monitor_buf.clear()

    def stop_all(self) -> None:
        self.stop_virtual()
        self.stop_monitor()

    def decay_meter_if_idle(self) -> None:
        if self.input_rms_db > -96.0:
            self.input_rms_db = round(max(-96.0, self.input_rms_db - 4.0), 1)

    def status(self) -> dict[str, Any]:
        return {
            "sounddevice_installed": HAS_SOUNDDEVICE,
            "virtual_running": self.virtual_running,
            "virtual_device_index": self.virtual_device_index,
            "virtual_device_name": self.virtual_device_name,
            "monitor_running": self.monitor_running,
            "monitor_device_index": self.monitor_device_index,
            "monitor_device_name": self.monitor_device_name,
            "gain": round(self.gain, 2),
            "monitor_gain": round(self.monitor_gain, 2),
            "muted": self.muted,
            "noise_gate_db": round(self.noise_gate_db, 1),
            "jitter_ms": self.jitter_ms,
            "buffered_ms": self._virtual_buf.buffered_ms(),
            "underruns": self._virtual_buf.underruns,
            "overruns": self._virtual_buf.overruns,
            "input_rms_db": self.input_rms_db,
            "input_peak_db": self.input_peak_db,
            "clipping": self.clipping,
            "phone_sample_rate": self.phone_sample_rate,
            "packets_received": self.packets_received,
            "last_error": self.last_error,
            "last_loopback_result": self.last_loopback_result,
            "output_devices": list_audio_output_devices(),
            "virtual_input_devices": list_audio_input_devices(),
            "system_defaults": get_system_default_audio(),
        }
