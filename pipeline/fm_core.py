# -*- coding: utf-8 -*-
"""ai-pure 简报复刻版：抓取 -> 分级 -> 生成 index.html / agent.html"""
import json, re, os, sys, time, html
import urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)
DIR = "/var/minis/shared/ai-pure"
OUT_DIRS = [DIR, "/var/minis/workspace/ai-pure", "/var/minis/mounts/NanoMuse_workspace/ai-pure"]
RAW = os.path.join(DIR, "raw-%s.json" % NOW.strftime("%Y%m%d"))

def get(url, tries=3, timeout=25):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(1.5)
    raise last

def emit(name, content):
    for d in OUT_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, name)
            open(p, "w", encoding="utf-8").write(content)
        except Exception as e:
            print("  write fail %s: %r" % (p, e))

# ---------------- fetchers ----------------
AI_KW = ["ai", "llm", "gpt", "model", "agent", "gemini", "claude", "qwen", "deepseek", "openai", "anthropic",
         "transformer", "diffusion", "neural", "machine learning", "inference", "token", "gemma", "llama",
         "copilot", "hugging", "robot", "alphafold", "embedding", "rag", "mcp", "sora", "grok", "mistral",
         "prompt", "open weight", "benchmark", "fine-tun", "embed", "gpu", "nvidia", "cuda", "vision-language"]

def is_ai(t):
    s = t.lower()
    for k in AI_KW:
        if k.isascii() and len(k) <= 3:
            if re.search(r"\b" + re.escape(k) + r"\b", s):
                return True
        elif k in s:
            return True
    return False

def f_hn():
    q = "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=60&numericFilters=created_at_i>%d" % int((NOW - timedelta(days=2)).timestamp())
    d = json.loads(get(q))
    out = []
    for h in d.get("hits", []):
        title = h.get("title") or h.get("story_title") or ""
        if not title:
            continue
        ts = h.get("created_at_i") or 0
        out.append({"title": title, "url": h.get("url") or "https://news.ycombinator.com/item?id=%s" % h.get("objectID"),
                    "source": "Hacker News", "score": h.get("points") or 0,
                    "note": "讨论 %s" % (h.get("num_comments") or 0),
                    "date": datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d") if ts else ""})
    return out

def f_gh():
    s = (NOW - timedelta(days=3)).strftime("%Y-%m-%d")
    q = "https://api.github.com/search/repositories?q=created:%%3E%s&sort=stars&order=desc&per_page=25" % s
    d = json.loads(get(q))
    out = []
    for r in d.get("items", []):
        out.append({"title": "%s — %s" % (r["full_name"], (r.get("description") or "").strip()),
                    "url": r["html_url"], "source": "GitHub 新仓", "score": r.get("stargazers_count", 0),
                    "note": r.get("language") or "", "date": (r.get("created_at") or "")[:10]})
    return out

def f_arxiv(cat="cs.AI", n=40):
    q = "http://export.arxiv.org/api/query?search_query=cat:%s&sortBy=submittedDate&sortOrder=descending&max_results=%d" % (cat, n)
    x = get(q, tries=3, timeout=40)
    import xml.etree.ElementTree as ET
    root = ET.fromstring(x)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        out.append({"title": " ".join(e.find("a:title", ns).text.split()),
                    "url": e.find("a:id", ns).text.strip(),
                    "date": e.find("a:published", ns).text[:10],
                    "source": "arXiv " + cat})
    return out

def f_hf():
    d = json.loads(get("https://hf-mirror.com/api/models?limit=40&sort=likes7d&direction=-1", timeout=30))
    s = (NOW - timedelta(days=30)).strftime("%Y-%m-%d")
    out = []
    for m in d:
        cd = (m.get("createdAt") or "")[:10]
        if cd < s:
            continue
        out.append({"title": m.get("id", ""), "url": "https://huggingface.co/" + m.get("id", ""),
                    "source": "Hugging Face", "score": m.get("likes", 0),
                    "note": m.get("pipeline_tag") or "", "date": cd})
    return out[:15]

def get_ok(url, tries=3, timeout=25):
    """要求真实 HTTP 200 且能解出正文，gzip 乱码直接当失败"""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status != 200:
                    raise IOError("HTTP %s" % r.status)
                raw = r.read()
                if raw[:2] == b"\x1f\x8b":
                    import gzip
                    raw = gzip.decompress(raw)
                txt = raw.decode("utf-8", "ignore")
            if "<html" not in txt.lower() and "<article" not in txt.lower():
                raise IOError("body not html")
            return txt
        except Exception as e:
            last = e
            time.sleep(1.5)
    raise last

def f_dm():
    h = get_ok("https://deepmind.google/blog/", timeout=30)
    items, seen = [], set()
    for m in re.finditer(r'<article class="card card-blog[^"]*">(.*?)</article>', h, re.S):
        b = m.group(1)
        t = re.search(r'card__title">([^<]+)', b)
        u = re.search(r'href="?(https://blog\.google/[^"\s>?]+|/blog/[^"\s>]+)', b)
        d = re.search(r'<time datetime="([^"]+)"', b)
        du = re.search(r'card__overlay-link[^>]*href="?([^"\s>]+)', b)
        if not t or not u:
            continue
        url = du.group(1) if du else u.group(1)
        if url.startswith("/"):
            url = "https://deepmind.google" + url
        if url in seen:
            continue
        seen.add(url)
        date = ""
        if d:
            try:
                date = datetime.strptime(d.group(1).strip(), "%B %Y").strftime("%Y-%m")
            except Exception:
                date = d.group(1)
        items.append({"title": t.group(1).strip(), "url": url, "source": "Google DeepMind",
                      "score": 0, "note": "", "date": date})
    return items[:8]

FETCHERS = [("Hacker News", f_hn), ("GitHub 新仓", f_gh), ("arXiv", f_arxiv),
            ("Hugging Face", f_hf), ("Google DeepMind", f_dm)]

# ---------------- grade / select ----------------
GROUP_A = ["agent", "智能体", "模型", "model", "发布", "release", "开源", "open source", "推理", "训练",
           "gemini", "gpt", "claude", "qwen", "deepseek", "llama", "anthropic", "openai", "多模态", "benchmark"]
GROUP_W = ["监管", "法案", "政策稿", "安全事件", "safety", "起诉", "反垄断", "合规", "裁员", "调查", "诉讼",
           "漏洞", "injection", "breach", "lawsuit", "privacy", "regulation", "sanctioned"]
TOOL_KW = ["sdk", "cli", "工具", "tool", "editor", "framework", "插件", "plugin", "studio", "app", "平台"]

def grade(t):
    s = t.lower()
    if len(s) > 12 and any(k in s for k in GROUP_W):
        return "W"
    if any(k in s for k in GROUP_A):
        return "A"
    return "B"

def collect():
    raw, log = [], {}
    for name, fn in FETCHERS:
        t0 = time.time()
        try:
            r = fn()
            log[name] = {"ok": True, "n": len(r)}
        except Exception as e:
            r = []
            log[name] = {"ok": False, "n": 0, "err": repr(e)[:160]}
        print("  %-16s %s %3d  %.1fs" % (name, "OK " if log[name]["ok"] else "FAIL", len(r), time.time() - t0))
        for x in r:
            x["_src"] = name
            x["_grade"] = grade(x["title"] + " " + (x.get("note") or ""))
            raw.append(x)
    return raw, log
