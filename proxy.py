import asyncio, logging, random, re, time
import aiohttp
import config as C

log = logging.getLogger("proxy")
POOL: list[dict] = []
_lock = asyncio.Lock()
CURRENT = {"ip": None, "city": None, "cc": None}
DEAD: dict[str, float] = {}

SOURCES = [
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&country=us,gb,ca&timeout=10000",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
]
GEO_OK = {"US","GB","CA"}
IPP = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})")

def healthy(): return [p for p in POOL if p["fails"] < 2]
def pick():
    pool = healthy()
    if not pool: return None
    p = random.choice(pool)
    CURRENT.update(ip=p["ip"], city=p["city"], cc=p["cc"])
    return p["url"]
def stable():
    pool = healthy()
    return random.choice(pool)["url"] if pool else None
def fail(u):
    for p in POOL:
        if p["url"] == u: p["fails"] += 1
def show():
    return f'{CURRENT["ip"]} • {CURRENT["city"]}, {CURRENT["cc"]}' if CURRENT["ip"] else "direct"

async def _fetch(s, u):
    try:
        async with s.get(u, timeout=12) as r:
            if r.status != 200:
                DEAD[u] = time.time() + 3600
                return set()
            return set(IPP.findall(await r.text()))
    except Exception:
        DEAD[u] = time.time() + 1800
        return set()

async def _check(s, ip, port):
    url = f"http://{ip}:{port}"
    try:
        async with s.get(f"{C.STRIPE}/balance", proxy=url, timeout=9) as r:
            if r.status not in (200, 401): return None
    except Exception: return None
    cc, city = "?", "?"
    try:
        async with s.get("http://ip-api.com/json", proxy=url, timeout=6) as r:
            j = await r.json(content_type=None)
        cc = j.get("countryCode") or "?"; city = j.get("city") or "?"
    except Exception: pass
    if cc not in GEO_OK: return None
    return {"url": url, "ip": ip, "port": port, "cc": cc, "city": city,
            "fails": 0, "ts": time.time()}

async def refill(limit=100):
    async with _lock:
        have = {p["url"] for p in POOL}
        srcs = [u for u in SOURCES if time.time() > DEAD.get(u, 0)]
        random.shuffle(srcs)
        raw = set()
        async with aiohttp.ClientSession() as s:
            for r in await asyncio.gather(*(_fetch(s, u) for u in srcs[:5])):
                raw |= r
            cand = [f"{i}:{p}" for i, p in raw if f"http://{i}:{p}" not in have][:limit]
            got = await asyncio.gather(*(_check(s, *x.split(":")) for x in cand))
        add = 0
        for p in got:
            if p and p["url"] not in have:
                POOL.append(p); add += 1
        if len(POOL) > C.PROXY_CAP: POOL[:] = POOL[:C.PROXY_CAP]
        log.info("proxy +%d pool=%d", add, len(POOL))
        return add

async def ensure():
    if healthy(): return len(healthy())
    await refill(100)
    return len(healthy())

async def health_loop():
    while True:
        await asyncio.sleep(C.PROXY_HEALTH + random.randint(0, 90))
        try:
            pool = list(POOL)
            if pool:
                async with aiohttp.ClientSession() as s:
                    got = await asyncio.gather(*(_check(s, p["ip"], p["port"]) for p in pool))
                for old, new in zip(pool, got):
                    if new is None:
                        old["fails"] += 1
                        if old["fails"] >= 2 and old in POOL: POOL.remove(old)
                    else: old["fails"] = 0
            if len(healthy()) < C.PROXY_MIN: await refill(100)
        except Exception as e:
            log.warning("proxy health: %s", e)

async def rotate_loop(cb=None):
    while True:
        await asyncio.sleep(C.PROXY_ROTATE + random.randint(0, 600))
        try:
            POOL.clear(); CURRENT.update(ip=None, city=None, cc=None)
            await refill(140)
            if cb:
                try: await cb()
                except Exception: pass
        except Exception as e:
            log.warning("rotate: %s", e)

async def force_rotate():
    POOL.clear(); CURRENT.update(ip=None, city=None, cc=None)
    return await refill(140)