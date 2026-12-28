import asyncio, logging, random
import config as C, http_client, webserver

log = logging.getLogger("sleep")
STATE = {"fails": 0, "pings": 0}

async def _local():
    p = webserver.STATE.get("port")
    if not p: return False
    try:
        async with http_client.raw().get(f"http://127.0.0.1:{p}/health", timeout=6) as r:
            return r.status == 200
    except Exception: return False

async def _public():
    if not C.RENDER_URL: return False
    for path in ("/health", "/ping", "/"):
        try:
            async with http_client.raw().get(C.RENDER_URL + path, timeout=12) as r:
                if r.status == 200: return True
        except Exception: pass
    return False

async def loop(bot):
    tick = 0
    while True:
        tick += 1
        try:
            ok = await _local()
            if not ok:
                await webserver.stop(); await webserver.start()
            await _public()
            if C.PING_URL and tick % 2 == 0:
                try:
                    async with http_client.raw().get(C.PING_URL, timeout=12): pass
                except Exception: pass
            if tick % 3 == 0:
                try: await bot.get_me()
                except Exception: pass
            if ok: STATE["pings"] += 1; STATE["fails"] = 0
            else: STATE["fails"] += 1
        except Exception as e:
            STATE["fails"] += 1
            log.warning("antisleep: %s", e)
        delay = C.KEEPALIVE + random.randint(-15, 15)
        if STATE["fails"] > 3: delay = 60
        await asyncio.sleep(max(45, delay))