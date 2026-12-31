"""Entry point for PhoneLink Cam & Mic (with Windows System Tray support)."""

from __future__ import annotations

import argparse
import asyncio
import socket
import sys
import webbrowser
from pathlib import Path

from app.server import PhoneLinkServer
from app.tray import HAS_PYSTRAY, SystemTrayController


def _can_bind(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _pick_available_port(host: str, preferred: int, fallbacks: list[int]) -> int:
    candidates = [preferred] + [p for p in fallbacks if p != preferred]
    for port in candidates:
        if _can_bind(host, port):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PhoneLink - 手机变电脑摄像头与麦克风")
    parser.add_argument("--http-port", type=int, default=18080, help="PC 控制台 HTTP 端口（默认 18080）")
    parser.add_argument("--https-port", type=int, default=18443, help="手机端 HTTPS/WSS 端口（默认 18443）")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    parser.add_argument("--no-auto-devices", action="store_true", help="启动时不自动开启虚拟摄像头/麦克风")
    parser.add_argument("--no-tray", action="store_true", help="不显示系统托盘图标")
    parser.add_argument("--tray-silent", action="store_true", help="无黑框后台托盘模式（日志写入 data/phonelink.log）")
    return parser.parse_args()


async def _amain(args: argparse.Namespace) -> None:
    base_dir = Path(__file__).resolve().parent
    if args.tray_silent:
        log_dir = base_dir / "data"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = open(log_dir / "phonelink.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = log_file  # type: ignore[assignment]
        sys.stderr = log_file  # type: ignore[assignment]

    http_port = _pick_available_port("127.0.0.1", args.http_port, [18080, 28080, 38080, 8088, 8080])
    https_port = _pick_available_port("0.0.0.0", args.https_port, [18443, 28443, 38443, 9443, 8443])
    if http_port != args.http_port:
        print(f"[提示] 端口 {args.http_port} 被系统保留或占用，已自动切换控制台端口为 {http_port}", flush=True)
    if https_port != args.https_port:
        print(f"[提示] 端口 {args.https_port} 被系统保留或占用，已自动切换手机端端口为 {https_port}", flush=True)

    server = PhoneLinkServer(
        base_dir=base_dir,
        http_port=http_port,
        https_port=https_port,
        bind_dashboard_host="127.0.0.1",
        auto_start_devices=not args.no_auto_devices,
    )

    try:
        await server.start()
    except OSError as exc:
        print(f"\n[错误] 端口启动失败：{exc}", file=sys.stderr)
        print("请尝试使用 --http-port / --https-port 指定其他端口。", file=sys.stderr)
        raise SystemExit(1) from exc

    dashboard_url = f"http://127.0.0.1:{http_port}"
    print("\n" + "=" * 62)
    print("  PhoneLink Cam & Mic  |  手机变电脑摄像头与麦克风")
    print("=" * 62)
    print(f"  电脑控制台   : {dashboard_url}")
    print(f"  手机扫码地址 : {server.phone_url(include_pin=True)}")
    print(f"  6 位配对码   : {server.pin}")
    print(f"  MJPEG 直连流 : {server.mjpeg_url()}")
    print(f"  系统托盘图标 : {'已启用（右键托盘可快速控制或退出）' if (HAS_PYSTRAY and not args.no_tray) else '未启用'}")
    print("  按 Ctrl+C 或在系统托盘右键退出程序")
    print("=" * 62 + "\n", flush=True)

    if not args.no_browser:
        try:
            webbrowser.open(dashboard_url)
        except Exception:
            pass

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    tray: SystemTrayController | None = None
    if HAS_PYSTRAY and not args.no_tray:
        tray = SystemTrayController(
            dashboard_url=dashboard_url,
            get_state_fn=server.build_state,
            on_action_fn=lambda action, val: asyncio.run_coroutine_threadsafe(
                server.handle_tray_action(action, val), loop
            ),
            on_quit_fn=lambda: loop.call_soon_threadsafe(stop_event.set),
        )
        tray.start()

    async def _tray_updater() -> None:
        while not stop_event.is_set():
            if tray is not None:
                tray.update_visual()
            await asyncio.sleep(1.0)

    tray_task = asyncio.create_task(_tray_updater()) if tray is not None else None
    try:
        await stop_event.wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        print("\n正在安全关闭 PhoneLink...", flush=True)
        if tray_task is not None:
            tray_task.cancel()
            try:
                await tray_task
            except asyncio.CancelledError:
                pass
        if tray is not None:
            tray.stop()
        await server.stop()


def main() -> None:
    args = parse_args()
    try:
        asyncio.run(_amain(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
