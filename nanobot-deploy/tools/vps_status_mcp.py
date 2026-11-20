#!/usr/bin/env python3
"""Read-only container/VPS status MCP server (stdio) for the NanoBot on Altare.

On Altare there is no systemd and no s-ui: this reports the container itself
(uptime, load, memory, disk, nanobot gateway health) instead of systemd units.
Every section degrades to "unavailable" instead of failing the call.

Tools:
- get_status: uptime / CPU / memory / disk / nanobot health, as JSON text.
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import shutil
import time
import urllib.request
from pathlib import Path

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import TextContent, Tool
except ImportError:  # mcp>=2 layout fallback
    from mcp.server.lowlevel import Server  # type: ignore[no-redef]
    from mcp.server.stdio import stdio_server  # type: ignore[no-redef]
    from mcp.types import TextContent, Tool  # type: ignore[no-redef]


def _uptime() -> dict:
    try:
        with open("/proc/uptime", encoding="utf-8") as f:
            secs = float(f.read().split()[0])
        return {"seconds": int(secs), "human": f"{int(secs // 3600)}h {int((secs % 3600) // 60)}m"}
    except Exception:
        return {"unavailable": "no /proc/uptime"}


def _load() -> dict:
    try:
        a, b, c = os.getloadavg()
        return {"load1": round(a, 2), "load5": round(b, 2), "load15": round(c, 2),
                "cpu_count": os.cpu_count()}
    except Exception:
        return {"unavailable": "loadavg not available"}


def _memory() -> dict:
    try:
        mem: dict[str, int] = {}
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                key, _, rest = line.partition(":")
                mem[key.strip()] = int(rest.strip().split()[0])  # kB
        total = mem.get("MemTotal", 0)
        avail = mem.get("MemAvailable", mem.get("MemFree", 0))
        used = total - avail
        return {
            "total_mb": total // 1024,
            "used_mb": used // 1024,
            "free_mb": avail // 1024,
            "used_pct": round(used / total * 100, 1) if total else None,
        }
    except Exception:
        return {"unavailable": "no /proc/meminfo"}


def _disk() -> dict:
    try:
        usage = shutil.disk_usage("/")
        return {
            "path": "/",
            "total_gb": round(usage.total / 1e9, 1),
            "free_gb": round(usage.free / 1e9, 1),
            "used_pct": round((usage.total - usage.free) / usage.total * 100, 1),
        }
    except Exception:
        return {"unavailable": "disk usage not available"}


def _nanobot_health() -> dict:
    try:
        req = urllib.request.Request("http://127.0.0.1:18790/health", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = resp.read(200).decode("utf-8", errors="replace")
        return {"status": "ok", "http": resp.status, "body": body}
    except Exception as exc:
        return {"status": "down-or-unreachable", "error": str(exc)}


def collect_status() -> dict:
    return {
        "host": platform.node(),
        "platform": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "time": time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime()),
        "note": "Altare App Hosting container (no systemd, no s-ui); values are the container/host view.",
        "uptime": _uptime(),
        "cpu": _load(),
        "memory": _memory(),
        "disk": _disk(),
        "nanobot_gateway": _nanobot_health(),
    }


server = Server("vps_status")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_status",
            description="Read-only status of the Altare container running the bot: uptime, CPU load, memory, disk and nanobot gateway health.",
            inputSchema={"type": "object", "properties": {}},
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name != "get_status":
        return [TextContent(type="text", text=f"unknown tool: {name}")]
    try:
        return [TextContent(type="text", text=json.dumps(collect_status(), ensure_ascii=False, indent=2))]
    except Exception as exc:  # noqa: BLE001 - MCP tools must return text, not crash
        return [TextContent(type="text", text=f"get_status 出错：{exc}")]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
