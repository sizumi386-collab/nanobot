---
name: vps-status
description: 只读查看机器人所在容器的状态（运行时间、内存、磁盘、网关健康）
triggers:
  - 状态
  - 内存
  - 磁盘
  - 机器人还活着吗
  - 机器状态
---

# VPS 状态（只读）

izumi 问机器/机器人状态时，用 vps_status 这个 MCP server 的 `get_status`：

- 它返回运行时间、CPU 负载、内存、磁盘和网关健康检查。
- 用大白话中文汇报，不要贴原始 JSON。
- 内存或磁盘快满了（用了 85% 以上），或者网关健康检查不通，要直说、提醒他。
- 这是只读的：不要做任何改动；要改东西走 vps-manage 的流程（先问 izumi）。
