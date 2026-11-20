#!/usr/bin/env python3
"""Sticker MCP server (stdio) for the NanoBot on Altare.

Tools:
- send_sticker: send a sticker from the library to izumi via the Bot API.
- list_sticker_moods: mood -> count + sample file_ids (from tools/stickers.json).
- fetch_sticker_pack: inspect a public sticker pack (getStickerSet).
- add_sticker_pack: import a pack (name or t.me/addstickers/ link) into the library.

The library lives at tools/stickers.json next to this file. The bot token and
chat id come from the environment (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID).
Only izumi's chat (default 8690530807) is ever targeted.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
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

LIB_PATH = Path(__file__).resolve().parent / "stickers.json"
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "8690530807")
API = "https://api.telegram.org/bot"

# Emoji -> mood. Anything unmapped falls into "happy" (the big bucket).
EMOJI_MOODS: dict[str, str] = {}
for _emoji, _mood in {
    "happy": "😂🤣😆😄😁😀😊😃😋🤭",
    "thinking": "🤔🧐🤨😕",
    "sad": "😢😭😿😞😔😟",
    "angry": "😡🤬😠😤",
    "love": "❤️😘😍🥰😗😙💋",
    "good_night": "😴💤",
    "thanks": "🙏",
    "good_morning": "👋",
    "congratulations": "🎉🎊",
    "funny": "😎😏😜🤪😝",
    "comforting": "🤗🫂",
    "ok": "👍👌",
}.items():
    for _ch in _mood:
        EMOJI_MOODS[_ch] = _emoji


def classify(emoji: str) -> str:
    if not emoji:
        return "happy"
    return EMOJI_MOODS.get(emoji[0], "happy")


def load_library() -> dict:
    if not LIB_PATH.exists():
        return {"packs": {}, "stickers": []}
    try:
        data = json.loads(LIB_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"packs": {}, "stickers": []}
    data.setdefault("packs", {})
    data.setdefault("stickers", [])
    return data


def save_library(data: dict) -> None:
    LIB_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def tg(method: str, payload: dict | None = None, timeout: int = 30) -> dict:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in the environment")
    url = f"{API}{BOT_TOKEN}/{method}"
    resp = requests.post(url, json=payload or {}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def pack_name_from(text: str) -> str:
    text = (text or "").strip()
    m = re.search(r"(?:t\.me/addstickers/|addstickers/)([A-Za-z0-9_]+)", text)
    if m:
        return m.group(1)
    return text


server = Server("stickers")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="send_sticker",
            description="Send a sticker from the library to izumi (Telegram chat 8690530807). Use a file_id from list_sticker_moods.",
            inputSchema={
                "type": "object",
                "properties": {"file_id": {"type": "string"}},
                "required": ["file_id"],
            },
        ),
        Tool(
            name="list_sticker_moods",
            description="List sticker moods with counts and sample file_ids from the local library.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="fetch_sticker_pack",
            description="Inspect a public Telegram sticker pack by name (getStickerSet). Returns title, count and stickers (file_id, emoji).",
            inputSchema={
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        ),
        Tool(
            name="add_sticker_pack",
            description="Import a public sticker pack (name or t.me/addstickers/ link) into the local library, classified by emoji mood.",
            inputSchema={
                "type": "object",
                "properties": {"name_or_url": {"type": "string"}},
                "required": ["name_or_url"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "send_sticker":
            file_id = (arguments or {}).get("file_id", "")
            if not file_id:
                return [TextContent(type="text", text="send_sticker: missing file_id")]
            res = tg("sendSticker", {"chat_id": CHAT_ID, "sticker": file_id})
            if res.get("ok"):
                return [TextContent(type="text", text=f"贴纸已发送 (file_id={file_id})")]
            return [TextContent(type="text", text=f"发送贴纸失败：{res}")]

        if name == "list_sticker_moods":
            data = load_library()
            counts: dict[str, int] = {}
            samples: dict[str, list[str]] = {}
            for s in data["stickers"]:
                mood = s.get("mood", "happy")
                counts[mood] = counts.get(mood, 0) + 1
                samples.setdefault(mood, [])
                if len(samples[mood]) < 3:
                    samples[mood].append(s["file_id"])
            if not counts:
                return [TextContent(type="text", text="贴纸库是空的，先用 add_sticker_pack 导入一个包。")]
            lines = [f"{mood}: {n} 张，示例 file_id: {', '.join(samples[mood])}"
                     for mood, n in sorted(counts.items(), key=lambda kv: -kv[1])]
            return [TextContent(type="text", text="\n".join(lines))]

        if name == "fetch_sticker_pack":
            pack = pack_name_from((arguments or {}).get("name", ""))
            if not pack:
                return [TextContent(type="text", text="fetch_sticker_pack: missing name")]
            res = tg("getStickerSet", {"name": pack})
            if not res.get("ok"):
                return [TextContent(type="text", text=f"找不到贴纸包 {pack}：{res.get('description', res)}")]
            result = res["result"]
            stickers = result.get("stickers", [])[:30]
            lines = [f"包名：{result.get('title', pack)}（{pack}），共 {len(result.get('stickers', []))} 张"]
            for s in stickers:
                lines.append(f"- {s.get('file_id', '')} emoji={s.get('emoji', '')}")
            if len(result.get("stickers", [])) > 30:
                lines.append("（只列出前 30 张）")
            return [TextContent(type="text", text="\n".join(lines))]

        if name == "add_sticker_pack":
            pack = pack_name_from((arguments or {}).get("name_or_url", ""))
            if not pack:
                return [TextContent(type="text", text="add_sticker_pack: missing name_or_url")]
            res = tg("getStickerSet", {"name": pack})
            if not res.get("ok"):
                return [TextContent(type="text", text=f"找不到贴纸包 {pack}：{res.get('description', res)}")]
            result = res["result"]
            data = load_library()
            seen = {s["file_id"] for s in data["stickers"]}
            added = 0
            per_mood: dict[str, int] = {}
            for s in result.get("stickers", []):
                fid = s.get("file_id", "")
                if not fid or fid in seen:
                    continue
                mood = classify(s.get("emoji", ""))
                data["stickers"].append({
                    "file_id": fid,
                    "emoji": s.get("emoji", ""),
                    "mood": mood,
                    "set": pack,
                })
                seen.add(fid)
                added += 1
                per_mood[mood] = per_mood.get(mood, 0) + 1
            data["packs"][pack] = {
                "title": result.get("title", pack),
                "count": len(result.get("stickers", [])),
            }
            save_library(data)
            detail = ", ".join(f"{m} {n}" for m, n in sorted(per_mood.items(), key=lambda kv: -kv[1]))
            return [TextContent(type="text", text=f"已导入贴纸包 {pack}：新增 {added} 张（{detail or '无新增'}），库里现在共 {len(data['stickers'])} 张。")]

        return [TextContent(type="text", text=f"unknown tool: {name}")]
    except Exception as exc:  # noqa: BLE001 - MCP tools must return text, not crash
        return [TextContent(type="text", text=f"{name} 出错：{exc}")]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
