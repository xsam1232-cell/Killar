import asyncio, logging, random
from aiohttp import web
import config as C

log = logging.getLogger("web")
STATE = {"port": None, "runner": None}

def _app():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="alive"))
    app.router.add_get("/health", lambda r: web.Response(text="ok"))
    app.router.add_get("/ping", lambda r: web.Response(text="pong"))
    return app

async def start():
    ports = ([C.PORT] if C.PORT else []) + [8080, 8000, 5000, 3000]
    ports += [random.randint(20000, 60000) for _ in range(4)]
    for p in ports:
        try:
            runner = web.AppRunner(_app(), access_log=None)
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", p).start()
            STATE.update(port=p, runner=runner)
            log.info("web :%d", p)
            return p
        except Exception:
            log.warning("port %d busy", p)
    return None

async def stop():
    r = STATE.get("runner")
    if r:
        try: await r.cleanup()
        except Exception: pass
    STATE.update(port=None, runner=None)

async def watchdog():
    while True:
        await asyncio.sleep(60)
        p = STATE.get("port")
        if not p:
            await start(); continue
        try:
            import http_client
            async with http_client.raw().get(f"http://127.0.0.1:{p}/health", timeout=5) as r:
                if r.status != 200: raise Exception()
        except Exception:
            log.warning("web dead — rebind")
            await stop(); await start()