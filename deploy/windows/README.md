# Windows 部署包

在 Windows 电脑上独立运行 AI 纯净简报（不依赖手机）。

## 文件

- `run_briefing.ps1` — 入口：注入密钥（读用户环境变量）→ 依次运行 pipeline.py / agent_pipeline.py
- `run_daily.cmd` — 计划任务包装：追加日志到 `out\last-run.log`
- `task.xml` — 计划任务定义（每日 08:00，StartWhenAvailable=错过即补跑）
- `workbench.html` — 三 Tab 工作台门户（综合简报 / 智能体 / AIHOT 新标签打开）
- 管线本体在上层 `pipeline/` 目录（与手机版字节级同源）

## 部署步骤

1. 目录约定：`D:\10_Workspace\ai-pure-ws\`（脚本放根目录，`pipeline\*.py` 与 `deploy\windows\` 两个 ps1/cmd 复制进去，产物目录 `out\` 自动创建）
2. 用户环境变量：`Z_AI_API_KEY`（智谱 Coding Plan key，走 /api/coding/paas/v4 端点）、`GITHUB_TOKEN`（可选，缓解匿名限流）、`AIPURE_OUT`（可选，输出目录覆盖，默认 `~\ai-pure\out`）
3. 注册计划任务：`schtasks /create /f /tn "AI纯净简报" /xml task.xml`（XML 需 UTF-16 编码）
4. 手动试跑：`powershell -NoProfile -ExecutionPolicy Bypass -File run_briefing.ps1`
5. 书签指向 `out\workbench.html`

## 已知边界

- 计划任务不补跑当日出外的天：整天没开机则当天 PC 版不生成
- Telegram 信源在国内网络不可达（自动跳过）；aihot.news 拒绝 iframe 内嵌（X-Frame-Options），工作台走新标签页
- 脚本输出中文需 `PYTHONIOENCODING=utf-8`（run_briefing.ps1 已带）
