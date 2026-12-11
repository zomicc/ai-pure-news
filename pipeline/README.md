# AI 纯净简报 · 数据管线

配合 Android App（本仓库的 APK）使用的数据生产端：每天定时抓取多个一手信源，
过滤标题党与非 AI 内容，调用大模型翻译成中文并做 A/W 分级，排版成手机可读的简报页面。

## 文件

| 文件 | 用途 |
|---|---|
| `pipeline.py` | 综合简报：8 信源抓取 → 时效/标题党/非AI 过滤 → 中文翻译+分级 → index.html |
| `agent_pipeline.py` | Agent 专区分管线：生态地图 / 新仓库五问深度卡 / Agent 动态 / 论文 / 趋势洞察 → agent.html |

## 信源（8 个，全一手）

Hacker News · GitHub（近7天新仓+活跃仓）· arXiv (cs.AI/cs.CL) · Hugging Face Blog（hf-mirror 镜像）
· DeepSeek 官方 news · AIHOT 精选 API · Google DeepMind RSS · Telegram @geekai_daily 公开预览页

## 运行

```bash
export Z_AI_API_KEY=你的智谱key     # 翻译/摘要/分级（Coding Plan key 需走 /api/coding/paas/v4 端点）
export GITHUB_TOKEN=你的token       # 提高 GitHub API 限额（可选）
python3 pipeline.py                 # 生成 index.html
python3 agent_pipeline.py           # 生成 agent.html
```

## 依赖

Python 3 标准库（无第三方包）。输出目录在脚本内 `OUT_DIR` 常量中配置
（安卓上指向 `/sdcard/NanoMuse_workspace/ai-pure/`，供 App 内 WebView 读取）。

## 设计要点

- 时效三级过滤：≤3 天正常；3-15 天仅高质慢更源（标注「慢更」）；>15 天丢弃
- 标题党/非 AI 主题在源头正则过滤，全部条目可审计
- 来源分级：官方一手 = A；社交平台/自述页 = W（待核实）
- 工具卡「五问深度」：能做什么 / 以前怎么做 / 有了它之后 / 对你的价值 / 本质（读 GitHub README 作依据，允许直说「对你没用」）
- 明暗双主题、页内过滤、锚点导航（Android WebView 适配，规避 file:// 与 MIUI 强制深色的坑）
