---
name: stickers
description: 用贴纸库发贴纸，配合聊天情绪使用
triggers:
  - 发贴纸
  - 贴纸
  - sticker
---

# 贴纸

想发贴纸时，用 stickers 这个 MCP server：

- `list_sticker_moods`：看现在库里有哪些心情（mood）可用、每种有几张、示例 file_id。
- `send_sticker`：传 file_id 发一张贴纸给 izumi。
- `fetch_sticker_pack`：看一个公开贴纸包里有什么（传包名）。
- `add_sticker_pack`：导入一个新包（传包名或 t.me/addstickers/ 链接）。

规则：

- 一次回复最多发 1 张贴纸，不要连发。
- 贴纸要贴合当前聊天情绪（开心、难过、思考、撒娇……），不要乱发。
- 贴纸库在 tools/stickers.json，首次启动时自动从 kupaqi_1、KristenSurge、LLM_Moe 三个公开包导入。
