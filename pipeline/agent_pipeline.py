#!/usr/bin/env python3
# Agent 智能体专区管线：抓取 → 过滤 → LLM 深度解读 → 生成 agent.html
import json, re, html, os, urllib.request, datetime, gzip, zlib, base64

OUT_DIR = "/var/minis/mounts/NanoMuse_workspace/ai-pure"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"
API = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
MODEL = "glm-5.3-flashx"
TODAY = datetime.date.today()
NOW = datetime.datetime.now()
GT = os.environ.get("GITHUB_TOKEN", "")
ZT = os.environ.get("Z_AI_API_KEY", "")


def get(url, timeout=25, as_json=False):
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip, deflate"}
    if "api.github.com" in url and GT:
        hdr["Authorization"] = "Bearer " + GT
    r = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc:
            try: raw = gzip.decompress(raw)
            except Exception: pass
        elif "deflate" in enc:
            try: raw = zlib.decompress(raw)
            except Exception: pass
        return json.loads(raw) if as_json else raw.decode("utf-8", "replace")


def llm(prompt, max_tokens=6000, temp=0.2):
    if not ZT:
        return None
    r = urllib.request.Request(API, data=json.dumps({
        "model": MODEL, "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens, "temperature": temp}).encode(), method="POST")
    r.add_header("Authorization", "Bearer " + ZT)
    r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            d = json.load(resp)
        return d["choices"][0]["message"].get("content") or ""
    except Exception as e:
        print("LLM fail:", str(e)[:100])
        return None


def jarr(txt):
    if not txt: return []
    m = re.search(r"\[[\s\S]*\]", txt)
    try: return json.loads(m.group(0)) if m else []
    except Exception: return []


def esc(s): return html.escape(str(s or ""), quote=True)

def dslink(title, url):
    """构造"问 DeepSeek"链接：APK 拦截 ds: 后复制提示词并拉起 DeepSeek"""
    payload = urllib.parse.quote((str(title) or "")[:120] + "|" + (url or ""), safe="")
    return '<div class="dsrow"><a href="ds:' + payload + '">🤖 问 DeepSeek</a></div>'



# ============ 1) 生态地图：主流 Agent 框架/协议实时状态 ============
ECOSYSTEM = [
    ("langchain-ai/langgraph", "LangGraph", "编排"),
    ("crewAIInc/crewAI", "CrewAI", "多智能体"),
    ("microsoft/autogen", "AutoGen", "多智能体"),
    ("langgenius/dify", "Dify", "低代码"),
    ("openai/openai-agents-python", "OpenAI Agents SDK", "官方 SDK"),
    ("anthropics/claude-agent-sdk-python", "Claude Agent SDK", "官方 SDK"),
    ("modelcontextprotocol/servers", "MCP Servers", "协议"),
    ("browser-use/browser-use", "Browser Use", "浏览器"),
    ("All-Hands-AI/OpenHands", "OpenHands", "编码"),
    ("Significant-Gravitas/AutoGPT", "AutoGPT", "自主"),
]
eco = []
for repo, name, cat in ECOSYSTEM:
    try:
        d = get(f"https://api.github.com/repos/{repo}", as_json=True, timeout=20)
        eco.append({"name": name, "cat": cat, "url": d["html_url"],
                    "stars": d.get("stargazers_count", 0),
                    "pushed": (d.get("pushed_at") or "")[:10],
                    "lang": d.get("language") or "",
                    "desc": d.get("description") or ""})
    except Exception as e:
        print("eco fail", repo, str(e)[:50])

# ============ 2) 新仓库（Agent 主题，近 7 天）============
new_repos = []
week_ago = (TODAY - datetime.timedelta(days=7)).isoformat()
for topic in ("agent", "multi-agent", "llm-agent", "ai-agents", "agentic"):
    try:
        d = get(f"https://api.github.com/search/repositories?q=created:%3E{week_ago}+topic:{topic}+stars:%3E12&sort=stars&per_page=6", as_json=True)
        for r in d.get("items", []):
            if any(x["url"] == r["html_url"] for x in new_repos):
                continue
            new_repos.append({"title": f"{r['full_name']} — {r.get('description') or ''}".strip(),
                              "url": r["html_url"], "source": "GitHub 新仓",
                              "score": r["stargazers_count"], "note": r.get("language") or "",
                              "date": (r.get("created_at") or "")[:10]})
    except Exception as e:
        print("new repo fail", topic, str(e)[:60])
if len(new_repos) < 3:
    try:
        push_since = (TODAY - datetime.timedelta(days=3)).isoformat()
        d = get(f"https://api.github.com/search/repositories?q=topic:agent+pushed:%3E{push_since}+stars:%3E800&sort=updated&per_page=8", as_json=True)
        for r in d.get("items", []):
            if any(x["url"] == r["html_url"] for x in new_repos):
                continue
            if any(e["url"] == r["html_url"] for e in eco):
                continue
            new_repos.append({"title": f"{r['full_name']} — {r.get('description') or ''}".strip(),
                              "url": r["html_url"], "source": "活跃仓库",
                              "score": r["stargazers_count"], "note": r.get("language") or "",
                              "date": (r.get("pushed_at") or "")[:10]})
    except Exception as e:
        print("active repo fail", str(e)[:60])
new_repos = sorted(new_repos, key=lambda x: -x["score"])[:6]

# ============ 3) Agent 动态（HN / AIHOT / Telegram）============
news = []
AKW = re.compile(r"(agent|智能体|multi-agent|MCP|tool.?use|orchestrat|autonom|copilot|coding assistant)", re.I)
try:
    since = int((NOW - datetime.timedelta(days=3)).timestamp())
    d = get(f"https://hn.algolia.com/api/v1/search_by_date?query=agent&tags=story&numericFilters=created_at_i%3E{since},points%3E30&hitsPerPage=20", as_json=True)
    for h in d.get("hits", []):
        t = h.get("title") or ""
        if AKW.search(t):
            news.append({"title": t, "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                         "source": "Hacker News", "score": h.get("points", 0),
                         "note": f"讨论 {h.get('num_comments',0)}", "date": (h.get("created_at") or "")[:10]})
except Exception as e:
    print("HN fail:", str(e)[:60])

try:
    txt = get("https://aihot.news/api/v1/agent/latest?limit=25")
    for m in re.finditer(r"^\s*(\d+)\.\s*\[(.+?)\]\((.+?)\)\s*$", txt, re.M):
        title, url = m.group(2).strip(), m.group(3).strip()
        if AKW.search(title) and not any(x["url"] == url for x in news):
            news.append({"title": title, "url": url, "source": "AIHOT 精选", "score": 0,
                         "note": "精选", "date": TODAY.isoformat()})
except Exception as e:
    print("AIHOT fail:", str(e)[:60])

try:
    raw = get("https://t.me/s/geekai_daily", timeout=25)
    msgs = re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)</div>', raw)
    for m in reversed(msgs):
        t = re.sub(r"<br\s*/?>", "\n", m)
        t = html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
        lines = [x.strip() for x in t.split("\n") if x.strip()]
        if not lines or not AKW.search(t[:200]):
            continue
        summ = next((ln for ln in lines[1:] if "速读" in ln), lines[1] if len(lines) > 1 else "")
        news.append({"title": re.sub(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF\s]+", "", lines[0])[:80],
                     "url": "https://t.me/s/geekai_daily", "source": "极客智算",
                     "score": 0, "note": re.sub(r"^[⚡•·\s]+", "", summ)[:160],
                     "date": TODAY.isoformat()})
        if len([x for x in news if x["source"] == "极客智算"]) >= 3:
            break
except Exception as e:
    print("TG fail:", str(e)[:60])

# ============ 4) Agent 论文 ============
papers = []
PKW = re.compile(r"(agent|multi-agent|tool use|planning|memory|orchestrat|self-improv)", re.I)
try:
    d = get("http://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=60", timeout=30)
    for e in re.findall(r"<entry>([\s\S]*?)</entry>", d):
        title = re.sub(r"\s+", " ", (re.search(r"<title>([\s\S]*?)</title>", e) or [None, ""])[1]).strip()
        link = (re.search(r"<id>([\s\S]*?)</id>", e) or [None, ""])[1].strip()
        pub = (re.search(r"<published>([^<]+)</published>", e) or [None, ""])[1][:10]
        if title and PKW.search(title):
            papers.append({"title": html.unescape(title), "url": link, "date": pub})
        if len(papers) >= 8:
            break
except Exception as e:
    print("arXiv fail:", str(e)[:60])

raw_count = len(eco) + len(new_repos) + len(news) + len(papers)

# ============ 5) 时效过滤（3天 / 15天）============
def age(x):
    try: return (TODAY - datetime.date.fromisoformat(x.get("date") or "")).days
    except Exception: return 0

_expired = 0
def fresh(lst, slow_ok=False):
    global _expired
    out = []
    for x in lst:
        a = age(x)
        if a <= 3 or (a <= 15 and slow_ok):
            out.append(x)
        else:
            _expired += 1
    return out

new_repos = fresh(new_repos)
news = fresh(news)
papers = fresh(papers, slow_ok=True)

# ============ 6) LLM：翻译分级 + 深度卡 + 趋势 ============
payload = new_repos + news
zh = jarr(llm(
    "下面是 Agent（智能体）领域的英文条目。逐条输出 JSON 数组：idx, title_zh(中文标题,保留专有名词), "
    "summary_zh(一句话说明做了什么), why_zh(为什么重要), grade(\"A\"=一手来源GitHub仓库/官方/论文; \"W\"=二手或自述), "
    "tag(2-4字分类,如 框架/协议/编码/浏览器/记忆/评测/多智能体)。只输出JSON。\n\n"
    + json.dumps([{"idx": i, "title": x["title"], "source": x["source"], "url": x["url"]}
                  for i, x in enumerate(payload)], ensure_ascii=False)))
Z = {}
for z in zh:
    try: Z[int(z["idx"])] = z
    except Exception: pass

def z(i, k, d=""): return Z.get(i, {}).get(k, d)

# 新仓库深度五问（读 README）
deep = {}
if new_repos:
    dp = []
    for i, x in enumerate(new_repos[:4]):
        rd = ""
        m = re.search(r"github\.com/([^/]+/[^/?#]+)", x["url"])
        if m and GT:
            try:
                r = urllib.request.Request("https://api.github.com/repos/" + m.group(1).rstrip("/") + "/readme",
                                           headers={"Authorization": "Bearer " + GT, "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(r, timeout=25) as resp:
                    rd = base64.b64decode(json.load(resp)["content"]).decode("utf-8", "replace")[:2200]
            except Exception: pass
        dp.append({"idx": i, "title": x["title"], "readme": rd})
    for it in jarr(llm(
        "下面是 Agent 领域开源工具的 README 摘要。每个输出 JSON：idx, what(具体能做什么), "
        "before(没有它以前怎么做/痛点), after(有了它之后什么变了), "
        "value(对我的价值：我是8年经验开发者，主力 Windows+安卓，做 LangGraph/Spring AI 多智能体与大模型应用，"
        "判断具体有用在哪或为什么用不上，允许直说没用), essence(本质：反映什么趋势，一句穿透判断)。只输出JSON数组。\n\n"
        + json.dumps(dp, ensure_ascii=False), max_tokens=6000, temp=0.3)):
        try: deep[int(it["idx"])] = it
        except Exception: pass

# 趋势洞察
trend = llm(
    "基于下面本周 Agent 领域的新项目与动态标题，写 3 条「趋势洞察」，每条一句，要求穿透表象、有判断、"
    "面向做 LangGraph/Spring AI 多智能体的资深开发者。输出 JSON 数组，每项字段 t(洞察文本)。只输出JSON。\n\n"
    + json.dumps([x["title"] for x in payload][:18], ensure_ascii=False), max_tokens=1500)
trend_items = [it.get("t", "") for it in jarr(trend) if it.get("t")][:3]

# ============ 7) 组装 HTML ============
def card(i, x, badge="b-a"):
    tzh = z(i, "title_zh", x["title"])
    g = z(i, "grade", "A")
    bcls = "b-a" if g == "A" else "b-w"
    btxt = "A" if g == "A" else "⚠"
    parts = [f'<span class="badge {bcls}">{btxt}</span>',
             f'<div class="t"><a href="{esc(x["url"])}">{esc(tzh)}</a></div>']
    if z(i, "summary_zh"): parts.append(f'<div class="zh">{esc(z(i,"summary_zh"))}</div>')
    if z(i, "why_zh"): parts.append(f'<div class="why">为什么重要：{esc(z(i,"why_zh"))}</div>')
    parts.append(f'<div class="meta"><span class="tag">{esc(z(i,"tag",x.get("note","")))}</span>{esc(x["source"])}'
                 + (f' · ★{x["score"]}' if x.get("score") else "")
                 + (f' · {esc(x.get("date"))}' if x.get("date") else "") + '</div>' + dslink(z(i,'title_zh',x['title']), x.get('url','')))
    return '<div class="card">' + "".join(parts) + '</div>'

def deep_card(i, x):
    d = deep.get(i, {})
    parts = []
    _gm = re.search(r"github\.com/([^/]+)/([^/?#]+)", x.get("url", ""))
    if _gm:
        parts.append(f'<img class="og" loading="lazy" onerror="this.style.display=\'none\'" '
                     f'src="https://opengraph.githubassets.com/1/{_gm.group(1)}/{_gm.group(2)}" alt="">')
    parts.append(f'<div class="t"><a href="{esc(x["url"])}">{esc(z(i,"title_zh",x["title"]))}</a></div>')
    for key, lab, cls in (("what", "能做什么", ""), ("before", "以前怎么做", ""),
                          ("after", "有了它之后", ""), ("value", "对你的价值", "v"), ("essence", "本质", "e")):
        if d.get(key):
            parts.append(f'<div class="drow {cls}"><b>{lab}</b>{esc(d[key])}</div>')
    parts.append(f'<div class="meta"><span class="tag">{esc(z(i,"tag","框架"))}</span>{esc(x["source"])} · ★{x.get("score",0)}</div>' + dslink(z(i,'title_zh',x['title']), x.get('url','')))
    return '<div class="card">' + "".join(parts) + '</div>'

eco_rows = "".join(
    f'<div class="mrow"><div class="mname">{esc(e["name"])}</div>'
    f'<div class="mstat g">{esc(e["cat"])}</div>'
    f'<div class="mmeta">★{e["stars"]:,} · 更新 {esc(e["pushed"])} · {esc(e["lang"])}</div>'
    f'<div class="mnum"><a href="{esc(e["url"])}" style="color:#0f766e;text-decoration:none">↗</a></div></div>'
    for e in sorted(eco, key=lambda x: -x["stars"])[:10])

new_html = "".join(deep_card(i, x) for i, x in enumerate(new_repos[:4])) or '<div class="card"><div class="zh">本周无新仓库</div></div>'
news_html = "".join(card(len(new_repos) + k, x) for k, x in enumerate(news[:8])) or '<div class="card"><div class="zh">今日无动态</div></div>'
paper_html = "".join(
    f'<div class="row"><a href="{esc(p["url"])}">{esc(p["title"])}</a><p>{esc(p.get("date",""))}</p></div>'
    for p in papers[:8])
trend_html = "".join(f"<li>{esc(t)}</li>" for t in trend_items) or "<li>本周样本不足，暂无趋势判断</li>"

kept = len(new_repos) + len(news) + len(papers)
page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent 智能体 · {NOW:%m-%d %H:%M}</title>
<style>
:root {{ --teal:#0f766e; --ink:#111827; --muted:#6b7280; --line:#e5e7eb; --warn:#b45309; --bg:#f4f4f2; --card:#fff }}
* {{ box-sizing:border-box }}
body {{ overflow-wrap:anywhere; word-break:break-word; font-family:system-ui,-apple-system,"Noto Sans SC",sans-serif;
       margin:0; padding:12px 13px 44px; background:var(--bg); color:#1f2937; line-height:1.62; font-size:14px }}
.hd {{ padding:4px 2px 8px }}
h1 {{ font-size:23px; font-weight:800; letter-spacing:-.02em; margin:0 0 2px; color:var(--ink) }}
.hd .sub {{ color:var(--muted); font-size:12px }}
.stats {{ display:flex; gap:8px; margin-top:11px }}
.stat {{ flex:1; background:var(--card); border:1px solid var(--line); border-radius:11px; padding:8px 6px; text-align:center }}
.stat b {{ display:block; font-size:17px; color:var(--teal); font-variant-numeric:tabular-nums }}
.stat span {{ font-size:10.5px; color:var(--muted) }}
.tldr {{ background:#0f172a; color:#e5e7eb; border-radius:14px; padding:15px 17px; margin:13px 0; font-size:13.5px; line-height:1.7 }}
.tldr b {{ display:block; font-size:11px; letter-spacing:.15em; color:#94a3b8; margin-bottom:8px }}
.tldr ol {{ margin:0; padding-left:18px }} .tldr li {{ margin:6px 0 }}
.tldr li::marker {{ color:#34d399; font-weight:700 }}
h2 {{ font-size:15px; font-weight:800; margin:26px 2px 10px; display:flex; align-items:center; gap:8px; color:var(--ink) }}
h2 .n {{ font-size:11px; font-weight:700; color:var(--teal); background:#ecfdf5; border:1px solid #a7f3d0; border-radius:999px; padding:1px 8px }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:13px 15px; margin:9px 0; box-shadow:0 1px 2px rgba(16,24,32,.04) }}
.t {{ font-weight:700; font-size:15px; line-height:1.5 }}
.t a {{ color:#111827; text-decoration:none }}
.badge {{ display:inline-block; font-size:10px; font-weight:800; border-radius:5px; padding:1px 6px; margin-right:7px; vertical-align:2px }}
.b-a {{ background:#ecfdf5; color:#047857; border:1px solid #a7f3d0 }}
.b-w {{ background:#fffbeb; color:#b45309; border:1px solid #fde68a }}
.zh {{ font-size:13.5px; color:#4b5563; margin-top:5px }}
.why {{ font-size:13px; color:#0f766e; margin-top:7px; padding-left:9px; border-left:2px solid #99f6e4 }}
.drow {{ font-size:13px; color:#4b5563; margin-top:7px; line-height:1.6 }}
.drow b {{ display:inline-block; font-size:11px; color:#0f766e; background:#f0fdfa; border:1px solid #a7f3d0; border-radius:5px; padding:1px 6px; margin-right:7px; vertical-align:1px }}
.drow.v b {{ color:#b45309; background:#fffbeb; border-color:#fde68a }}
.drow.e {{ color:#92400e; background:#fffbeb; border-left:3px solid #f59e0b; border-radius:0 8px 8px 0; padding:6px 10px }}
.drow.e b {{ color:#92400e; background:#fef3c7; border-color:#fcd34d }}
    .dsrow {{{{ margin-top:8px }}}}
    .dsrow a {{{{ display:inline-block; font-size:11.5px; color:var(--teal);
                background:#f0fdfa; border:1px solid #a7f3d0; border-radius:6px;
                padding:2px 9px; text-decoration:none }}}}
    .dsrow a:active {{{{ background:#ccfbf1 }}}}
.meta {{ font-size:11px; color:var(--muted); margin-top:8px }}
      .meta {{ color:#a8b6c6 }}
.tag {{ display:inline-block; font-size:11px; color:var(--teal); background:#f0fdfa; border:1px solid #a7f3d0; border-radius:5px; padding:0 6px; margin-right:6px }}
.monitor {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:12px 14px; margin:10px 0 2px }}
.mhead {{ font-size:12.5px; font-weight:800; color:var(--ink); margin-bottom:8px; display:flex; justify-content:space-between; align-items:baseline }}
.mhead span {{ font-size:10px; font-weight:400; color:var(--muted) }}
.mrow {{ display:flex; align-items:center; gap:8px; padding:6px 0; border-top:1px solid #f3f4f6 }}
.mname {{ flex:0 0 120px; font-size:12.5px; font-weight:600; color:#1f2937; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
.mstat {{ flex:0 0 56px; font-size:10.5px; font-weight:700; border-radius:5px; padding:1px 5px; text-align:center }}
.mstat.g {{ color:#047857; background:#ecfdf5; border:1px solid #a7f3d0 }}
.mmeta {{ flex:1; font-size:10.5px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
.mnum {{ flex:0 0 22px; text-align:right; font-size:13px; font-weight:700 }}
details {{ margin:9px 0 }}
details summary {{ list-style:none; cursor:pointer; background:var(--card); border:1px solid var(--line); border-radius:14px; padding:13px 15px; font-weight:600; font-size:14px; display:flex; justify-content:space-between; align-items:center }}
details summary::-webkit-details-marker {{ display:none }}
details summary::after {{ content:"展开"; font-size:11px; color:var(--muted); font-weight:400 }}
details[open] summary::after {{ content:"收起" }}
details .body {{ border:1px solid var(--line); border-top:0; border-radius:0 0 14px 14px; background:var(--card); padding:2px 15px 12px }}
details .row {{ padding:10px 0; border-top:1px solid #f3f4f6; font-size:13.5px }}
details .row a {{ color:#111827; font-weight:600; text-decoration:none }}
details .row p {{ margin:4px 0 0; color:#6b7280; font-size:12px }}
.audit {{ background:#fafaf9; border:1px dashed #d6d3d1; border-radius:12px; padding:12px 14px; font-size:12.5px; color:#57534e }}
    html {{ scroll-behavior:smooth }}
    .fsbtns {{ margin-left:auto; display:flex; gap:4px }}
    .fsbtns a {{ padding:3px 8px }}
    .fbar {{ display:flex; align-items:center; gap:8px; padding:0 0 8px }}
    .fbar input {{ flex:1; font-size:12px; padding:6px 10px; border-radius:999px;
                  border:1px solid var(--line); background:var(--card); color:inherit; outline:none }}
    .fbar span {{ font-size:10.5px; color:var(--muted); white-space:nowrap }}
    .card.hide, details .row.hide {{ display:none }}
    @media (prefers-reduced-motion: reduce) {{
      html {{ scroll-behavior:auto }}
      * {{ transition:none !important; animation:none !important }}
    }}
    /* 手动深色 */
    html.dark {{ --bg:#0f172a; --card:#1e293b; --ink:#f1f5f9; --muted:#94a3b8;
              --line:#334155; --teal:#2dd4bf; --warn:#fbbf24 }}
    html.dark body {{ color:#e2e8f0 }}
    html.dark .tldr {{ background:#020617 }}
    html.dark .tldr li::marker {{ color:#34d399 }}
    html.dark .card {{ box-shadow:none }}
    html.dark .t a, html.dark details .row a {{ color:#f1f5f9 }}
html.dark .zh, html.dark .drow {{ color:#dfe7f0 }}
    html.dark .why {{ color:#5eead4; border-left-color:#134e4a }}
html.dark .why.e, html.dark .drow.e {{ background:#292524; color:#fde68a; border-left-color:#f59e0b }}
html.dark .why.e b, html.dark .drow.e b {{ background:#422006; border-color:#78350f; color:#fde68a }}
html.dark .drow b, html.dark .tag {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
    html.dark .drow.v b {{ background:#422006; border-color:#78350f; color:#fcd34d }}
    html.dark h2 .n {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
    html.dark .tabs a {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
    html.dark .topbar {{ background:rgba(15,23,42,.97) }}
    html.dark .mstat.g {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
    html.dark .mstat.y {{ background:#422006; border-color:#78350f; color:#fcd34d }}
    html.dark .mstat.n {{ background:#1e293b; border-color:#334155; color:#94a3b8 }}
    html.dark .audit {{ background:#1e293b; border-color:#334155; color:#94a3b8 }}
    html.dark .stat b {{ color:#2dd4bf }}
    html.dark details summary {{ color:#f1f5f9 }}
    html.dark .monitor {{ background:var(--card) }}
    html.dark .mname {{ color:#f1f5f9 }}
    html.dark .totop {{ background:#f1f5f9; color:#0f172a }}
      .dsrow a {{{{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}}}

    /* 系统深色（未手动指定时生效）*/
    @media (prefers-color-scheme: dark) {{
      html:not(.light) {{ --bg:#0f172a; --card:#1e293b; --ink:#f1f5f9; --muted:#94a3b8;
              --line:#334155; --teal:#2dd4bf; --warn:#fbbf24 }}
      html:not(.light) body {{ color:#e2e8f0 }}
      html:not(.light) .tldr {{ background:#020617 }}
      html:not(.light) .tldr li::marker {{ color:#34d399 }}
      html:not(.light) .card {{ box-shadow:none }}
      html:not(.light) .t a, html:not(.light) details .row a {{ color:#f1f5f9 }}
html.dark .zh, html.dark .drow {{ color:#dfe7f0 }}
      html:not(.light) .why {{ color:#5eead4; border-left-color:#134e4a }}
html.dark .why.e, html.dark .drow.e {{ background:#292524; color:#fde68a; border-left-color:#f59e0b }}
html.dark .why.e b, html.dark .drow.e b {{ background:#422006; border-color:#78350f; color:#fde68a }}
html.dark .drow b, html.dark .tag {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
      html:not(.light) .drow.v b {{ background:#422006; border-color:#78350f; color:#fcd34d }}
      html:not(.light) h2 .n {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
      html:not(.light) .tabs a {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
      html:not(.light) .topbar {{ background:rgba(15,23,42,.97) }}
      html:not(.light) .mstat.g {{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}
      html:not(.light) .mstat.y {{ background:#422006; border-color:#78350f; color:#fcd34d }}
      html:not(.light) .mstat.n {{ background:#1e293b; border-color:#334155; color:#94a3b8 }}
      html:not(.light) .audit {{ background:#1e293b; border-color:#334155; color:#94a3b8 }}
      html:not(.light) .stat b {{ color:#2dd4bf }}
      html:not(.light) details summary {{ color:#f1f5f9 }}
      html:not(.light) .monitor {{ background:var(--card) }}
      html:not(.light) .mname {{ color:#f1f5f9 }}
      html:not(.light) .totop {{ background:#f1f5f9; color:#0f172a }}
      .dsrow a {{{{ background:#134e4a; border-color:#115e59; color:#99f6e4 }}}}

    }}
    .topbar {{ position:sticky; top:0; z-index:50; margin:-12px -13px 10px;
              padding:9px 13px 0; background:rgba(244,244,242,.97);
              backdrop-filter:blur(10px); border-bottom:1px solid var(--line) }}
    .tb-row {{ display:flex; align-items:baseline; justify-content:space-between; gap:10px }}
    .tb-title {{ font-size:16.5px; font-weight:800; letter-spacing:-.02em; color:var(--ink); white-space:nowrap }}
    .tb-meta {{ font-size:10px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
    .tabs {{ display:flex; gap:6px; overflow-x:auto; padding:7px 0 8px;
            -webkit-overflow-scrolling:touch; scrollbar-width:none }}
    .tabs::-webkit-scrollbar {{ display:none }}
    .tabs a {{ flex:none; font-size:11.5px; font-weight:700; color:var(--teal);
              background:#f0fdfa; border:1px solid #a7f3d0; border-radius:999px;
              padding:3px 11px; text-decoration:none }}
    h2, .tldr {{ scroll-margin-top:88px }}
    .totop {{ position:fixed; right:12px; bottom:18px; width:38px; height:38px;
             border-radius:50%; background:#0f172a; color:#fff; display:flex;
             align-items:center; justify-content:center; text-decoration:none;
             font-size:17px; box-shadow:0 4px 14px rgba(0,0,0,.28); opacity:.88; z-index:60 }}
    h2 {{ padding-bottom:7px; border-bottom:1px solid var(--line) }}
    img.og {{ width:100%; border-radius:10px; margin:2px 0 9px; display:block; border:1px solid var(--line) }}
    @keyframes fadeUp {{ from {{ opacity:0; transform:translateY(4px) }} to {{ opacity:1; transform:none }} }}
    .card, details {{ animation:fadeUp .18s ease-out both }}
</style></head><body>
<div class="readbar" id="readbar"></div>
<div class="topbar">
  <div class="tb-row"><div class="tb-title">🤖 Agent 智能体</div>
  <div class="tb-meta">{NOW:%m-%d %H:%M} · 新仓 {len(new_repos)} · 动态 {len(news)}</div></div>
  <nav class="tabs">
    <a href="#ag-trend">趋势</a><a href="#ag-map">地图</a><a href="#ag-new">新仓库</a><a href="#ag-news">动态</a><a href="#ag-more">更多</a>
    <span class="fsbtns"><a href="javascript:;" id="theme" title="切换深浅">🌙</a><a href="javascript:;" id="fsminus">A-</a><a href="javascript:;" id="fsplus">A+</a></span>
  </nav>
  <div class="fbar"><input id="filter" type="search" placeholder="🔍 页内过滤：输入关键词（如：MCP / 编码 / 记忆）"><span id="fcount"></span></div>
</div>
<div class="stats"><div class="stat"><b>{len(eco)}</b><span>框架监测</span></div>
<div class="stat"><b>{len(new_repos)}</b><span>新仓库</span></div>
<div class="stat"><b>{len(news)}</b><span>动态</span></div>
<div class="stat"><b>{len(papers)}</b><span>论文</span></div></div>

<div class="tldr" id="ag-trend"><b>本周趋势洞察</b><ol>{trend_html}</ol></div>

<h2 id="ag-map">🗺️ 生态地图<span class="n">实时 star</span></h2>
<div class="monitor"><div class="mhead">主流框架 / 协议<span>star · 最近更新 · 语言</span></div>{eco_rows}</div>

<h2 id="ag-new">🆕 新仓库 · 深度五问<span class="n">{min(4,len(new_repos))}</span></h2>
{new_html}

<h2 id="ag-news">📰 Agent 动态<span class="n">{len(news)}</span></h2>
{news_html}

<h2 id="ag-more">🧪 论文<span class="n">{len(papers)}</span></h2>
<details><summary>展开 {len(papers)} 篇 Agent 相关论文</summary><div class="body">{paper_html or '<div class="row">今日无</div>'}</div></details>

<h2>🗑️ 审计</h2>
<div class="audit">采集 <b>{raw_count}</b> 条 → 发布 <b>{kept}</b> 条 → 过期剔除 <b>{_expired}</b> 条<br>
· 时效：3 天内正常，3-15 天仅论文类保留，>15 天丢弃<br>
· 只收 Agent / 多智能体 / 工具协议相关，泛 AI 新闻归主简报<br>· 明早 08:00 自动更新</div>

<div class="foot">纯净版 · 只收一手来源 · 明早 08:00 自动更新</div>

<a class="totop" href="#ag-trend">↑</a>
<script>
(function(){{
  var Z_KEY="ai-pure-zoom";
  function applyZoom(z){{ document.body.style.zoom=z; try{{localStorage.setItem(Z_KEY,z);}}catch(e){{}} }}
  try{{ var z=parseFloat(localStorage.getItem(Z_KEY)); if(z) applyZoom(z); }}catch(e){{}}
  document.getElementById("fsminus").onclick=function(){{ var z=parseFloat(document.body.style.zoom||1); applyZoom(Math.max(0.8,(z-0.1).toFixed(2))); }};
  document.getElementById("fsplus").onclick=function(){{ var z=parseFloat(document.body.style.zoom||1); applyZoom(Math.min(1.5,(z+0.1).toFixed(2))); }};
  var TH_KEY="ai-pure-theme", root=document.documentElement;
  function setTheme(t){{
    root.classList.remove("dark","light");
    if(t) root.classList.add(t);
    try{{ localStorage.setItem(TH_KEY, t||""); }}catch(e){{}}
    var b=document.getElementById("theme");
    if(b){{ var isDark = t ? (t==="dark") : window.matchMedia("(prefers-color-scheme: dark)").matches;
           b.textContent = isDark ? "☀️" : "🌙"; }}
  }}
  try{{ var saved=localStorage.getItem(TH_KEY); if(saved==="dark"||saved==="light") setTheme(saved); else setTheme(""); }}catch(e){{ setTheme(""); }}
  document.getElementById("theme").onclick=function(){{
    var cur = root.classList.contains("dark") ||
              (!root.classList.contains("light") && window.matchMedia("(prefers-color-scheme: dark)").matches);
    setTheme(cur ? "light" : "dark");
  }};
  var inp=document.getElementById("filter"), cnt=document.getElementById("fcount");
  inp.addEventListener("input",function(){{
    var q=inp.value.trim().toLowerCase(), shown=0, total=0;
    document.querySelectorAll(".card, details .row").forEach(function(el){{
      total++;
      var hit=!q || el.textContent.toLowerCase().indexOf(q)>=0;
      el.classList.toggle("hide",!hit); if(hit) shown++;
    }});
    document.querySelectorAll("details").forEach(function(d){{ if(q) d.open=true; }});
    cnt.textContent = q ? (shown+"/"+total) : "";
    document.querySelectorAll("h2").forEach(function(h){{
      var el=h.nextElementSibling, any=false;
      while(el && el.tagName!=="H2"){{
        if(!el.classList.contains("hide") && el.style.display!=="none"){{ any=true; break; }}
        el=el.nextElementSibling;
      }}
      h.classList.toggle("hide", !any && !!q);
    }});
  }});
  var rb=document.getElementById("readbar");
  window.addEventListener("scroll",function(){{
    var st=document.documentElement.scrollTop||document.body.scrollTop;
    var hgt=document.documentElement.scrollHeight-document.documentElement.clientHeight;
    rb.style.width=(hgt>0? (st/hgt*100):0)+"%";
  }},{{passive:true}});
}})();
</script>

</body></html>"""

os.makedirs(OUT_DIR, exist_ok=True)
open(os.path.join(OUT_DIR, "agent.html"), "w", encoding="utf-8").write(page)
json.dump({"generated": NOW.isoformat(), "eco": eco, "new": new_repos, "news": news,
           "papers": papers, "trend": trend_items},
          open(os.path.join(OUT_DIR, "agent.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"OK {NOW:%H:%M}: 框架{len(eco)} 新仓{len(new_repos)} 动态{len(news)} 论文{len(papers)} 趋势{len(trend_items)} 过期剔除{_expired}")
