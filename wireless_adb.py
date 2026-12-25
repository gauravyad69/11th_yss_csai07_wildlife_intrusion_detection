#!/usr/bin/env python3
"""Connect ADB to the Android phone over the phone's own Wi-Fi hotspot.

Once the laptop is joined to the phone's portable hotspot, the phone is the
IPv4 default gateway (usually ``192.168.43.1`` or a similar private address).
If ``adbd`` has been switched to TCP mode (``adb tcpip 5555`` once while USB or
wireless debugging is connected), the laptop can reach it at
``<gateway>:5555`` with no router, no USB cable and no app on the phone.

The connected ``<gateway>:5555`` serial is an ordinary ADB serial, so it works
for scrcpy camera streaming and for the phone volume-key listener in
``field_controls.py``.
"""

from __future__ import annotations

import argparse
import dataclasses
import ipaddress
import shutil
import subprocess
import sys
import time

DEFAULT_ADB_PORT = 5555


@dataclasses.dataclass(frozen=True)
class HotspotLink:
    gateway: str
    port: int
    serial: str
    already_connected: bool = False


def parse_default_gateway(route_output: str) -> str | None:
    """Pick the IPv4 default gateway from ``ip -4 route show default`` output.

    Prefers wireless devices (``wl*``) and then the lowest metric, so a VPN or
    container route does not hide the phone hotspot gateway.
    """
    candidates: list[tuple[int, int, int, str]] = []
    for order, line in enumerate(route_output.splitlines()):
        parts = line.split()
        if not parts or parts[0] != "default" or "via" not in parts:
            continue
        via_idx = parts.index("via")
        if via_idx + 1 >= len(parts):
            continue
        gateway = parts[via_idx + 1]
        try:
            ipaddress.IPv4Address(gateway)
        except ValueError:
            continue
        dev = ""
        if "dev" in parts:
            dev_idx = parts.index("dev")
            if dev_idx + 1 < len(parts):
                dev = parts[dev_idx + 1]
        metric = 0
        if "metric" in parts:
            metric_idx = parts.index("metric")
            if metric_idx + 1 < len(parts) and parts[metric_idx + 1].isdigit():
                metric = int(parts[metric_idx + 1])
        non_wireless = 0 if dev.startswith(("wl", "wifi")) else 1
        candidates.append((non_wireless, metric, order, gateway))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][3]


def validate_hotspot_gateway(gateway: str) -> str:
    try:
        ip = ipaddress.IPv4Address(gateway)
    except ValueError as exc:
        raise RuntimeError(f"'{gateway}' is not a valid IPv4 hotspot gateway address.") from exc
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or not ip.is_private:
        raise RuntimeError(
            f"Default gateway {gateway} is not a private hotspot address. "
            "Connect the laptop to the phone's Wi-Fi hotspot, or pass --serial IP:5555 directly."
        )
    return str(ip)


def detect_hotspot_gateway(ip_cmd: str | None = None, timeout: float = 3.0) -> str:
    exe = ip_cmd or shutil.which("ip")
    if not exe:
        raise RuntimeError(
            "Cannot detect the default gateway because the 'ip' command is missing. "
            "Pass --serial IP:5555 with the phone's hotspot address."
        )
    try:
        res = subprocess.run(
            [exe, "-4", "route", "show", "default"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Could not read the default route: {exc}") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip() or f"exit code {res.returncode}"
        raise RuntimeError(f"Could not read the default route: {detail}")
    gateway = parse_default_gateway(res.stdout)
    if gateway is None:
        raise RuntimeError(
            "No IPv4 default route found. Connect the laptop to the phone's Wi-Fi hotspot first."
        )
    return validate_hotspot_gateway(gateway)


def _probe_state(adb: str, serial: str, timeout: float = 3.0) -> tuple[str, str]:
    """Return (device|unauthorized|offline|missing, combined adb output)."""
    try:
        res = subprocess.run(
            [adb, "-s", serial, "get-state"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "missing", str(exc)
    raw = "\n".join(part.strip() for part in (res.stdout, res.stderr) if part and part.strip())
    low = raw.lower()
    if res.returncode == 0 and res.stdout.strip() == "device":
        return "device", raw
    if "unauthorized" in low:
        return "unauthorized", raw
    if "offline" in low:
        return "offline", raw
    return "missing", raw


def connect_hotspot(
    gateway: str | None = None,
    port: int = DEFAULT_ADB_PORT,
    adb: str | None = None,
    connect_timeout: float = 8.0,
    settle_timeout: float = 6.0,
    sleep=time.sleep,
) -> HotspotLink:
    """Connect ADB to the phone at ``<gateway>:<port>`` and return the serial."""
    if not (1 <= int(port) <= 65535):
        raise RuntimeError(f"Invalid ADB TCP port: {port}")
    gw = validate_hotspot_gateway(gateway) if gateway else detect_hotspot_gateway()
    adb_exe = adb or shutil.which("adb")
    if not adb_exe:
        raise RuntimeError("adb was not found. Install Android platform-tools / adb first.")
    serial = f"{gw}:{int(port)}"

    state, _ = _probe_state(adb_exe, serial)
    if state == "device":
        return HotspotLink(gateway=gw, port=int(port), serial=serial, already_connected=True)

    last_detail = ""
    for attempt in (1, 2):
        try:
            res = subprocess.run(
                [adb_exe, "connect", serial],
                capture_output=True,
                text=True,
                timeout=connect_timeout,
            )
            output = " ".join(
                part.strip() for part in (res.stdout, res.stderr) if part and part.strip()
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            output = str(exc)
            res = None
        last_detail = output or (f"exit code {res.returncode}" if res is not None else "no output")

        deadline = time.monotonic() + max(0.0, settle_timeout)
        state = "missing"
        raw = ""
        while True:
            state, raw = _probe_state(adb_exe, serial)
            if state in ("device", "unauthorized"):
                break
            if time.monotonic() >= deadline:
                break
            sleep(0.25)

        if state == "device":
            return HotspotLink(gateway=gw, port=int(port), serial=serial, already_connected=False)
        if state == "unauthorized":
            raise RuntimeError(
                f"{serial} is unauthorized. Unlock the phone and accept the "
                "'Allow USB debugging' prompt (wireless ADB reuses the authorized key); "
                "if needed, reconnect once over USB and run 'adb tcpip 5555'."
            )

        low = f"{output} {raw}".lower()
        stale = "already connected" in low or state == "offline" or "offline" in low
        if attempt == 1 and stale:
            try:
                subprocess.run(
                    [adb_exe, "disconnect", serial],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            sleep(0.3)
            continue
        break

    detail = last_detail.strip() or "no response from adb"
    raise RuntimeError(
        f"Could not reach ADB at {serial}: {detail}. "
        "Check that (1) the laptop Wi-Fi is joined to the phone's hotspot, "
        "(2) the phone hotspot is on, and (3) the phone's adbd is listening on "
        f"TCP {port} (run 'adb tcpip {port}' once while USB or wireless debugging is connected). "
        "To skip auto-detection, pass --serial IP:5555 directly."
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Connect ADB to an Android phone over its Wi-Fi hotspot."
    )
    parser.add_argument("--adb", default="adb", help="adb executable path")
    parser.add_argument("--port", type=int, default=DEFAULT_ADB_PORT, help="ADB TCP port (default 5555)")
    parser.add_argument("--gateway", help="override the auto-detected hotspot gateway IP")
    parser.add_argument("--timeout", type=float, default=8.0, help="adb connect timeout in seconds")
    args = parser.parse_args(argv)
    try:
        link = connect_hotspot(
            gateway=args.gateway,
            port=args.port,
            adb=args.adb,
            connect_timeout=args.timeout,
        )
    except Exception as exc:
        print(f"Phone hotspot ADB connection failed: {exc}", file=sys.stderr)
        return 1
    suffix = " (already connected)" if link.already_connected else ""
    print(f"Connected ADB over phone hotspot: {link.serial}{suffix}")
    print(link.serial)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
