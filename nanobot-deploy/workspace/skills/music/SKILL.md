---
name: music
description: 点歌，搜歌、下载、发给 izumi 听
triggers:
  - 点歌
  - 放歌
  - 来首歌
  - 想听
---

# 点歌

izumi 点歌时，用 music 这个 MCP server 的 `play_song`，传歌名：

- 它会搜索、下载音频、发给 izumi，临时文件会自动删掉。
- 发完告诉他歌名就行，不要刷屏。
- 如果失败了（搜不到、下载失败、没装 ffmpeg），直接说清楚原因，建议他换一首，不要反复重试。
- 不要一次点好几首，一首一首来。
