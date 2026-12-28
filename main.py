import asyncio, logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import ErrorEvent
import config as C, http_client, proxy, webserver, antisleep, weekly, storage
from harvest import bootstrap, supervisor, revalidate, upgrade, seed
import handlers_user, handlers_admin, callbacks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("main")

async def resolve_owner(bot):
    if not C.OWNER or C.ADMIN_IDS: return
    try:
        chat = await bot.get_chat("@" + C.OWNER)
        storage.grant(chat.id)
        log.info("owner resolved %s -> %s", C.OWNER, chat.id)
    except Exception as e:
        log.warning("owner resolve fail: %s", e)

async def notify_admins(bot):
    for uid in list(storage.ADMIN_EXTRA | C.ADMIN_IDS):
        try: await bot.send_message(uid, "✅ Bot started — admin ready")
        except Exception: pass

async def swap(bot):
    p = proxy.stable()
    if not p: return
    try:
        old = bot.session
        bot.session = AiohttpSession(proxy=p)
        await old.close()
    except Exception: pass

async def main():
    if not C.BOT_TOKEN: raise SystemExit("BOT_TOKEN missing")
    log.info("admins=%s names=%s", C.ADMIN_IDS, C.ADMIN_NAMES)

    await webserver.start()
    bot = Bot(C.BOT_TOKEN, session=AiohttpSession(),
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))

    me = None
    for i in range(6):
        try: me = await bot.get_me(); break
        except Exception as e:
            log.warning("get_me retry %d: %s", i, e); await asyncio.sleep(3)
    if not me: raise SystemExit("Telegram reachable nahi")
    log.info("up as @%s", me.username)

    await resolve_owner(bot)
    for _ in range(3):
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            log.info("webhook cleared"); break
        except Exception as e:
            log.warning("delete_webhook: %s", e); await asyncio.sleep(2)

    dp = Dispatcher()
    dp.include_router(handlers_user.router)
    dp.include_router(handlers_admin.router)
    dp.include_router(callbacks.router)

    @dp.errors()
    async def on_error(event: ErrorEvent):
        log.exception("handler error")
        try:
            msg = getattr(event.update, "message", None)
            if msg:
                await msg.answer(f"🛠 <b>Error</b>\n<code>{type(event.exception).__name__}</code>")
        except Exception: pass

    asyncio.create_task(webserver.watchdog())
    asyncio.create_task(antisleep.loop(bot))
    asyncio.create_task(proxy.ensure())
    asyncio.create_task(proxy.health_loop())
    asyncio.create_task(proxy.rotate_loop(lambda: swap(bot)))
    asyncio.create_task(supervisor())
    asyncio.create_task(revalidate())
    asyncio.create_task(upgrade())
    asyncio.create_task(weekly.loop(bot))
    asyncio.create_task(notify_admins(bot))

    async def boot():
        n = await seed()
        if n: log.info("seed +%d", n)
        log.info("bootstrap -> %d", await bootstrap(3, 180))
    asyncio.create_task(boot())

    while True:
        try:
            await dp.start_polling(bot, drop_pending_updates=True, close_bot_session=False)
            break
        except Exception as e:
            if "Conflict" in str(e):
                log.warning("409 Conflict — doosra instance, 15s wait")
                await asyncio.sleep(15)
            else:
                log.warning("polling crash: %s — 8s", e)
                await asyncio.sleep(8)

if __name__ == "__main__":
    asyncio.run(main())