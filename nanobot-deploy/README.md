# NanoBot on Altare

@IzumiDeepSeek_bot 的部署仓库：NanoBot 0.4.1 + DeepSeek `deepseek-flash`，跑在 Altare 免费档上。

## 结构

- `start.py`：启动入口。校验环境变量 → 从模板生成 `config.json` → 导入贴纸库 → 开 Telegram 插件 → 打贴纸接收补丁 → 启动 `nanobot gateway`。
- `config.json.template`：配置模板，密钥全部用 `${...}` 占位符，启动时从环境变量填入。
- `requirements.txt`：`nanobot-ai==0.4.1` + MCP 依赖（fetch 钉在 2026.8.18，勿升级）。
- `Procfile`：`worker: python start.py`。
- `tools/`：5 个自写 MCP server（stickers / vps_status / vps_manage / music / voice）+ 贴纸导入脚本。
- `workspace/`：机器人的人设（SOUL.md）、规则（AGENTS.md）、记忆、8 个技能、定时任务、每日简报脚本。

## 环境变量（在 Altare 控制台填，不要写进仓库）

| 变量 | 说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API key |
| `TELEGRAM_BOT_TOKEN` | @BotFather 给的机器人 token |
| `TAVILY_API_KEY` | Tavily 搜索 key |

## 部署

看 [DEPLOY.md](DEPLOY.md)，按里面的步骤在 Altare 控制台操作。

## 注意

- 这个仓库是公开的，里面没有任何真密钥。`config.json` 是启动时生成的，也在 `.gitignore` 里。
- 不要装 speedtest、SearXNG、Playwright、DiffSinger（明确不要的）。
- 机器人 24/7 在线，Altare 免费档的 App/Bot 不用保活。
