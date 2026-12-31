"""Real-time beauty filter & virtual background processor (ONNX AI + OpenCV fast path)."""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

try:
    import cv2  # type: ignore

    HAS_CV2 = True
except Exception:
    cv2 = None
    HAS_CV2 = False

try:
    import onnxruntime as ort  # type: ignore

    HAS_ORT = True
except Exception:
    ort = None
    HAS_ORT = False


BEAUTY_PRESETS: dict[str, dict[str, Any]] = {
    "off": {"enabled": False, "smooth": 0, "whiten": 0, "rosy": 0, "brightness": 0, "contrast": 0, "sharpen": 0},
    "natural": {"enabled": True, "smooth": 38, "whiten": 18, "rosy": 14, "brightness": 4, "contrast": 4, "sharpen": 20},
    "fresh": {"enabled": True, "smooth": 58, "whiten": 28, "rosy": 22, "brightness": 8, "contrast": 6, "sharpen": 24},
    "bright": {"enabled": True, "smooth": 45, "whiten": 42, "rosy": 16, "brightness": 12, "contrast": 10, "sharpen": 28},
}


@dataclass
class BeautyConfig:
    enabled: bool = False
    preset: str = "off"
    smooth: int = 38       # 0..100
    whiten: int = 18       # 0..100
    rosy: int = 14         # 0..100
    brightness: int = 0    # -40..40
    contrast: int = 0      # -30..30
    sharpen: int = 20      # 0..100

    def normalize(self) -> None:
        self.enabled = bool(self.enabled)
        self.smooth = max(0, min(100, int(self.smooth)))
        self.whiten = max(0, min(100, int(self.whiten)))
        self.rosy = max(0, min(100, int(self.rosy)))
        self.brightness = max(-40, min(40, int(self.brightness)))
        self.contrast = max(-30, min(30, int(self.contrast)))
        self.sharpen = max(0, min(100, int(self.sharpen)))


@dataclass
class BackgroundConfig:
    mode: str = "none"              # none | blur | color | preset | custom
    blur_strength: int = 31         # 9..65 odd kernel size
    color_hex: str = "#16324f"
    preset_id: str = "studio_dark"  # studio_dark | soft_office | warm_bokeh
    custom_file: str = ""
    edge_smooth: int = 7            # 1..15

    def normalize(self) -> None:
        if self.mode not in ("none", "blur", "color", "preset", "custom"):
            self.mode = "none"
        bs = max(9, min(65, int(self.blur_strength)))
        self.blur_strength = bs if bs % 2 == 1 else bs + 1
        c = str(self.color_hex or "#16324f").strip()
        if not (len(c) == 7 and c.startswith("#")):
            c = "#16324f"
        self.color_hex = c.lower()
        if self.preset_id not in ("studio_dark", "soft_office", "warm_bokeh"):
            self.preset_id = "studio_dark"
        self.edge_smooth = max(1, min(15, int(self.edge_smooth)))


def _hex_to_bgr(hex_str: str) -> tuple[int, int, int]:
    try:
        h = hex_str.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return (b, g, r)
    except Exception:
        return (79, 50, 22)


def _generate_preset_bg_bgr(preset_id: str, w: int, h: int) -> np.ndarray:
    """Create crisp studio bokeh backgrounds procedurally (zero external assets)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(1.0, w - 1.0)
    ny = yy / max(1.0, h - 1.0)

    if preset_id == "soft_office":
        # Bright modern minimalist office depth gradient + window light glow
        r = 195 + 32 * (1.0 - ny) + 18 * np.exp(-((nx - 0.82) ** 2 + (ny - 0.25) ** 2) / 0.14)
        g = 205 + 26 * (1.0 - ny) + 16 * np.exp(-((nx - 0.82) ** 2 + (ny - 0.25) ** 2) / 0.14)
        b = 220 + 18 * (1.0 - ny) + 10 * np.exp(-((nx - 0.2) ** 2 + (ny - 0.6) ** 2) / 0.25)
        img = np.stack([b, g, r], axis=-1)
        # Subtle architectural window panes blurred
        if HAS_CV2:
            overlay = img.copy()
            cv2.rectangle(overlay, (int(w * 0.68), int(h * 0.08)), (int(w * 0.94), int(h * 0.62)), (242, 245, 250), -1)
            cv2.rectangle(overlay, (int(w * 0.06), int(h * 0.18)), (int(w * 0.34), int(h * 0.56)), (178, 188, 204), -1)
            cv2.line(overlay, (int(w * 0.81), int(h * 0.08)), (int(w * 0.81), int(h * 0.62)), (192, 202, 218), max(4, w // 90))
            cv2.line(overlay, (int(w * 0.0), int(h * 0.72)), (w, int(h * 0.72)), (158, 168, 184), max(6, h // 40))
            img = cv2.GaussianBlur(overlay, (0, 0), sigmaX=max(18.0, w / 38.0))
        return np.clip(img, 0, 255).astype(np.uint8)

    if preset_id == "warm_bokeh":
        # Warm evening cafe/living-room bokeh lights
        b = 28 + 26 * (1.0 - ny)
        g = 38 + 38 * (1.0 - ny)
        r = 56 + 52 * (1.0 - ny)
        img = np.stack([b, g, r], axis=-1)
        spots = [
            (0.18, 0.28, 0.08, (110, 185, 245)),
            (0.32, 0.18, 0.05, (90, 155, 225)),
            (0.76, 0.24, 0.09, (125, 200, 252)),
            (0.86, 0.52, 0.06, (95, 160, 235)),
            (0.12, 0.64, 0.07, (105, 175, 240)),
            (0.62, 0.38, 0.04, (140, 210, 255)),
        ]
        for sx, sy, sr, col in spots:
            glow = np.exp(-((nx - sx) ** 2 + ((ny - sy) * h / max(1.0, w)) ** 2) / (sr * sr))
            for ch in range(3):
                img[:, :, ch] += glow * col[ch] * 0.68
        return np.clip(img, 0, 255).astype(np.uint8)

    # Default: studio_dark (crisp dark tech gradient with dual subtle rim lights)
    blue_glow = np.exp(-((nx - 0.16) ** 2 + (ny - 0.22) ** 2) / 0.18)
    cyan_glow = np.exp(-((nx - 0.86) ** 2 + (ny - 0.72) ** 2) / 0.22)
    b = 34 + 20 * (1.0 - ny) + 92 * blue_glow + 84 * cyan_glow
    g = 22 + 12 * (1.0 - ny) + 46 * blue_glow + 62 * cyan_glow
    r = 16 + 8 * (1.0 - ny) + 22 * blue_glow + 20 * cyan_glow
    return np.clip(np.stack([b, g, r], axis=-1), 0, 255).astype(np.uint8)


class _OnnxSelfieSegmenter:
    """Runs selfie segmentation ONNX model (supports both MediaPipe-converted & PP-HumanSeg/MODNet shapes)."""

    def __init__(self, model_path: Path) -> None:
        self.model_path = model_path
        self.session: Any = None
        self.input_name = ""
        self.input_shape: list[Any] = []
        self.nchw = True
        self.in_h = 256
        self.in_w = 256
        self.ready = False
        self.error = ""
        self._init_session()

    def _init_session(self) -> None:
        if not HAS_ORT:
            self.error = "未安装 onnxruntime"
            return
        if not self.model_path.exists():
            self.error = f"缺少模型文件：{self.model_path.name}"
            return
        try:
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self.session = ort.InferenceSession(
                str(self.model_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            inp = self.session.get_inputs()[0]
            self.input_name = inp.name
            shape = list(inp.shape)
            self.input_shape = shape
            # Detect NHWC [1, H, W, 3] vs NCHW [1, 3, H, W]
            if len(shape) == 4 and (shape[-1] == 3 or (isinstance(shape[-1], int) and shape[-1] == 3)):
                self.nchw = False
                self.in_h = int(shape[1]) if isinstance(shape[1], int) and shape[1] > 0 else 256
                self.in_w = int(shape[2]) if isinstance(shape[2], int) and shape[2] > 0 else 256
            else:
                self.nchw = True
                self.in_h = int(shape[2]) if len(shape) == 4 and isinstance(shape[2], int) and shape[2] > 0 else 256
                self.in_w = int(shape[3]) if len(shape) == 4 and isinstance(shape[3], int) and shape[3] > 0 else 256
            self.ready = True
        except Exception as exc:
            self.error = str(exc)

    def predict_mask(self, bgr: np.ndarray) -> np.ndarray | None:
        if not self.ready or not HAS_CV2 or self.session is None:
            return None
        try:
            rgb_small = cv2.cvtColor(
                cv2.resize(bgr, (self.in_w, self.in_h), interpolation=cv2.INTER_LINEAR),
                cv2.COLOR_BGR2RGB,
            ).astype(np.float32) / 255.0
            if self.nchw:
                inp = np.transpose(rgb_small, (2, 0, 1))[None, ...]
            else:
                inp = rgb_small[None, ...]
            outputs = self.session.run(None, {self.input_name: inp})
            raw = np.asarray(outputs[0], dtype=np.float32)
            # Handle common output shapes: [1,H,W,1], [1,1,H,W], [1,2,H,W], [1,H,W,2], [1,H,W]
            if raw.ndim == 4:
                if raw.shape[1] == 1:
                    mask = raw[0, 0]
                elif raw.shape[-1] == 1:
                    mask = raw[0, :, :, 0]
                elif raw.shape[1] == 2:
                    # softmax channel 1 = foreground
                    logits = raw[0]
                    ex = np.exp(logits - np.max(logits, axis=0, keepdims=True))
                    mask = ex[1] / np.sum(ex, axis=0)
                elif raw.shape[-1] == 2:
                    logits = raw[0]
                    ex = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
                    mask = ex[:, :, 1] / np.sum(ex, axis=-1)
                else:
                    mask = raw[0, 0]
            elif raw.ndim == 3:
                mask = raw[0]
            else:
                mask = raw
            # Apply sigmoid if logits range outside [0, 1]
            if float(mask.min()) < -0.05 or float(mask.max()) > 1.05:
                mask = 1.0 / (1.0 + np.exp(-np.clip(mask, -20.0, 20.0)))
            return np.clip(mask, 0.0, 1.0).astype(np.float32)
        except Exception:
            return None


class VideoEffectsProcessor:
    """Thread-safe real-time Beauty + Virtual Background processor (works in BGR)."""

    def __init__(self, data_dir: Path) -> None:
        self._lock = threading.Lock()
        self.bg_dir = data_dir / "backgrounds"
        self.model_dir = data_dir / "models"
        self.bg_dir.mkdir(parents=True, exist_ok=True)
        self.model_dir.mkdir(parents=True, exist_ok=True)

        self.beauty = BeautyConfig()
        self.background = BackgroundConfig()

        self.model_path = self.model_dir / "selfie_segmenter.onnx"
        self._segmenter = _OnnxSelfieSegmenter(self.model_path)

        self._prev_mask: np.ndarray | None = None
        self._last_seg_ts = 0.0
        self._bg_cache: dict[tuple[str, str, int, int], np.ndarray] = {}
        self._last_whiten_lut_val = -1
        self._whiten_lut: np.ndarray | None = None
        self._last_proc_ms = 0.0

    def reload_model(self) -> bool:
        with self._lock:
            self._segmenter = _OnnxSelfieSegmenter(self.model_path)
            self._prev_mask = None
            return self._segmenter.ready

    def is_active(self) -> bool:
        with self._lock:
            return bool(self.beauty.enabled or self.background.mode != "none")

    def apply_beauty_patch(self, patch: dict[str, Any]) -> None:
        with self._lock:
            preset = patch.get("preset")
            if preset in BEAUTY_PRESETS:
                self.beauty.preset = preset
                for k, v in BEAUTY_PRESETS[preset].items():
                    setattr(self.beauty, k, v)
            for key in ("enabled", "smooth", "whiten", "rosy", "brightness", "contrast", "sharpen"):
                if key in patch:
                    setattr(self.beauty, key, patch[key])
                    if key != "enabled":
                        self.beauty.preset = "custom"
            self.beauty.normalize()

    def apply_background_patch(self, patch: dict[str, Any]) -> None:
        with self._lock:
            for key in ("mode", "blur_strength", "color_hex", "preset_id", "custom_file", "edge_smooth"):
                if key in patch:
                    setattr(self.background, key, patch[key])
            self.background.normalize()
            self._bg_cache.clear()

    def list_custom_backgrounds(self) -> list[str]:
        exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        if not self.bg_dir.exists():
            return []
        files = [f.name for f in self.bg_dir.iterdir() if f.is_file() and f.suffix.lower() in exts]
        files.sort()
        return files

    def _get_bg_image(self, bg_cfg: BackgroundConfig, w: int, h: int) -> np.ndarray | None:
        if bg_cfg.mode == "color":
            key = ("color", bg_cfg.color_hex, w, h)
            cached = self._bg_cache.get(key)
            if cached is None:
                bgr = _hex_to_bgr(bg_cfg.color_hex)
                cached = np.full((h, w, 3), bgr, dtype=np.uint8)
                self._bg_cache[key] = cached
            return cached

        if bg_cfg.mode == "preset":
            key = ("preset", bg_cfg.preset_id, w, h)
            cached = self._bg_cache.get(key)
            if cached is None:
                cached = _generate_preset_bg_bgr(bg_cfg.preset_id, w, h)
                self._bg_cache[key] = cached
            return cached

        if bg_cfg.mode == "custom" and bg_cfg.custom_file:
            key = ("custom", bg_cfg.custom_file, w, h)
            cached = self._bg_cache.get(key)
            if cached is None:
                fp = self.bg_dir / Path(bg_cfg.custom_file).name
                if not fp.exists():
                    return None
                try:
                    with Image.open(fp) as im:
                        rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
                    bgr = rgb[:, :, ::-1]
                    sh, sw = bgr.shape[:2]
                    src_r = sw / max(1, sh)
                    dst_r = w / max(1, h)
                    if src_r > dst_r:
                        nw = max(1, int(round(sh * dst_r)))
                        x0 = (sw - nw) // 2
                        bgr = bgr[:, x0 : x0 + nw]
                    else:
                        nh = max(1, int(round(sw / dst_r)))
                        y0 = (sh - nh) // 2
                        bgr = bgr[y0 : y0 + nh, :]
                    if HAS_CV2:
                        cached = cv2.resize(bgr, (w, h), interpolation=cv2.INTER_LINEAR)
                    else:
                        cached = np.asarray(Image.fromarray(bgr[:, :, ::-1]).resize((w, h)), dtype=np.uint8)[:, :, ::-1]
                    self._bg_cache[key] = cached
                except Exception:
                    return None
            return cached
        return None

    def _compute_skin_mask(self, bgr_half: np.ndarray) -> np.ndarray:
        ycrcb = cv2.cvtColor(bgr_half, cv2.COLOR_BGR2YCrCb)
        # Broad natural skin range across lighting conditions.
        mask = cv2.inRange(ycrcb, (35, 130, 74), (255, 178, 132))
        mask = cv2.GaussianBlur(mask, (9, 9), 0).astype(np.float32) / 255.0
        return mask

    def _get_whiten_lut(self, whiten_pct: int) -> np.ndarray:
        if self._whiten_lut is None or self._last_whiten_lut_val != whiten_pct:
            gamma = max(0.62, 1.0 - (whiten_pct / 100.0) * 0.34)
            x = np.arange(256, dtype=np.float32) / 255.0
            lut = np.clip((x ** gamma) * 255.0, 0, 255).astype(np.uint8)
            self._whiten_lut = lut
            self._last_whiten_lut_val = whiten_pct
        return self._whiten_lut

    def _apply_beauty(self, bgr: np.ndarray, cfg: BeautyConfig) -> np.ndarray:
        if not HAS_CV2 or not cfg.enabled:
            return bgr
        out = bgr
        h, w = out.shape[:2]

        if cfg.smooth > 0 or cfg.whiten > 0 or cfg.rosy > 0:
            # Fast half-res skin mask + quarter-res bilateral filter + C++ blendLinear!
            small_w, small_h = max(160, w // 3), max(90, h // 3)
            small = cv2.resize(out, (small_w, small_h), interpolation=cv2.INTER_AREA)
            skin_mask_s = self._compute_skin_mask(small)
            alpha_s = skin_mask_s

            processed = out
            if cfg.smooth > 0:
                sigma = 24.0 + cfg.smooth * 0.52
                smoothed_s = cv2.bilateralFilter(small, d=5, sigmaColor=sigma, sigmaSpace=sigma * 0.55)
                smoothed = cv2.resize(smoothed_s, (w, h), interpolation=cv2.INTER_LINEAR)
                w1 = cv2.resize(alpha_s * ((cfg.smooth / 100.0) * 0.85), (w, h), interpolation=cv2.INTER_LINEAR)
                processed = cv2.blendLinear(smoothed, processed, w1, 1.0 - w1)

            if cfg.whiten > 0:
                lut = self._get_whiten_lut(cfg.whiten)
                brightened = cv2.LUT(processed, lut)
                w2 = cv2.resize(alpha_s * ((cfg.whiten / 100.0) * 0.72), (w, h), interpolation=cv2.INTER_LINEAR)
                processed = cv2.blendLinear(brightened, processed, w2, 1.0 - w2)

            if cfg.rosy > 0:
                # Subtle healthy warm-pink tint via fast uint8 delta inside skin mask.
                ycrcb = cv2.cvtColor(processed, cv2.COLOR_BGR2YCrCb)
                cr_boost = cv2.resize(
                    np.clip(alpha_s * ((cfg.rosy / 100.0) * 14.0), 0, 255).astype(np.uint8),
                    (w, h),
                    interpolation=cv2.INTER_LINEAR,
                )
                ycrcb[:, :, 1] = cv2.add(ycrcb[:, :, 1], cr_boost)
                processed = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

            out = processed

        if cfg.brightness != 0 or cfg.contrast != 0:
            alpha_c = 1.0 + (cfg.contrast / 100.0)
            beta_b = float(cfg.brightness) * 1.4
            out = cv2.convertScaleAbs(out, alpha=alpha_c, beta=beta_b)

        if cfg.sharpen > 0:
            blur = cv2.GaussianBlur(out, (0, 0), sigmaX=1.0)
            amt = (cfg.sharpen / 100.0) * 0.50
            out = cv2.addWeighted(out, 1.0 + amt, blur, -amt, 0)

        return out

    def _compute_fg_mask(self, bgr: np.ndarray, edge_smooth: int) -> np.ndarray:
        h, w = bgr.shape[:2]
        now = time.monotonic()
        # Run ONNX segmentation at ~30 Hz (4.3ms!) and blur on 256x256 BEFORE upscaling!
        if self._segmenter.ready:
            if self._prev_mask is None or (now - self._last_seg_ts) >= 0.032:
                raw_m = self._segmenter.predict_mask(bgr)
                if raw_m is not None:
                    if self._prev_mask is not None and self._prev_mask.shape == raw_m.shape:
                        raw_m = cv2.addWeighted(raw_m, 0.65, self._prev_mask, 0.35, 0.0)
                    self._prev_mask = raw_m
                    self._last_seg_ts = now
            if self._prev_mask is not None:
                k = max(1, (edge_smooth // 2) * 2 + 1)
                m_s = cv2.GaussianBlur(self._prev_mask, (k, k), 0)
                m_s = np.clip((m_s - 0.12) / 0.78, 0.0, 1.0)
                return cv2.resize(m_s, (w, h), interpolation=cv2.INTER_LINEAR)

        # Graceful fallback when AI model is missing: soft centered portrait ellipse.
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = w * 0.5, h * 0.54
        rx, ry = w * 0.34, h * 0.48
        dist = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        return np.clip((1.35 - dist) / 0.7, 0.0, 1.0).astype(np.float32)

    def _apply_background(self, bgr: np.ndarray, bg_cfg: BackgroundConfig) -> np.ndarray:
        if not HAS_CV2 or bg_cfg.mode == "none":
            return bgr
        h, w = bgr.shape[:2]
        if bg_cfg.mode == "blur":
            small = cv2.resize(bgr, (max(128, w // 4), max(72, h // 4)), interpolation=cv2.INTER_AREA)
            k = max(3, (bg_cfg.blur_strength // 3) | 1)
            bg_s = cv2.GaussianBlur(small, (k, k), 0)
            bg = cv2.resize(bg_s, (w, h), interpolation=cv2.INTER_LINEAR)
        else:
            bg = self._get_bg_image(bg_cfg, w, h)
            if bg is None:
                return bgr

        w_fg = self._compute_fg_mask(bgr, bg_cfg.edge_smooth)
        return cv2.blendLinear(bgr, bg, w_fg, 1.0 - w_fg)

    def process_bgr(self, bgr: np.ndarray) -> np.ndarray:
        with self._lock:
            b_cfg = BeautyConfig(**asdict(self.beauty))
            bg_cfg = BackgroundConfig(**asdict(self.background))
        if not b_cfg.enabled and bg_cfg.mode == "none":
            return bgr
        t0 = time.perf_counter()
        out = bgr
        if bg_cfg.mode != "none":
            out = self._apply_background(out, bg_cfg)
        if b_cfg.enabled:
            out = self._apply_beauty(out, b_cfg)
        self._last_proc_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return np.ascontiguousarray(out)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "beauty": asdict(self.beauty),
                "background": asdict(self.background),
                "presets": [
                    {"id": "studio_dark", "label": "极简科技"},
                    {"id": "soft_office", "label": "柔光书房"},
                    {"id": "warm_bokeh", "label": "暖色虚焦"},
                ],
                "custom_backgrounds": self.list_custom_backgrounds(),
                "ai_segmentation_ready": self._segmenter.ready,
                "ai_backend": "ONNX Selfie Segmentation" if self._segmenter.ready else "椭圆羽化降级",
                "ai_error": self._segmenter.error,
                "ort_installed": HAS_ORT,
                "last_proc_ms": self._last_proc_ms,
            }
