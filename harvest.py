import asyncio
import logging
import random
import re

import config
import http_client
import keys
import proxy
import stripe_api

log = logging.getLogger("harvest")

SEEN: set[str] = set()
KEY_RE = re.compile(r"sk_live_[0-9a-zA-Z]{16,64}")
ROUND = 0

SOURCES = [
    "https://grep.app/api/search?q=sk_live_",
    "https://searchcode.com/api/codesearch_I/?q=sk_live_",
    "https://sourcegraph.com/.api/search/stream?q=sk_live_+count:50",
    "https://api.allorigins.win/raw?url=https://grep.app/api/search?q=sk_live_",
    "https://corsproxy.io/?https://grep.app/api/search?q=sk_live_",
    "https://r.jina.ai/https://grep.app/search?q=sk_live_",
    "https://r.jina.ai/https://github.com/search?q=sk_live_&type=code",
]


async def _get(url: str) -> tuple[int, str]:
    px = await proxy.pick()
    if not px:
        return 0, ""
    try:
        r = await http_client.get(url, proxy=px, timeout=25)
    except Exception as e:
        log.info("src fail %s: %s", url[:40], e)
        return 0, ""
    return getattr(r, "status", 0), getattr(r, "text", "") or ""


async def _light() -> int:
    """Sirf 200 accept. Found keys tier1 me."""
    found = 0
    for url in SOURCES:
        st, body = await _get(url)
        if st != 200 or not body:
            continue
        for k in KEY_RE.findall(body):
            if k in SEEN:
                continue
            SEEN.add(k)
            keys.add(k, 1)
            found += 1
        await asyncio.sleep(random.uniform(1.2, 2.5))
    if found:
        log.info("light: +%d", found)
    return found


async def _deep(limit: int = 12) -> int:
    """tier1 ko auth se verify. 200 hi tier2. Har try $0.50 credit."""
    pool = keys.tier1()
    random.shuffle(pool)
    ok = 0
    for k in pool[:limit]:
        if not await proxy.pick():
            break
        try:
            r = await stripe_api.auth(k)
        except Exception:
            continue
        if r.get("status") == 200:
            keys.promote(k)
            ok += 1
        await asyncio.sleep(random.uniform(0.8, 1.6))
    keys.wipe(keep=80)
    if ok:
        log.info("deep: %d promoted", ok)
    return ok


async def bootstrap() -> None:
    if not config.SEED_KEYS:
        return
    n = 0
    for k in config.SEED_KEYS.split(","):
        k = k.strip()
        if k.startswith("sk_live_") and k not in SEEN:
            SEEN.add(k)
            keys.add(k, 1)
            n += 1
    log.info("bootstrap: %d seed keys", n)
    await _deep(limit=n)


async def loop() -> None:
    global ROUND
    while True:
        ROUND += 1
        try:
            await _light()
            if ROUND % 3 == 0:
                await _deep()
        except Exception as e:
            log.warning("harvest round %d: %s", ROUND, e)
        await asyncio.sleep(config.HARVEST_INTERVAL)
