---
name: vps-manage
description: 容器管理操作，改状态的动作必须先问 izumi
triggers:
  - 重启机器人
  - 看日志
  - 检查机器
  - 重启服务
---

# VPS 管理

用 vps_manage 这个 MCP server：

- `run_check`：只读检查（uptime、free、df、ps 等白名单命令）。shell 特殊字符会被拒绝，cat 配置文件/token 相关文件会被拒绝——不要绕过。
- `service_logs`：看日志。Altare 上日志在控制台里（Apps -> nanobot -> Deployments -> Logs），本地没有日志文件时工具会告诉你。
- `disk_memory`：磁盘 + 内存摘要。
- `restart_service`：重启机器人。**必须先问 izumi，得到他明确同意后，才能用 confirm=true 调用。** 没有 confirm=true 的调用会被拒绝。

规则：

- 任何改状态的动作（重启、删东西、改配置）都必须先问 izumi，等他明确说可以再做。
- 操作完把结果用大白话告诉他。
