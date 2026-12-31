"""Download the optional lightweight MediaPipe Selfie Segmentation ONNX model (~451 KB)."""

from __future__ import annotations

import urllib.request
from pathlib import Path

MODEL_URL = "https://huggingface.co/onnx-community/mediapipe_selfie_segmentation/resolve/main/onnx/model.onnx"
MODEL_DEST = Path(__file__).resolve().parent / "data" / "models" / "selfie_segmenter.onnx"


def main() -> None:
    if MODEL_DEST.exists() and MODEL_DEST.stat().st_size > 100_000:
        print(f"[OK] AI 抠像模型已存在：{MODEL_DEST} ({MODEL_DEST.stat().st_size} bytes)")
        return

    MODEL_DEST.parent.mkdir(parents=True, exist_ok=True)
    print("[INFO] 正在下载轻量化 AI 人像抠像模型（约 451 KB）...")
    print(f"       来源：{MODEL_URL}")
    try:
        req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "PhoneLink-Setup"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        MODEL_DEST.write_bytes(data)
        print(f"[OK] 下载完成：{MODEL_DEST} ({len(data)} bytes)")
    except Exception as exc:
        print(f"[WARN] 下载失败：{exc}")
        print("       虚拟背景仍可降级运行，或手动下载后保存为：data/models/selfie_segmenter.onnx")


if __name__ == "__main__":
    main()
