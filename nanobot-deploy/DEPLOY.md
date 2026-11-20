# 在 Altare 上部署 @IzumiDeepSeek_bot

## 准备

- 这个仓库已经传到 GitHub：`sizumi386-collab/nanobot`（公开）。
- 准备好 3 个 key（只填进 Altare 控制台，**不要写进仓库**）：
  - `DEEPSEEK_API_KEY`
  - `TELEGRAM_BOT_TOKEN`
  - `TAVILY_API_KEY`

## Altare 控制台步骤

1. 打开 Altare 控制台（console.altare.gg），进 Default team。
2. 点 **应用** → **创建应用**（或 New app）。
3. 选 **GitHub repository**。如果是第一次，连 GitHub（装 Altare GitHub App，授权 `sizumi386-collab/nanobot` 这个仓库）；也可以直接粘贴公开仓库地址 `https://github.com/sizumi386-collab/nanobot`。
4. **Build and run** 检查：
   - Runtime：**Python 3.13**
   - Install command：`pip install -r requirements.txt`
   - Start command：`python start.py`
5. **地区**选 **Frankfurt（de-fra）**（离 Telegram 机房近）。
6. **大小**：把免费池全部分给这一台——内存 6 GiB、CPU 150%、磁盘 10 GiB（免费档上限，一台就够）。
7. 点创建，第一次部署开始跑。
8. 部署好之后，进 **Deployments → Settings → 环境变量**，加下面 3 个（值从聊天记录里找，不要写进仓库）：
   - `DEEPSEEK_API_KEY`
   - `TELEGRAM_BOT_TOKEN`
   - `TAVILY_API_KEY`
9. 保存环境变量会触发重新部署。等部署成功后去 Telegram 给 @IzumiDeepSeek_bot 发消息测试。

## 启动时会发生什么

- `start.py` 校验 3 个环境变量 → 从 `config.json.template` 生成 `config.json`（600 权限）。
- 定时任务（早 8 点问候、晚 9 点问候、中午 12 点简报）从 `workspace/cron/jobs.json` 写入。
- 贴纸库是空的就自动导入 kupaqi_1、KristenSurge、LLM_Moe 三个公开包（要用到 bot token 调 Telegram API）。
- 给 nanobot 的 Telegram 接收代码打贴纸补丁（每次部署都重新打一次，幂等）。
- 启动 `nanobot gateway`（Telegram 轮询，不需要端口）。

## 看日志 / 排错

- 日志在 Altare 控制台：Apps → nanobot → Deployments → Logs。
- `missing required environment variables`：第 8 步的环境变量没填全。
- `Telegram plugin` 警告：一般不影响，网关启动时如果频道真缺失会再报错。
- 机器人没反应：先看日志里有没有 `bot @IzumiDeepSeek_bot connected`；再检查 token 对不对、allowFrom 是不是只有 8690530807。
- 贴纸库导入失败不影响启动，机器人先跑起来，之后在 Telegram 里让机器人 `add_sticker_pack` 再导一次。

## 日常

- 改技能、人设、定时任务：改仓库里的文件，push 后 Altare 自动重新部署。
- 重启机器人：Altare 控制台点 Restart；或者在 Telegram 里让机器人自己重启（它会先问你确认）。
