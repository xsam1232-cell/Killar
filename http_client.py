import asyncio, json
import aiohttp
import config as C, proxy

_s = None

def _sess():
    global _s
    if _s is None or _s.closed:
        _s = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=C.CONN_LIMIT, limit_per_host=C.PER_HOST,
                                           ttl_dns_cache=1800, enable_cleanup_closed=True),
            timeout=aiohttp.ClientTimeout(total=C.TIMEOUT_TOT, connect=9),
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                     "Accept": "application/json,text/plain,*/*"})
    return _s

def raw(): return _sess()

class Resp:
    __slots__ = ("status", "_b")
    def __init__(s, status, b):
        s.status, s._b = status, b
    async def json(s, content_type=None):
        try: return json.loads(s._b)
        except Exception: return {}
    async def text(s): return s._b.decode("utf-8", "ignore")

async def _once(method, url, p, kw):
    async with _sess().request(method, url, proxy=p, **kw) as r:
        return Resp(r.status, await r.read())

async def req(method, url, tries=2, proxy_first=False, **kw):
    if not proxy_first:
        return await _once(method, url, None, kw)
    last = None
    for _ in range(tries):
        p = proxy.pick()
        if not p: break
        try:
            r = await _once(method, url, p, kw)
            if r.status in (403, 407, 429):
                try: return await _once(method, url, None, kw)
                except Exception: pass
            return r
        except Exception as e:
            last = e
            proxy.fail(p)
    try:
        return await _once(method, url, None, kw)
    except Exception as e:
        raise last or e

async def close():
    global _s
    if _s:
        await _s.close()
        _s = None