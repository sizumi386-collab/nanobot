#!/usr/bin/env python3
"""Import the 3 public sticker packs into tools/stickers.json.

Uses the Telegram Bot API getStickerSet with TELEGRAM_BOT_TOKEN.
Packs (public, from izumi's original setup): kupaqi_1, KristenSurge, LLM_Moe.
Run by start.py at first boot when the library is empty, or manually:
    python tools/import_stickers.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests

PACKS = ["kupaqi_1", "KristenSurge", "LLM_Moe"]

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


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        print("import_stickers: TELEGRAM_BOT_TOKEN is not set", file=sys.stderr)
        return 1
    lib_path = Path(__file__).resolve().parent / "stickers.json"
    data: dict = {"packs": {}, "stickers": []}
    if lib_path.exists():
        try:
            data = json.loads(lib_path.read_text(encoding="utf-8"))
            data.setdefault("packs", {})
            data.setdefault("stickers", [])
        except Exception:
            data = {"packs": {}, "stickers": []}
    seen = {s["file_id"] for s in data["stickers"]}
    for pack in PACKS:
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{token}/getStickerSet",
                json={"name": pack},
                timeout=30,
            )
            resp.raise_for_status()
            res = resp.json()
        except Exception as exc:  # noqa: BLE001 - one bad pack must not stop the rest
            print(f"import_stickers: pack {pack} failed: {exc}", file=sys.stderr)
            continue
        if not res.get("ok"):
            print(f"import_stickers: pack {pack} not ok: {res.get('description')}", file=sys.stderr)
            continue
        result = res["result"]
        added = 0
        for s in result.get("stickers", []):
            fid = s.get("file_id", "")
            if not fid or fid in seen:
                continue
            data["stickers"].append({
                "file_id": fid,
                "emoji": s.get("emoji", ""),
                "mood": classify(s.get("emoji", "")),
                "set": pack,
            })
            seen.add(fid)
            added += 1
        data["packs"][pack] = {
            "title": result.get("title", pack),
            "count": len(result.get("stickers", [])),
        }
        print(f"import_stickers: {pack}: +{added} (total {len(result.get('stickers', []))})")
    lib_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    counts: dict[str, int] = {}
    for s in data["stickers"]:
        counts[s["mood"]] = counts.get(s["mood"], 0) + 1
    print(f"import_stickers: library now has {len(data['stickers'])} stickers: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
