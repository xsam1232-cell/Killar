import asyncio, logging, time
import config as C, storage

log = logging.getLogger("weekly")
E = C.EMOJI

async def loop(bot):
    while True:
        try:
            t = time.gmtime()
            if t.tm_wday == 6:
                today = time.strftime("%Y-%m-%d", t)
                for p in list(storage.PROFILES.values()):
                    if p.weekly == today: continue
                    p.credits += C.WEEKLY_BONUS; p.weekly = today
                    try:
                        await bot.send_message(p.uid, f'{E["gift"]} Weekly bonus\n'
                                                       f'{E["credit"]} +{C.WEEKLY_BONUS}\n'
                                                       f'{E["money"]} {p.credits}')
                    except Exception: pass
                    await asyncio.sleep(0.05)
        except Exception as e:
            log.warning("weekly: %s", e)
        await asyncio.sleep(1800)