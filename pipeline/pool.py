# -*- coding: utf-8 -*-
"""共用池：抓取结果缓存 30 分钟，避免两条流水线把 GitHub 匿名配额（60/h）打爆"""
import json, os, time, sys
sys.path.insert(0, "/var/minis/shared/ai-pure")
from fm_core import NOW, collect

CACHE = "/var/minis/shared/ai-pure/pool.json"
TTL = 1800

def load():
    try:
        d = json.load(open(CACHE))
        if time.time() - d.get("ts", 0) < TTL and d.get("raw"):
            # 生态榜快照超过 6 小时就刷新
            eco = json.load(open("/var/minis/shared/ai-pure/eco.json")) if os.path.exists("/var/minis/shared/ai-pure/eco.json") else None
            if not eco or time.time() - eco.get("ts", 0) > 21600:
                import agent_pipeline as ap
                ap.refresh_eco()
            return d["raw"], d["log"]
    except Exception:
        pass
    old = {}
    try:
        d0 = json.load(open(CACHE))
        for x in d0.get("raw", []):
            old[(x.get("title") or "")[:90]] = x
    except Exception:
        pass
    raw, log = collect()
    # 信源挂了就沿用上一份有效数据，不让整份简报塌掉
    for k, v in list(log.items()):
        if not v.get("ok"):
            keep = [x for x in old.values() if x.get("_src") == k]
            if keep:
                raw.extend(keep)
                log[k] = {"ok": True, "n": len(keep), "stale": True}
    json.dump({"ts": time.time(), "raw": raw, "log": log}, open(CACHE, "w"), ensure_ascii=False)
    return raw, log
