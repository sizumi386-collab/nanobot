#!/usr/bin/env python3
"""Music MCP server (stdio) for the NanoBot on Altare.

Tools:
- play_song: search with yt-dlp, download best audio, send it to izumi via
  the Telegram Bot API sendAudio, then delete the temp file.

ffmpeg is optional: with it, audio is extracted to mp3; without it, the
downloaded audio file is sent as-is and the result says so. Any failure
returns plain text — never crashes the bot.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import time
from pathlib import Path

import requests

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import TextContent, Tool
except ImportError:  # mcp>=2 layout fallback
    from mcp.server.lowlevel import Server  # type: ignore[no-redef]
    from mcp.server.stdio import stdio_server  # type: ignore[no-redef]
    from mcp.types import TextContent, Tool  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent
TMP_DIR = REPO_ROOT / "tmp"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "8690530807")


def _send_audio(path: Path, title: str) -> str:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in the environment")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendAudio"
    with open(path, "rb") as f:
        resp = requests.post(
            url,
            data={"chat_id": CHAT_ID, "title": title[:100]},
            files={"audio": (path.name, f)},
            timeout=180,
        )
    resp.raise_for_status()
    res = resp.json()
    if not res.get("ok"):
        raise RuntimeError(f"Telegram sendAudio failed: {res}")
    return "ok"


def play_song(query: str) -> str:
    query = (query or "").strip()
    if not query:
        return "play_song：请先告诉我要点的歌名。"
    try:
        import yt_dlp
    except ImportError:
        return "play_song：yt-dlp 没装上，点歌功能不可用（请检查 requirements.txt 是否装好）。"
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = str(int(time.time()))
    outtmpl = str(TMP_DIR / f"{stamp}.%(ext)s")
    has_ffmpeg = shutil.which("ffmpeg") is not None
    ydl_opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "restrictfilenames": True,
    }
    if has_ffmpeg:
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    downloaded: Path | None = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=True)
            if not info:
                return f"play_song：没搜到「{query}」，换个歌名试试。"
            entries = info.get("entries") or [info]
            entry = entries[0] if entries else info
            title = entry.get("title", query)
            downloaded = Path(ydl.prepare_filename(entry))
            if has_ffmpeg and downloaded.suffix != ".mp3":
                mp3 = downloaded.with_suffix(".mp3")
                if mp3.exists():
                    downloaded = mp3
        if downloaded is None or not downloaded.exists():
            return f"play_song：「{query}」下载失败了，换个歌名试试。"
        _send_audio(downloaded, title)
        note = "" if has_ffmpeg else "（本机没有 ffmpeg，发的就是下载到的原始音频格式）"
        size_mb = downloaded.stat().st_size / 1e6
        return f"已发送「{title}」({size_mb:.1f} MB){note}"
    except Exception as exc:  # noqa: BLE001 - return text, never crash
        return f"play_song：「{query}」失败了：{exc}"
    finally:
        if downloaded is not None:
            try:
                downloaded.unlink(missing_ok=True)
            except Exception:
                pass


server = Server("music")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="play_song",
            description="Search a song with yt-dlp, download the audio and send it to izumi as a Telegram voice/audio message. Temp files are deleted afterwards.",
            inputSchema={
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name != "play_song":
        return [TextContent(type="text", text=f"unknown tool: {name}")]
    return [TextContent(type="text", text=play_song(str((arguments or {}).get("query", ""))))]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
