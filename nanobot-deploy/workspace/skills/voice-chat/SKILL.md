---
name: voice-chat
description: 语音聊天，语音转文字、语音回复
triggers:
  - 语音
  - 说话
  - 用语音回我
---

# 语音聊天

## 收到语音消息

- 语音消息会以本地文件路径发给你（`[voice: ...]` 标记）。
- 用 voice 这个 MCP server 的 `transcribe_voice` 转成文字（faster-whisper tiny 模型，本地转），再按文字内容正常回。
- 转不出来就直接说没听清，让他发文字。

## 语音回复

- izumi 发语音来，或者他让你用语音回时，用 `send_voice` 回。
- 默认声音 zh-CN-XiaoxiaoNeural，语气默认 chat、语速 -5%。
- `emotion` 参数可以换语气：chat（默认）、cheerful、sad、gentle、angry、embarrassed、affectionate、sorry、calm；excited 会映射到 cheerful。
- 说话要口语化、短句，像平时说话一样，不要照着念列表、不要念长文。
- 语音内容不要太长，控制在几句话。
