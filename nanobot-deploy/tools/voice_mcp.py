#!/usr/bin/env python3
"""Voice MCP server (stdio) for the NanoBot on Altare.

Tools:
- send_voice: synthesize speech with edge-tts (zh-CN-XiaoxiaoNeural) and
  send it to izumi via the Telegram Bot API sendVoice. `emotion` picks the
  SSML speaking style; default "chat". "excited" maps to "cheerful".
- transcribe_voice: transcribe a local audio file with faster-whisper
  (tiny model, CPU int8, ~75 MB downloaded on first use).
- list_voices: the voice + supported emotions.

Temp audio is deleted after sending. Any failure returns plain text.
"""

from __future__ import annotations

import asyncio
import os
import time
import xml.sax.saxutils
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

VOICE = "zh-CN-XiaoxiaoNeural"
# Documented Xiaoxiao styles usable via <mstts:express-as style="...">.
EMOTIONS = {
    "chat": "chat",
    "cheerful": "cheerful",
    "sad": "sad",
    "gentle": "gentle",
    "angry": "angry",
    "embarrassed": "embarrassed",
    "affectionate": "affectionate",
    "sorry": "sorry",
    "calm": "calm",
    # Aliases
    "excited": "cheerful",
    "happy": "cheerful",
    "default": "chat",
}
_MODEL = None


def _build_ssml(text: str, style: str) -> str:
    safe = xml.sax.saxutils.escape(text)
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="zh-CN">'
        f'<voice name="{VOICE}">'
        f'<mstts:express-as style="{style}" styledegree="1">'
        f'<prosody rate="-5%">{safe}</prosody>'
        "</mstts:express-as></voice></speak>"
    )


def _send_voice_file(path: Path) -> str:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in the environment")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVoice"
    with open(path, "rb") as f:
        resp = requests.post(
            url,
            data={"chat_id": CHAT_ID},
            files={"voice": (path.name, f)},
            timeout=180,
        )
    resp.raise_for_status()
    res = resp.json()
    if not res.get("ok"):
        raise RuntimeError(f"Telegram sendVoice failed: {res}")
    return "ok"


def send_voice(text: str, emotion: str = "chat") -> str:
    text = (text or "").strip()
    if not text:
        return "send_voice：没有要说的话。"
    style = EMOTIONS.get((emotion or "chat").strip().lower(), "chat")
    try:
        import edge_tts
    except ImportError:
        return "send_voice：edge-tts 没装上，语音功能不可用（请检查 requirements.txt 是否装好）。"
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    out = TMP_DIR / f"voice_{int(time.time())}.mp3"
    try:
        ssml = _build_ssml(text, style)

        async def _synth() -> None:
            communicate = edge_tts.Communicate(ssml, VOICE)
            await communicate.save(str(out))

        asyncio.run(_synth())
        if not out.exists() or out.stat().st_size == 0:
            return "send_voice：语音合成失败了（空文件）。"
        _send_voice_file(out)
        return f"语音已发送（{VOICE}，语气 {style}）。"
    except Exception as exc:  # noqa: BLE001 - return text, never crash
        return f"send_voice 失败：{exc}"
    finally:
        try:
            out.unlink(missing_ok=True)
        except Exception:
            pass


def transcribe_voice(file_path: str) -> str:
    path = Path(file_path or "").expanduser()
    if not path.exists():
        return f"transcribe_voice：找不到音频文件 {file_path}。"
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ("transcribe_voice：faster-whisper 没装上，语音转文字不可用"
                "（请检查 requirements.txt 是否装好）。")
    global _MODEL
    try:
        if _MODEL is None:
            _MODEL = WhisperModel("tiny", device="cpu", compute_type="int8")
        segments, info = _MODEL.transcribe(str(path), language=None)
        text = "".join(seg.text for seg in segments).strip()
        lang = getattr(info, "language", "?")
        if not text:
            return "transcribe_voice：没听清内容（空结果）。"
        return f"[{lang}] {text}"
    except Exception as exc:  # noqa: BLE001 - return text, never crash
        return f"transcribe_voice 失败：{exc}"


server = Server("voice")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="send_voice",
            description="Speak text aloud with edge-tts (zh-CN-XiaoxiaoNeural, chat style, -5% rate) and send it to izumi as a Telegram voice message. `emotion` picks the speaking style (default chat; excited maps to cheerful).",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "emotion": {"type": "string"},
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="transcribe_voice",
            description="Transcribe a local audio/voice file to text with faster-whisper (tiny model). The agent receives voice messages as local file paths.",
            inputSchema={
                "type": "object",
                "properties": {"file_path": {"type": "string"}},
                "required": ["file_path"],
            },
        ),
        Tool(
            name="list_voices",
            description="List the voice and supported emotions for send_voice.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    args = arguments or {}
    try:
        if name == "send_voice":
            return [TextContent(type="text", text=send_voice(
                str(args.get("text", "")),
                str(args.get("emotion", "chat") or "chat"),
            ))]
        if name == "transcribe_voice":
            return [TextContent(type="text", text=transcribe_voice(str(args.get("file_path", ""))))]
        if name == "list_voices":
            return [TextContent(type="text", text=(
                f"voice: {VOICE}\n支持的 emotion：{', '.join(sorted(EMOTIONS))}。"
                "excited 会映射到 cheerful，默认 chat。"
            ))]
        return [TextContent(type="text", text=f"unknown tool: {name}")]
    except Exception as exc:  # noqa: BLE001 - MCP tools must return text, not crash
        return [TextContent(type="text", text=f"{name} 出错：{exc}")]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
