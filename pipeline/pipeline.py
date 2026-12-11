#!/usr/bin/env python3
# ai-pure 纯净简报管线 v2：抓取 → 过滤 → LLM 翻译分级 → 生成六段格式 HTML
# 端点：智谱 coding 专用端点（Coding Plan key 必须用这个，通用端点会报 1309）
import json, re, html, urllib.request, datetime, os, sys

OUT_DIR = "/var/minis/mounts/NanoMuse_workspace/ai-pure"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"
API = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions"
MODEL = "glm-5.3-flashx"
TODAY = datetime.date.today()

def get(url, timeout=20, as_json=False):
    import gzip as _gz, zlib as _zl
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip, deflate"}
    if "api.github.com" in url:
        tok = os.environ.get("GITHUB_TOKEN", "")
        if tok:
            hdr["Authorization"] = "Bearer " + tok
    r = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in enc:
            try:
                raw = _gz.decompress(raw)
            except Exception:
                pass
        elif "deflate" in enc:
            try:
                raw = _zl.decompress(raw)
            except Exception:
                pass
        return json.loads(raw) if as_json else raw.decode("utf-8", "replace")

def post_json(url, payload, token, timeout=120):
    r = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    r.add_header("Authorization", "Bearer " + token)
    r.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


# ---------- 0) 信源监控规格 & 状态 ----------
SRC_SPEC = {
    "Hacker News":      {"label": "Hacker News",    "interval_min": 60,    "freq": "每小时", "icon": "🔥"},
    "GitHub 新仓":      {"label": "GitHub 新仓",     "interval_min": 1440,  "freq": "每日",   "icon": "⭐"},
    "arXiv":            {"label": "arXiv 论文",      "interval_min": 1440,  "freq": "每日",   "icon": "📄"},
    "Hugging Face":     {"label": "Hugging Face",   "interval_min": 4320,  "freq": "每 3 天", "icon": "🤗"},
    "DeepSeek 官方":    {"label": "DeepSeek 官方",   "interval_min": 20160, "freq": "不定期", "icon": "🐋"},
    "AIHOT 精选":       {"label": "AIHOT 精选",      "interval_min": 240,   "freq": "4 小时", "icon": "🇨🇳"},
    "Google DeepMind":  {"label": "Google DeepMind", "interval_min": 10080, "freq": "每周",  "icon": "🧠"},
    "Telegram·极客智算": {"label": "极客智算",        "interval_min": 60,    "freq": "每小时", "icon": "✈️"},
}
STATE_PATH = os.path.join(OUT_DIR, "sources-state.json")
try:
    SRC_STATE = json.load(open(STATE_PATH, encoding="utf-8"))
except Exception:
    SRC_STATE = {}

# ---------- 1) 采集 ----------
items = []
try:
    d = get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=15", as_json=True)
    for h in d.get("hits", []):
        url = h.get("url") or ("https://news.ycombinator.com/item?id=" + h["objectID"])
        items.append({"title": h.get("title", ""), "url": url, "source": "Hacker News",
                      "score": h.get("points", 0), "note": f"讨论 {h.get('num_comments',0)} 条",
                      "date": (h.get("created_at") or "")[:10]})
except Exception as e:
    print("HN fail:", e)

try:
    week_ago = (TODAY - datetime.timedelta(days=7)).isoformat()
    for topic in ("ai", "agent"):
        d = get(f"https://api.github.com/search/repositories?q=created:%3E{week_ago}+topic:{topic}+stars:%3E200&sort=stars&per_page=8", as_json=True)
        for r in d.get("items", []):
            if any(x["url"] == r["html_url"] for x in items):
                continue
            items.append({"title": f"{r['full_name']} — {r.get('description') or ''}".strip(),
                          "url": r["html_url"], "source": "GitHub 新仓",
                          "score": r["stargazers_count"], "note": r.get("language") or "",
                          "date": (r.get("created_at") or "")[:10]})
except Exception as e:
    print("GitHub fail:", e)

KW = re.compile(r"(LLM|large language|agent|RAG|multimodal|vision|office|workflow|reasoning|tool use|quantiz)", re.I)
try:
    d = None
    for _att in range(3):
        try:
            d = get("http://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=60", timeout=45)
            break
        except Exception as _e:
            print("arXiv retry", _att + 1, str(_e)[:40])
    if d is None:
        raise RuntimeError("arxiv down")
    d = d
    for e in re.findall(r"<entry>([\s\S]*?)</entry>", d)[:60]:
        title = re.sub(r"\s+", " ", (re.search(r"<title>([\s\S]*?)</title>", e) or [None, ""])[1]).strip()
        link = (re.search(r"<id>([\s\S]*?)</id>", e) or [None, ""])[1].strip()
        if title and KW.search(title):
            _pub = (re.search(r"<published>([^<]+)</published>", e) or [None, ""])[1][:10]
            items.append({"title": html.unescape(title), "url": link, "source": "arXiv",
                          "score": 0, "note": "论文", "date": _pub})
except Exception as e:
    print("arXiv fail:", e, "-> 尝试 OpenAlex 兜底")
    try:
        d3 = (TODAY - datetime.timedelta(days=3)).isoformat()
        oa = get("https://api.openalex.org/works?filter=from_publication_date:" + d3 +
                 "&sort=publication_date:desc&search=large%20language%20model%20OR%20agent%20OR%20RAG&per_page=25", as_json=True)
        for w in oa.get("results", [])[:15]:
            url = ((w.get("primary_location") or {}).get("landing_page_url") or w.get("id") or "")
            if not url:
                continue
            items.append({"title": w.get("title") or "", "url": url,
                          "source": "arXiv" if "arxiv" in url else "OpenAlex",
                          "date": (w.get("publication_date") or "")[:10],
                          "score": 0, "note": "论文"})
        print("OpenAlex 兜底:", len(items))
    except Exception as e2:
        print("OpenAlex fail:", e2)

try:
    d = get("https://deepmind.google/blog/rss.xml")
    for e in re.findall(r"<item>([\s\S]*?)</item>", d)[:4]:
        title = re.sub(r"\s+", " ", (re.search(r"<title>([\s\S]*?)</title>", e) or [None, ""])[1]).strip()
        link = (re.search(r"<link>([\s\S]*?)</link>", e) or [None, ""])[1].strip()
        _pd = (re.search(r"<pubDate>([^<]+)</pubDate>", e) or [None, ""])[1]
        _d = ""
        try:
            from email.utils import parsedate_to_datetime as _p2d
            _d = _p2d(_pd).date().isoformat()
        except Exception:
            _d = ""
        items.append({"title": html.unescape(title), "url": link, "source": "Google DeepMind",
                      "score": 0, "note": "官方博客", "date": _d})
except Exception as e:
    print("DeepMind fail:", e)


# ---------- 5) Hugging Face Blog（经 hf-mirror 镜像，绕过网络限制）----------
try:
    d = get("https://hf-mirror.com/blog/feed.xml")
    entries = re.findall(r"<item>([\s\S]*?)</item>", d)[:25]
    hf_kw = re.compile(r"(model|LLM|agent|diffusion|quantiz|dataset|inference|training|RAG|tool)", re.I)
    cnt = 0
    for e in entries:
        title = re.sub(r"\s+", " ", (re.search(r"<title>([\s\S]*?)</title>", e) or [None, ""])[1]).strip()
        link = (re.search(r"<link>([\s\S]*?)</link>", e) or [None, ""])[1].strip()
        if title and hf_kw.search(title):
            _pd = (re.search(r"<pubDate>([^<]+)</pubDate>", e) or [None, ""])[1]
            _d = ""
            try:
                from email.utils import parsedate_to_datetime as _p2d
                _d = _p2d(_pd).date().isoformat()
            except Exception:
                _d = ""
            items.append({"title": html.unescape(title), "url": link, "source": "Hugging Face",
                          "score": 0, "note": "官方博客", "date": _d})
            cnt += 1
            if cnt >= 4:
                break
except Exception as e:
    print("HF fail:", e)

# ---------- 6) DeepSeek 官方文档 news ----------
try:
    home = get("https://api-docs.deepseek.com/")
    news_links = sorted(set(re.findall(r"(/news/news[0-9]{6}[^\"'\s<]*)", home)))[-3:]
    for nl in news_links:
        url = "https://api-docs.deepseek.com" + nl
        page = get(url, timeout=20)
        m = re.search(r"<h1[^>]*>([^<]+)</h1>", page) or re.search(r"<title>([^<]+)</title>", page)
        title = html.unescape(m.group(1)).strip() if m else nl
        title = re.sub(r"\s*\|.*$", "", title)
        if not title or title in ("DeepSeek", "新闻", "News"):
            title = "DeepSeek 官方公告 " + nl.split("/")[-2]
        _m2 = re.search(r"news(\d{2})(\d{2})(\d{2})", nl)
        _ds = (f"20{_m2.group(1)}-{_m2.group(2)}-{_m2.group(3)}" if _m2 else "")
        items.append({"title": title, "url": url, "source": "DeepSeek 官方", "score": 0,
                      "note": "官方公告", "date": _ds})
except Exception as e:
    print("DeepSeek fail:", e)

# ---------- 7) AIHOT 精选 API（补国产动态，匿名只读）----------
try:
    txt = get("https://aihot.news/api/v1/agent/latest?limit=12")
    for m in re.finditer(r"^\s*(\d+)\.\s*\[(.+?)\]\((.+?)\)\s*$", txt, re.M):
        title, url = m.group(2).strip(), m.group(3).strip()
        if any(x["url"] == url for x in items):
            continue
        items.append({"title": title, "url": url, "source": "AIHOT 精选", "score": 0,
                      "note": "精选摘要", "date": TODAY.isoformat()})
        if len([1 for x in items if x["source"] == "AIHOT 精选"]) >= 6:
            break
except Exception as e:
    print("AIHOT fail:", e)

# ---------- 8) Telegram 极客智算频道（t.me/s 公开页，无需账号，每小时更新）----------
tg_items = []
try:
    import html as _h
    raw = get("https://t.me/s/geekai_daily", timeout=25)
    _dates = re.findall(r'datetime="([^"]+)"', raw)
    if _dates:
        try:
            import datetime as _dtm
            _newest = _dtm.datetime.fromisoformat(_dates[-1].replace("Z", "+00:00"))
            _age_h = (_dtm.datetime.now(_newest.tzinfo) - _newest).total_seconds() / 3600
            if _age_h > 48:
                print(f"Telegram 频道已 {int(_age_h)} 小时未更新，按规则跳过")
                raw = ""
        except Exception:
            pass
    msgs = re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)</div>', raw)
    tg_kw = re.compile(r"(AI|模型|Agent|LLM|大模型|开源|GitHub|Copilot|Claude|GPT|Gemini|DeepSeek|Kimi|Qwen|智算|推理|算力)", re.I)
    for m in reversed(msgs):  # 从新到旧
        t = re.sub(r"<br\s*/?>", "\n", m)
        t = re.sub(r"<[^>]+>", "", t)
        t = _h.unescape(t).strip()
        if not t:
            continue
        lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
        title = lines[0] if lines else ""
        if not tg_kw.search(t[:200]):
            continue
        # 取“3秒速读”或第一条要点做摘要
        summary = ""
        for ln in lines[1:]:
            if "速读" in ln or "盘面事实" in ln or "核心突破" in ln or "痛点" in ln:
                summary = ln
                break
        if not summary and len(lines) > 1:
            summary = lines[1]
        summary = re.sub(r"^[⚡•·\s]+", "", summary)
        title = re.sub(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF\s]+", "", title)
        _cat = ""
        _m3 = re.match(r"【([^】]+)】\s*(.*)", title)
        if _m3:
            _cat, title = _m3.group(1), _m3.group(2)
        tg_items.append({"title": title[:80], "cat": _cat[:14], "summary": summary[:220]})
        if len(tg_items) >= 6:
            break
except Exception as e:
    print("Telegram fail:", str(e)[:100])


raw_count = len(items)


# ---------- 1.2) 记录各源上次更新（含历史状态，跨天保留）----------
import datetime as _dtm2
_now = _dtm2.datetime.now()
for _name, _spec in SRC_SPEC.items():
    _mine = [x for x in items if x["source"] == _name]
    _st = SRC_STATE.get(_name, {})
    _st["day"] = _now.date().isoformat()
    _st["today"] = len(_mine) + (len(tg_items) if _name == "Telegram·极客智算" else 0)
    _dates = [x.get("date") for x in _mine if x.get("date")]
    if _dates:
        _st["last"] = max(_dates)
    if _name == "Telegram·极客智算" and tg_items:
        _st["last"] = _now.date().isoformat()
    if _name == "AIHOT 精选" and _mine:
        _st["last"] = _now.date().isoformat()
    SRC_STATE[_name] = _st
try:
    json.dump(SRC_STATE, open(STATE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
except Exception:
    pass

def _panel_rows():
    rows = []
    from datetime import date as _dd, datetime as _dtm3
    for name, spec in SRC_SPEC.items():
        st = SRC_STATE.get(name, {})
        last = st.get("last") or ""
        try:
            age_d = (_dd.today() - _dd.fromisoformat(last)).days
        except Exception:
            age_d = 999
        iv = spec["interval_min"] / 1440.0
        if spec["freq"] == "不定期":
            light, word = "⚪", "慢更"
        elif age_d <= max(1.0, iv * 1.5):
            light, word = "🟢", "正常"
        elif age_d <= max(3.0, iv * 3):
            light, word = "🟡", "偏慢"
        else:
            light, word = "🔴", "停滞"
        # 上次更新展示
        if age_d == 0:
            last_txt = "今天"
        elif age_d == 1:
            last_txt = "昨天"
        elif age_d < 999:
            last_txt = f"{age_d} 天前"
        else:
            last_txt = "无记录"
        # 下次预计
        if spec["freq"] == "不定斯" or spec["freq"] == "不定期":
            next_txt = "不可预估"
        elif spec["interval_min"] <= 60:
            next_txt = "1 小时内"
        elif spec["interval_min"] <= 240:
            next_txt = "今天内"
        elif spec["interval_min"] <= 1440:
            next_txt = "明天内"
        else:
            next_txt = f"{int(spec['interval_min']/1440)} 天内"
        today_n = st.get("today", 0)
        rows.append((spec["icon"], spec["label"], light, word, last_txt,
                     spec["freq"], next_txt, today_n))
    return rows

# ---------- 1.5) 时效过滤 ----------
HIGH_QUALITY = {"Google DeepMind", "DeepSeek 官方", "Hugging Face", "arXiv"}
def _age(x):
    try:
        import datetime as _d2
        return (_d2.date.today() - _d2.date.fromisoformat(x.get("date") or "")).days
    except Exception:
        return 0
_expired, items2 = 0, []
for x in items:
    a = _age(x)
    if a <= 3:
        items2.append(x)
    elif a <= 15 and x["source"] in HIGH_QUALITY:
        x["slow"] = True          # 慢更但高质，保留并标注
        items2.append(x)
    else:
        _expired += 1
items = items2
if _expired:
    print(f"时效过滤：丢弃 {_expired} 条超过 15 天的旧闻")

# ---------- 2) 规则过滤 ----------
CLICKBAIT = re.compile(r"(震惊|炸裂|疯了|杀疯了|内幕|刚刚，|压哨|秒杀|彻底慌了)")
items = [x for x in items if not CLICKBAIT.search(x["title"])]
AI_KW = re.compile(r"(\bAI\b|LLM|model|agent|GPT|Claude|Gemini|DeepSeek|Kimi|Qwen|GLM|MiniMax|RAG|LLM|神经网络|大模型|模型|智能体|机器学习|训练|推理|量化|多模态|token|diffusion|transformer|neural|OpenAI|Anthropic|Nvidia|GPU)", re.I)
items = [x for x in items if x["source"] in ("arXiv", "GitHub 新仓") or x["source"] == "AIHOT 精选" or AI_KW.search(x["title"])]
papers = [x for x in items if x["source"] in ("arXiv", "OpenAlex")][:8]
_noni = [x for x in items if x["source"] != "arXiv"]
_quota = {"Hacker News": 4, "GitHub 新仓": 3, "AIHOT 精选": 3, "Hugging Face": 2, "DeepSeek 官方": 2, "Google DeepMind": 1}
news, _used = [], set()
for _src, _q in _quota.items():
    _pick = [x for x in _noni if x["source"] == _src][:_q]
    for x in _pick:
        news.append(x); _used.add(id(x))
_rest = sorted([x for x in _noni if id(x) not in _used], key=lambda x: -x["score"])[:5]
news = news + _rest

# ---------- 3) LLM 翻译 + 摘要 + 分级 ----------
def translate(payload):
    token = os.environ.get("Z_AI_API_KEY", "")
    if not token:
        return None
    prompt = ("下面是从一手来源抓到的英文条目标题。请逐条输出 JSON 数组，每项字段："
              "idx(序号), title_zh(中文标题，保留专有名词原文), summary_zh(一句话中文说明做了什么), "
              "why_zh(一句话：为什么重要), essence_zh(一句本质：这件事反映什么趋势、意味着什么，要穿透表象), grade, tag(2-4字中文分类，如 模型/安全/办公/研究/工具/学习)。只输出 JSON，不要解释。\n"
              "grading 判定规则（严格按来源类型，不要因不熟悉某专有名词而降级）：\n"
              "- A：URL 属于官方机构 / 官方博客 / 官方公告（如 *.gov、*.gov.uk、官方域名、GitHub 仓库本身、arXiv 论文页）\n"
              "- W：来自社交平台、自媒体转述、项目自述页（无第三方确认）或明显单一来源\n"
              "- 论文（arXiv）一律 A；GitHub 仓库本身一律 A\n\n"
              + json.dumps([{"idx": i, "title": x["title"], "source": x["source"], "url": x["url"], "note": x.get("note", "")}
                            for i, x in enumerate(payload)], ensure_ascii=False))
    try:
        r = post_json(API, {"model": MODEL, "thinking": {"type": "disabled"},
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": 6000, "temperature": 0.2}, token)
        txt = r["choices"][0]["message"].get("content") or ""
        m = re.search(r"\[[\s\S]*\]", txt)
        if not m:
            return None
        return json.loads(m.group(0))
    except Exception as e:
        print("LLM fail:", str(e)[:120])
        return None

all_items = news + papers
zh = translate(all_items)
by_idx = {}
if zh:
    for z in zh:
        try:
            by_idx[int(z["idx"])] = z
        except Exception:
            pass

def z(i, key, default=""):
    return by_idx.get(i, {}).get(key, default)


def deep_tools(tool_items):
    """对工具类条目：抓 README 真实能力，再让模型输出五问深度解读"""
    token = os.environ.get("Z_AI_API_KEY", "")
    if not token or not tool_items:
        return {}
    payload = []
    for i, x in tool_items:
        rd = ""
        m = re.search(r"github\.com/([^/]+/[^/?#]+)", x.get("url", ""))
        if m:
            repo = m.group(1).rstrip("/")
            try:
                r = urllib.request.Request("https://api.github.com/repos/" + repo + "/readme",
                                           headers={"Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", ""),
                                                    "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(r, timeout=25) as resp:
                    import base64 as _b64
                    rd = _b64.b64decode(json.load(resp)["content"]).decode("utf-8", "replace")[:2500]
            except Exception:
                rd = ""
        payload.append({"idx": i, "title": x["title"], "url": x["url"], "readme": rd})
    prompt = ("下面是几个开源工具的真实 README 摘要。请为每个工具输出 JSON 数组，每项字段：\n"
              "idx(序号), what(这个工具到底能做什么：具体能力/操作，不要空话), "
              "before(没有它时，以前是怎么做的：现状与痛点), "
              "after(有了它之后：什么环节变成什么样), "
              "value(对我的价值：我是一个 8 年经验的开发者，用 Windows + 安卓，日常做 AI Agent 开发、大模型应用、写技术文档与简历，判断这个工具对我具体有用在哪、或为什么用不上), "
              "essence(本质：这个工具反映了什么趋势/范式变化，一句穿透性判断)。\n"
              "要求：具体、有判断、可执行，允许说'对我用处不大'。只输出 JSON 数组。\n\n"
              + json.dumps(payload, ensure_ascii=False))
    try:
        r = post_json(API, {"model": MODEL, "thinking": {"type": "disabled"},
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": 6000, "temperature": 0.3}, token)
        txt = r["choices"][0]["message"].get("content") or ""
        mm = re.search(r"\[[\s\S]*\]", txt)
        if not mm:
            return {}
        out = {}
        for item in json.loads(mm.group(0)):
            try:
                out[int(item["idx"])] = item
            except Exception:
                pass
        return out
    except Exception as e:
        print("deep fail:", str(e)[:120])
        return {}

# ---------- 4) 组装 ----------
def esc(s): return html.escape(str(s or ""), quote=True)

def dslink(title, url):
    """构造"问 DeepSeek"链接：APK 拦截 ds: 后复制提示词并拉起 DeepSeek"""
    payload = urllib.parse.quote((str(title) or "")[:120] + "|" + (url or ""), safe="")
    return '<div class="dsrow"><a href="ds:' + payload + '">🤖 问 DeepSeek</a></div>'


def card(i, x, badge):
    tzh = z(i, "title_zh", x["title"])
    summ = z(i, "summary_zh", "")
    why = z(i, "why_zh", "")
    ess = z(i, "essence_zh", "")
    tag = z(i, "tag", x.get("note", ""))
    stars = f" · ★{x['score']}" if x.get("score") else ""
    _dshow = x.get("date") or ""
    _slowtag = '<span class="tag slow">慢更</span>' if x.get("slow") else ""
    date_html = (f' · {esc(_dshow)}' if _dshow else "")
    badge_html = f'<span class="badge {badge}">{"A" if badge=="b-a" else "⚠"}</span>' if badge else ""
    why_html = f'<div class="why">为什么重要：{esc(why)}</div>' if why else ""
    ess_html = f'<div class="why e">本质：{esc(ess)}</div>' if ess else ""
    summ_html = f'<div class="zh">{esc(summ)}</div>' if summ else ""
    _cls = "card a" if badge == "b-a" else "card"
    return (f'<div class="{_cls}">{badge_html and badge_html}'
            f'<div class="t"><a href="{esc(x["url"])}">{esc(tzh)}</a></div>'
            f'{summ_html}{why_html}{ess_html}'
            f'<div class="meta"><span class="tag">{esc(tag)}</span>{_slowtag}{esc(x["source"])}{stars}{date_html}</div></div>' + dslink(tzh, x.get('url','')))

# 分级
A_items, W_items, tools = [], [], []
for i, x in enumerate(news):
    g = z(i, "grade", "W")
    if x["source"] == "AIHOT 精选":
        g = "A"
    cat = z(i, "tag", "")
    if x["source"] == "GitHub 新仓" or any(k in cat for k in ("办公", "工具", "本地", "学习")):
        tools.append((i, x))
    elif g == "A":
        A_items.append((i, x))
    else:
        W_items.append((i, x))
for k, x in enumerate(papers):
    pi = len(news) + k

_A_cards = [f'<div id="card-A{k}">{card(i, x, "b-a")}</div>' for k, (i, x) in enumerate(A_items)]
A_html = "".join(_A_cards[:5])
if len(_A_cards) > 5:
    A_html += f'<details><summary>展开其余 {len(_A_cards)-5} 条已证实</summary><div class="body">{"".join(_A_cards[5:])}</div></details>'
if not _A_cards:
    A_html = '<div class="card"><div class="zh">今日无 A 级条目</div></div>'
W_html = "".join(
    f'<div class="row"><a href="{esc(x["url"])}">{esc(z(i,"title_zh",x["title"]))}</a>'
    f'<p>{esc(z(i,"summary_zh",""))}</p></div>' for i, x in W_items)
_deep = deep_tools(tools)
def tool_card(i, x):
    d = _deep.get(i, {})
    tzh = z(i, "title_zh", x["title"])
    parts = []
    _gm = re.search(r"github\.com/([^/]+)/([^/?#]+)", x.get("url", ""))
    if _gm:
        parts.append(f'<img class="og" loading="lazy" onerror="this.style.display=\'none\'" '
                     f'src="https://opengraph.githubassets.com/1/{_gm.group(1)}/{_gm.group(2)}" alt="">')
    parts.append(f'<div class="t"><a href="{esc(x["url"])}">{esc(tzh)}</a></div>')
    if d.get("what"): parts.append(f'<div class="drow"><b>能做什么</b>{esc(d["what"])}</div>')
    if d.get("before"): parts.append(f'<div class="drow"><b>以前怎么做</b>{esc(d["before"])}</div>')
    if d.get("after"): parts.append(f'<div class="drow"><b>有了它之后</b>{esc(d["after"])}</div>')
    if d.get("value"): parts.append(f'<div class="drow v"><b>对你的价值</b>{esc(d["value"])}</div>')
    if d.get("essence"): parts.append(f'<div class="drow e"><b>本质</b>{esc(d["essence"])}</div>')
    _dd = x.get("date") or ""
    parts.append(f'<div class="meta"><span class="tag">{esc(z(i,"tag",x.get("note","")))}</span>{esc(x["source"])}{(" · " + esc(_dd)) if _dd else ""}</div>' + dslink(tzh, x.get('url','')))
    return '<div class="card">' + "".join(parts) + '</div>'
tool_html = "".join(tool_card(i, x) for i, x in tools)
paper_html = "".join(
    f'<div class="row"><a href="{esc(x["url"])}">{esc(z(len(news)+k,"title_zh",x["title"]))}</a>'
    f'<p>{esc(z(len(news)+k,"summary_zh",""))}</p></div>' for k, x in enumerate(papers))

# 速览三条
_tSources = A_items[:2] + (W_items[:1] if not A_items else [])
tldr = []
for _tk, (i, x) in enumerate(_tSources):
    _anchor = f"card-A{_tk}" if _tk < 2 and A_items else None
    _txt = esc(z(i, "summary_zh", z(i, "title_zh", x["title"])))
    tldr.append(f'<a href="#{_anchor}">{_txt}</a>' if _anchor else _txt)
tldr_html = "".join(f"<li>{t}</li>" for t in tldr[:3]) or "<li>今日无更多要点</li>"

now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
kept = len(news) + len(papers)
dropped = raw_count - kept


def monitor_panel():
    rows = _panel_rows()
    tr = "".join(
        f'<div class="mrow"><div class="mname">{r[0]} {esc(r[1])}</div>'
        f'<div class="mstat {("g" if r[2]=="🟢" else ("y" if r[2]=="🟡" else ("n" if r[2]=="⚪" else "r")))}">{r[3]}</div>'
        f'<div class="mmeta">{esc(r[4])} · {esc(r[5])} · 下次 {esc(r[6])}</div>'
        f'<div class="mnum">{r[7]}</div></div>' for r in rows)
    return f'<div class="monitor"><div class="mhead">📡 信源监控<span>上次更新 / 频率 / 下次预计 / 今日条数</span></div>{tr}</div>'

def _catcls(c):
    if "开源" in c or "GitHub" in c: return "cg"
    if "金融" in c or "盘面" in c: return "cy"
    return "ct"
tg_html = "".join(
    f'<div class="card">' + (f'<div class="catrow"><span class="tag cat {_catcls(t.get("cat",""))}">{esc(t["cat"])}</span></div>' if t.get("cat") else "")
    + f'<div class="t">{esc(t["title"])}</div>'
    f'<div class="zh">{esc(t["summary"])}</div>'
    f'<div class="meta"><span class="tag">快讯</span>极客智算 · 每小时</div></div>'
    for t in tg_items)

page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 纯净简报 · {now}</title>
  <style>
    :root {{ --teal:#0f766e; --teal2:#0d9488; --ink:#111827; --muted:#6b7280; --line:#e5e7eb;
            --warn:#b45309; --bg:#f4f4f2; --card:#ffffff; }}
    * {{ box-sizing:border-box }}
    body {{ overflow-wrap:anywhere; word-break:break-word;
           font-family:system-ui,-apple-system,"Noto Sans SC",sans-serif;
           margin:0; padding:12px 13px 44px; background:var(--bg); color:#1f2937;
           line-height:1.62; font-size:14px }}
    .hd {{ padding:4px 2px 8px }}
    h1 {{ font-size:23px; font-weight:800; letter-spacing:-.02em; margin:0 0 2px; color:var(--ink) }}
    .hd .sub {{ color:var(--muted); font-size:12px }}
    .stats {{ display:flex; gap:8px; margin-top:11px }}
    .monitor {{ background:var(--card); border:1px solid var(--line); border-radius:14px;
               padding:12px 14px; margin:10px 0 2px }}
    .mhead {{ font-size:12.5px; font-weight:800; color:var(--ink); margin-bottom:8px;
             display:flex; justify-content:space-between; align-items:baseline }}
    .mhead span {{ font-size:10px; font-weight:400; color:var(--muted) }}
    .mrow {{ display:flex; align-items:center; gap:8px; padding:6px 0; border-top:1px solid #f3f4f6 }}
    .mname {{ flex:0 0 132px; font-size:12.5px; font-weight:600; color:#1f2937;
             white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
    .mstat {{ flex:0 0 46px; font-size:10.5px; font-weight:700; border-radius:5px; padding:1px 5px; text-align:center }}
    .mstat.g {{ color:#047857; background:#ecfdf5; border:1px solid #a7f3d0 }}
    .mstat.y {{ color:#b45309; background:#fffbeb; border:1px solid #fde68a }}
    .mstat.r {{ color:#b91c1c; background:#fef2f2; border:1px solid #fecaca }}
    .mstat.n {{ color:#6b7280; background:#f3f4f6; border:1px solid #e5e7eb }}
    .mmeta {{ flex:1; font-size:10.5px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }}
    .mnum {{ flex:0 0 26px; text-align:right; font-size:12px; font-weight:700; color:var(--teal);
            font-variant-numeric:tabular-nums }}

    .stat {{ flex:1; background:var(--card); border:1px solid var(--line); border-radius:11px;
            padding:8px 6px; text-align:center }}
    .stat b {{ display:block; font-size:17px; color:var(--teal); font-variant-numeric:tabular-nums }}
    .stat span {{ font-size:10.5px; color:var(--muted) }}
    .tldr {{ background:#0f172a; color:#e5e7eb; border-radius:14px; padding:15px 17px;
            margin:13px 0; font-size:13.5px; line-height:1.7 }}
    .tldr b {{ display:block; font-size:11px; letter-spacing:.15em; color:#94a3b8; margin-bottom:8px }}
    .tldr ol {{ margin:0; padding-left:18px }}
    .tldr li {{ margin:5px 0 }}
    .tldr li::marker {{ color:#34d399; font-weight:700 }}
    h2 {{ font-size:15px; font-weight:800; margin:26px 2px 10px; display:flex;
         align-items:center; gap:8px; color:var(--ink) }}
    h2 .n {{ font-size:11px; font-weight:700; color:var(--teal); background:#ecfdf5;
            border:1px solid #a7f3d0; border-radius:999px; padding:1px 8px }}
    h2.warn {{ border-left-color:var(--warn) }}
    h2.warn .n {{ color:var(--warn); background:#fffbeb; border-color:#fde68a }}
    .card {{ background:var(--card); border:1px solid var(--line); border-radius:14px;
            padding:13px 15px; margin:9px 0; box-shadow:0 1px 2px rgba(16,24,32,.04) }}
    .t {{ font-weight:700; font-size:15px; line-height:1.5; word-break:break-word }}
    .t a {{ color:#111827; text-decoration:none }}
    .badge {{ display:inline-block; font-size:10px; font-weight:800; border-radius:5px;
             padding:1px 6px; margin-right:7px; vertical-align:2px }}
    .b-a {{ background:#ecfdf5; color:#047857; border:1px solid #a7f3d0 }}
    .b-w {{ background:#fffbeb; color:#b45309; border:1px solid #fde68a }}
    .zh {{ font-size:13.5px; color:#4b5563; margin-top:5px }}
    .why {{ font-size:13px; color:#0f766e; margin-top:7px; padding-left:9px; border-left:2px solid #99f6e4 }}
    .why.e {{ border-left-color:#f59e0b; color:#92400e; background:#fffbeb;
             border-radius:0 8px 8px 0; padding:4px 9px }}
    .drow {{ font-size:13px; color:#4b5563; margin-top:7px; line-height:1.6 }}
    .drow b {{ display:inline-block; font-size:11px; color:#0f766e; background:#f0fdfa;
              border:1px solid #a7f3d0; border-radius:5px; padding:1px 6px;
              margin-right:7px; vertical-align:1px }}
    .drow.v b {{ color:#b45309; background:#fffbeb; border-color:#fde68a }}
    .drow.e {{ color:#92400e; background:#fffbeb; border-left:3px solid #f59e0b;
              border-radius:0 8px 8px 0; padding:6px 10px }}
    .drow.e b {{ color:#92400e; background:#fef3c7; border-color:#fcd34d }}
    .dsrow {{{{ margin-top:8px }}}}
    .dsrow a {{{{ display:inline-block; font-size:11.5px; color:var(--teal);
                background:#f0fdfa; border:1px solid #a7f3d0; border-radius:6px;
                padding:2px 9px; text-decoration:none }}}}
    .dsrow a:active {{{{ background:#ccfbf1 }}}}
    .meta {{ font-size:11px; color:var(--muted); margin-top:8px }}
      .meta {{ color:#a8b6c6 }}
    .tag {{ display:inline-block; font-size:11px; color:var(--teal); background:#f0fdfa;
           border:1px solid #a7f3d0; border-radius:5px; padding:0 6px; margin-right:6px }}
    details {{ margin:9px 0 }}
    details summary {{ list-style:none; cursor:pointer; background:var(--card);
                      border:1px solid var(--line); border-radius:14px; padding:13px 15px;
                      font-weight:600; font-size:14px; display:flex;
                      justify-content:space-between; align-items:center }}
    details summary::-webkit-details-marker {{ display:none }}
    details summary::after {{ content:"展开"; font-size:11px; color:var(--muted); font-weight:400 }}
    details[open] summary::after {{ content:"收起" }}
    details .body {{ border:1px solid var(--line); border-top:0; border-radius:0 0 14px 14px;
                    background:var(--card); padding:2px 15px 12px }}
    details .row {{ padding:10px 0; border-top:1px solid #f3f4f6; font-size:13.5px }}
    details .row a {{ color:#111827; font-weight:600; text-decoration:none }}
    details .row p {{ margin:4px 0 0; color:#6b7280; font-size:13px }}
    .audit {{ background:#fafaf9; border:1px dashed #d6d3d1; border-radius:12px;
             padding:12px 14px; font-size:12.5px; color:#57534e }}
    .audit b {{ color:#1c1917 }}
    .foot {{ color:#a8a29e; font-size:11px; margin-top:30px; text-align:center }}
      html {{ scroll-behavior:smooth }}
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
    html.dark .totop {{ background:#f1f5f9; color:#0f172a }}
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
      html:not(.light) .totop {{ background:#f1f5f9; color:#0f172a }}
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
    .tabs a:active {{ background:#ccfbf1 }}
    h2, .tldr {{ scroll-margin-top:88px }}
    .card.a {{ border-left:3px solid var(--teal2) }}
    .totop {{ position:fixed; right:12px; bottom:18px; width:38px; height:38px;
             border-radius:50%; background:#0f172a; color:#fff; display:flex;
             align-items:center; justify-content:center; text-decoration:none;
             font-size:17px; box-shadow:0 4px 14px rgba(0,0,0,.28); opacity:.88; z-index:60 }}
    .fsbtns {{ margin-left:auto; display:flex; gap:4px }}
    .fsbtns a {{ padding:3px 8px }}
    .fbar {{ display:flex; align-items:center; gap:8px; padding:0 0 8px }}
    .fbar input {{ flex:1; font-size:12px; padding:6px 10px; border-radius:999px;
                  border:1px solid var(--line); background:var(--card); color:inherit; outline:none }}
    .fbar span {{ font-size:10.5px; color:var(--muted); white-space:nowrap }}
    .tldr a {{ color:#e5e7eb; text-decoration:none; border-bottom:1px dashed #475569 }}
    .card.hide, details .row.hide {{ display:none }}
    @media (prefers-reduced-motion: reduce) {{
      html {{ scroll-behavior:auto }}
      * {{ transition:none !important; animation:none !important }}
    }}
    h2 {{ padding-bottom:7px; border-bottom:1px solid var(--line) }}
    .catrow {{ margin-bottom:4px }}
    .tag.cat {{ font-weight:700 }}
    .tag.cat.cg {{ background:#ecfdf5; border-color:#a7f3d0; color:#047857 }}
    .tag.cat.ct {{ background:#f0fdfa; border-color:#99f6e4; color:#0f766e }}
    .tag.cat.cy {{ background:#fffbeb; border-color:#fde68a; color:#b45309 }}
    img.og {{ width:100%; border-radius:10px; margin:2px 0 9px; display:block; border:1px solid var(--line) }}
    @keyframes fadeUp {{ from {{ opacity:0; transform:translateY(4px) }} to {{ opacity:1; transform:none }} }}
    .card, details {{ animation:fadeUp .18s ease-out both }}
    .readbar {{ position:fixed; top:0; left:0; height:2px; background:var(--teal);
               width:0; z-index:99; transition:width .1s linear }}
    h2.hide {{ display:none }}
</style>
</head><body>
<div class="readbar" id="readbar"></div>
<div class="topbar">
  <div class="tb-row"><div class="tb-title">AI 纯净简报</div>
  <div class="tb-meta">{now} · A级 {len(A_items)} · 快讯 {len(tg_items)}</div></div>
  <nav class="tabs">
    <a href="#sec-tldr">速览</a><a href="#sec-flash">快讯</a><a href="#sec-a">已证实</a><a href="#sec-tools">工具</a><a href="#sec-more">更多</a><a href="#sec-sys">系统</a>
    <span class="fsbtns"><a href="javascript:;" id="theme" title="切换深浅">🌙</a><a href="javascript:;" id="fsminus">A-</a><a href="javascript:;" id="fsplus">A+</a></span>
  </nav>
  <div class="fbar"><input id="filter" type="search" placeholder="🔍 页内过滤：输入关键词（如：模型 / 安全 / 星标数）"><span id="fcount"></span></div>
</div>

<div class="stats"><div class="stat"><b>{raw_count}</b><span>采集</span></div><div class="stat"><b>{kept}</b><span>发布</span></div><div class="stat"><b>{len(A_items)}</b><span>A级</span></div><div class="stat"><b style="color:#6b7280">{dropped}</b><span>拦截</span></div></div>

<div class="tldr" id="sec-tldr"><b>30 秒速览</b><ol>{tldr_html}</ol></div>

<h2 id="sec-flash">⚡ 实时快讯<span class="n">每小时更新</span></h2>
{tg_html or "<div class=card><div class=zh>暂无快讯</div></div>"}

<h2 id="sec-a">📌 今日已证实<span class="n">{len(A_items)} 条</span></h2>
{A_html}

<h2 id="sec-tools">🛠️ 办公与工具<span class="n">{len(tools)}</span></h2>
{tool_html or '<div class="card"><div class="zh">今日无</div></div>'}

<h2 id="sec-more">🧪 论文精选<span class="n">{len(papers)} 篇</span></h2>
<details><summary>展开 {len(papers)} 篇论文摘要</summary><div class="body">{paper_html or '<div class="row">今日无</div>'}</div></details>

<h2 class="warn">⚠️ 待核实<span class="n">{len(W_items)}</span></h2>
<details><summary>展开 {len(W_items)} 条未交叉消息（只当线索）</summary><div class="body">{W_html or '<div class="row">今日无</div>'}</div></details>

<h2 id="sec-sys">📡 系统状态</h2>
{monitor_panel()}
<div class="audit">采集 <b>{raw_count}</b> 条 → 发布 <b>{kept}</b> 条 → 剔除 <b>{dropped}</b> 条<br>
· 时效：仅收 3 天内；3-15 天只保留高质慢更源（标注「慢更」）；>15 天丢弃<br>· 非 AI 主题/质量不足 · 标题党规则命中在源头过滤 · 无一手链接条目直接丢弃</div>

<div class="foot">纯净版 · 只收一手来源 · 明早 08:00 自动更新</div>

<a class="totop" href="#sec-tldr">↑</a>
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
open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8").write(page)
json.dump({"generated": now, "raw": raw_count, "kept": kept,
           "A": len(A_items), "W": len(W_items), "tools": len(tools), "papers": len(papers),
           "items": [{"t": z(i, "title_zh", x["title"]), "u": x["url"]} for i, x in enumerate(all_items)]},
          open(os.path.join(OUT_DIR, "brief.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"OK {now}: 采集{raw_count} 发布{kept}（A级{len(A_items)} 工具{len(tools)} 论文{len(papers)} 待核实{len(W_items)}）")
