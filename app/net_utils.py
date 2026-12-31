"""Network interface discovery tuned for Windows LAN environments."""

from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
from dataclasses import asdict, dataclass


_LOW_PRIORITY_KEYWORDS = (
    "meta",
    "clash",
    "mihomo",
    "tun",
    "tap",
    "vmware",
    "vmnet",
    "virtualbox",
    "vbox",
    "vethernet",
    "wsl",
    "hyper-v",
    "docker",
    "bluetooth",
    "蓝牙",
    "loopback",
    "zerotier",
    "tailscale",
    "wireguard",
    "vpn",
    "radmin",
    "hamachi",
)

_USB_KEYWORDS = (
    "apple mobile device ethernet",
    "remote ndis",
    "rndis",
    "usb ethernet",
    "usb tether",
    "iphone",
    "android",
    "usb",
)

_HIGH_PRIORITY_KEYWORDS = (
    "wlan",
    "wi-fi",
    "wifi",
    "wireless",
    "无线",
    "ethernet",
    "以太网",
    "本地连接",
)


@dataclass
class NetworkInterfaceInfo:
    name: str
    ip: str
    score: int
    recommended: bool = False
    kind: str = "other"

    def to_dict(self) -> dict:
        return asdict(self)


def _classify_and_score(name: str, ip: str) -> tuple[int, str]:
    lname = name.lower()
    score = 0
    kind = "other"

    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        return -1000, "invalid"

    if addr.is_loopback or addr.is_link_local or addr.is_multicast:
        return -1000, "system"

    # Clash/Mihomo fake-ip / TUN range (RFC 2544 benchmarking block)
    if ip.startswith("198.18.") or ip.startswith("198.19."):
        return -200, "proxy"

    if addr.is_private:
        score += 50
        if ip.startswith("192.168."):
            score += 20
        elif ip.startswith("10."):
            score += 10

    if any(k in lname for k in _LOW_PRIORITY_KEYWORDS):
        score -= 120
        kind = "virtual"
    elif any(k in lname for k in _USB_KEYWORDS) or ip.startswith("172.20.10."):
        score += 80
        kind = "usb"
    elif any(k in lname for k in ("wlan", "wi-fi", "wifi", "wireless", "无线")):
        score += 60
        kind = "wifi"
    elif any(k in lname for k in ("ethernet", "以太网", "本地连接")):
        score += 45
        kind = "ethernet"
    elif any(k in lname for k in _HIGH_PRIORITY_KEYWORDS):
        score += 30
        kind = "lan"

    return score, kind


def _query_windows_ipv4() -> list[tuple[str, str]]:
    cmd = (
        "Get-NetIPAddress -AddressFamily IPv4 "
        "| Where-Object { $_.InterfaceAlias -notlike '*Loopback*' } "
        "| Select-Object InterfaceAlias, IPAddress "
        "| ConvertTo-Json -Compress"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=6,
        encoding="utf-8",
        errors="ignore",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    raw = json.loads(proc.stdout.strip())
    if isinstance(raw, dict):
        raw = [raw]
    out: list[tuple[str, str]] = []
    for item in raw:
        alias = str(item.get("InterfaceAlias") or "").strip()
        ip = str(item.get("IPAddress") or "").strip()
        if alias and ip:
            out.append((alias, ip))
    return out


def _query_fallback_ipv4() -> list[tuple[str, str]]:
    ips: set[str] = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 80))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return [("LAN", ip) for ip in sorted(ips)]


def discover_lan_interfaces() -> list[NetworkInterfaceInfo]:
    """Return usable IPv4 interfaces sorted by LAN suitability."""
    pairs: list[tuple[str, str]] = []
    try:
        pairs = _query_windows_ipv4()
    except Exception:
        pairs = []
    if not pairs:
        pairs = _query_fallback_ipv4()

    seen: set[str] = set()
    results: list[NetworkInterfaceInfo] = []
    for name, ip in pairs:
        if ip in seen or ip.startswith("127.") or ip.startswith("169.254."):
            continue
        seen.add(ip)
        score, kind = _classify_and_score(name, ip)
        if score <= -500:
            continue
        results.append(NetworkInterfaceInfo(name=name, ip=ip, score=score, kind=kind))

    results.sort(key=lambda item: (item.score, item.ip), reverse=True)
    if results:
        results[0].recommended = True
    return results


def get_preferred_ip(interfaces: list[NetworkInterfaceInfo] | None = None) -> str:
    items = interfaces if interfaces is not None else discover_lan_interfaces()
    if items:
        return items[0].ip
    return "127.0.0.1"
