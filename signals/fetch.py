"""Fetch free news: TickerTick (hczhu/TickerTick-API, 10 req/min/IP)
+ Hacker News (official API, no real limit)."""
import time
import urllib.parse
import urllib.request
import json

TT_BASE = "https://api.tickertick.com"
HN_BASE = "https://hacker-news.firebaseio.com/v0"
_last_tt = 0.0


def _get(url, timeout=30, retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "free-news-intel/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except Exception as e:
            last = e
            time.sleep(2 ** attempt)
    raise last if last is not None else RuntimeError(f"fetch failed: {url}")


def tt_feed(query, n=30):
    """One TickerTick query. Throttled: max 1 call per 8s (limit is 5/30s)."""
    global _last_tt
    gap = time.time() - _last_tt
    if gap < 8:
        time.sleep(8 - gap)
    _last_tt = time.time()
    return _get(f"{TT_BASE}/feed?q={urllib.parse.quote(query)}&n={n}").get("stories", [])


def hn_top(n=24):
    ids = _get(f"{HN_BASE}/topstories.json")[: max(n * 2, 40)]
    out = []
    for i in ids:
        try:
            it = _get(f"{HN_BASE}/item/{i}.json")
            if it and not it.get("deleted"):
                out.append(it)
        except Exception:
            pass
        if len(out) >= n:
            break
    return out
