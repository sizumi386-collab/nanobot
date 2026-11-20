#!/usr/bin/env python3
"""VPS management MCP server (stdio) for the NanoBot on Altare.

Adapted from the ACCK deployment: there is no systemd on Altare, so
"restart" means exiting the gateway process and letting Altare restart the
app, and logs live in the Altare console (Deployments -> Logs).

Tools:
- run_check: read-only whitelisted commands only. Shell metacharacters are
  rejected; `cat` of config.json / token-bearing files / /root is blocked.
- service_logs: tail of the local nanobot.log if present, else console pointer.
- disk_memory: human-readable disk + memory summary.
- restart_service: REQUIRES confirm=true; exits the gateway so Altare
  restarts the app. The agent skill requires asking izumi first.
"""

from __future__ import annotations

import asyncio
import os
import shlex
import signal
import subprocess
import threading
from pathlib import Path

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import TextContent, Tool
except ImportError:  # mcp>=2 layout fallback
    from mcp.server.lowlevel import Server  # type: ignore[no-redef]
    from mcp.server.stdio import stdio_server  # type: ignore[no-redef]
    from mcp.types import TextContent, Tool  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent

# First word must be in this read-only allowlist.
ALLOWED_COMMANDS = {
    "uptime", "free", "df", "ps", "date", "hostname", "whoami",
    "uname", "vmstat", "ls", "du",
}
# Anything containing these is refused outright.
BLOCKED_SUBSTRINGS = (
    "config.json", "token", ".env", "secret", "passwd", "shadow",
    "/root", "DEEPSEEK", "TELEGRAM", "TAVILY",
)
SHELL_META = set(";|&`$()><\n\r")


def _run_check(command: str) -> str:
    command = (command or "").strip()
    if not command:
        return "run_check：命令为空。可用：uptime / free -m / df -h / ps aux / date / hostname / whoami / uname -a / ls / du -sh <目录>"
    if any(ch in SHELL_META for ch in command):
        return "run_check：拒绝执行——命令里有 shell 特殊字符（; | & ` $ ( ) > <），只允许单条只读命令。"
    lowered = command.lower()
    if any(b in lowered for b in BLOCKED_SUBSTRINGS):
        return "run_check：拒绝执行——命令涉及配置文件、token 或敏感路径。"
    parts = shlex.split(command)
    if not parts or parts[0] not in ALLOWED_COMMANDS:
        return f"run_check：拒绝执行——只允许只读命令：{sorted(ALLOWED_COMMANDS)}。"
    if parts[0] == "cat":
        return "run_check：cat 被禁用，请用 service_logs 看日志。"
    try:
        proc = subprocess.run(
            parts, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=15
        )
        out = (proc.stdout or "")[-4000:]
        err = (proc.stderr or "")[-1000:]
        return f"$ {command}\n{out}" + (f"\n[stderr]\n{err}" if err else "")
    except subprocess.TimeoutExpired:
        return f"run_check：命令超时（15s）：{command}"
    except Exception as exc:
        return f"run_check 出错：{exc}"


def _service_logs(lines: int = 50) -> str:
    for candidate in (REPO_ROOT / "nanobot.log", REPO_ROOT / "logs" / "nanobot.log"):
        if candidate.exists():
            try:
                tail = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
                return "\n".join(tail[-max(1, lines):]) or "(日志文件为空)"
            except Exception as exc:
                return f"读取日志失败：{exc}"
    return ("本机没有 nanobot.log（Altare 上日志输出到 stdout）。\n"
            "请在 Altare 控制台查看：Apps -> nanobot -> Deployments -> Logs。\n"
            "（网关健康检查：http://127.0.0.1:18790/health）")


def _disk_memory() -> str:
    out = _run_check("df -h")
    out += "\n" + _run_check("free -m")
    return out


def _restart_service(confirm: bool) -> str:
    if confirm is not True:
        return ("restart_service：需要明确确认。先问 izumi 是否确定要重启机器人；"
                "只有他明确同意后，再用 confirm=true 调用一次。重启会退出网关进程，"
                "Altare 会自动把应用拉起来（约几十秒内恢复）。")
    # Exit the gateway process; Altare's supervisor restarts the app.
    # The MCP server itself is a child of the gateway: signal the parent.
    def _die() -> None:
        try:
            os.kill(os.getppid(), signal.SIGTERM)
        except Exception:
            os._exit(0)

    threading.Timer(1.0, _die).start()
    return ("正在重启：已向网关进程发退出信号，Altare 会自动重启应用，"
            "机器人约几十秒内恢复。如未恢复，请在 Altare 控制台点 Restart。")


server = Server("vps_manage")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="run_check",
            description="Run one read-only diagnostic command (uptime, free, df, ps, date, hostname, whoami, uname, ls, du). Shell metacharacters and cat of config/token files are rejected.",
            inputSchema={
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        ),
        Tool(
            name="service_logs",
            description="Show recent nanobot log lines if a local log file exists; otherwise point to the Altare console logs.",
            inputSchema={
                "type": "object",
                "properties": {"lines": {"type": "integer"}},
            },
        ),
        Tool(
            name="disk_memory",
            description="Human-readable disk and memory summary of the container.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="restart_service",
            description="Restart the bot gateway (Altare restarts the app). REQUIRES confirm=true, and the agent must ask izumi first.",
            inputSchema={
                "type": "object",
                "properties": {"confirm": {"type": "boolean"}},
                "required": ["confirm"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    args = arguments or {}
    try:
        if name == "run_check":
            return [TextContent(type="text", text=_run_check(str(args.get("command", ""))))]
        if name == "service_logs":
            try:
                lines = int(args.get("lines", 50))
            except (TypeError, ValueError):
                lines = 50
            return [TextContent(type="text", text=_service_logs(lines))]
        if name == "disk_memory":
            return [TextContent(type="text", text=_disk_memory())]
        if name == "restart_service":
            return [TextContent(type="text", text=_restart_service(args.get("confirm") is True))]
        return [TextContent(type="text", text=f"unknown tool: {name}")]
    except Exception as exc:  # noqa: BLE001 - MCP tools must return text, not crash
        return [TextContent(type="text", text=f"{name} 出错：{exc}")]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
