import json, re, sys, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)
LOG = {}
def get(url, tries=3, timeout=25):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e; time.sleep(1.5)
    raise last

def since(days=3):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%d")

def hn():
    q = "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=40&numericFilters=created_at_i>%d" % int((NOW - timedelta(days=2)).timestamp())
    d = json.loads(get(q))
    out = []
    for h in d.get("hits", []):
        ts = h.get("created_at_I") or h.get("created_at_i") or 0
        dt = datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d") if ts else ""
        out.append({"title": h.get("title") or h.get("story_title") or "", "url": h.get("url") or "https://news.ycombinator.com/item?id=%s" % h.get("objectID"),
                    "source": "Hacker News", "score": h.get("points") or 0, "note": "讨论 %s" % (h.get("num_comments") or 0), "date": dt})
    return [x for x in out if x["title"]]

def gh():
    s = since(3)
    q = "https://api.github.com/search/repositories?q=created:%%3E%s&sort=stars&order=desc&per_page=20" % s
    d = json.loads(get(q))
    out = []
    for r in d.get("items", []):
        out.append({"title": "%s — %s" % (r["full_name"], (r.get("description") or "").strip()), "url": r["html_url"],
                    "source": "GitHub 新仓", "score": r.get("stargazers_count", 0), "note": r.get("language") or "",
                    "date": (r.get("created_at") or "")[:10]})
    return out

def arxiv(cat="cs.AI", n=40):
    q = "http://export.arxiv.org/api/query?search_query=cat:%s&sortBy=submittedDate&sortOrder=descending&max_results=%d" % (cat, n)
    x = get(q, tries=3, timeout=40)
    root = ET.fromstring(x)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        t = " ".join(e.find("a:title", ns).text.split())
        u = e.find("a:id", ns).text.strip()
        pub = e.find("a:published", ns).text[:10]
        out.append({"title": t, "url": u, "date": pub, "source": "arXiv " + cat})
    return out

def hf():
    d = json.loads(get("https://hf-mirror.com/api/models?limit=40&sort=likes7d&direction=-1", timeout=30))
    out = []
    for m in d:
        out.append({"title": m.get("id", ""), "url": "https://huggingface.co/" + m.get("id", ""), "source": "Hugging Face",
                    "score": m.get("likes", 0), "note": m.get("pipeline_tag") or "", "date": (m.get("createdAt") or "")[:10]})
    return [x for x in out if x["date"] >= since(30)][:15]

def deepmind():
    h = get("https://deepmind.google/blog/", timeout=30)
    links = re.findall(r'href="(/discover/blog/[^"#?]+)"[^>]*>(.*?)</a>', h, re.S)
    out, seen = [], set()
    for u, inner in links:
        t = re.sub(r"<[^>]+>", " ", inner)
        t = " ".join(t.split())
        t = re.sub(r"^(Research|Blog|\d+\s*min read|Announcements?)\s*", "", t).strip()
        if len(t) < 25 or u in seen: continue
        seen.add(u)
        out.append({"title": t, "url": "https://deepmind.google" + u, "source": "Google DeepMind", "score": 0, "note": "", "date": NOW.strftime("%Y-%m-%d")})
        if len(out) >= 6: break
    return out

def deepseek():
    try:
        h = get("https://api-docs.deepseek.com/updates", timeout=25)
        m = re.findall(r"##+\s*(?:DeepSeek-)?(V?\d[\w\.\- ]{0,40})", h)
        return [{"title": "DeepSeek 更新：" + m[0], "url": "https://api-docs.deepseek.com/updates", "source": "DeepSeek 官方", "score": 0, "note": "", "date": NOW.strftime("%Y-%m-%d")}] if m else []
    except Exception:
        return []

RES = {}
for name, fn in [("Hacker News", hn), ("GitHub 新仓", gh), ("arXiv", arxiv), ("Hugging Face", hf), ("Google DeepMind", deepmind), ("DeepSeek 官方", deepseek)]:
    t0 = time.time()
    try:
        r = fn()
        RES[name] = r
        print("%-16s OK  %3d 条  %.1fs" % (name, len(r), time.time() - t0))
    except Exception as e:
        RES[name] = []
        print("%-16s FAIL %s" % (name, repr(e)[:120]))
json.dump(RES, open("/var/minis/shared/ai-pure/raw-%s.json" % NOW.strftime("%Y%m%d"), "w"), ensure_ascii=False, indent=1)
