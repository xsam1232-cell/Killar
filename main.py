import asyncio
import logging
import traceback

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

import config
import storage
import harvest
import webserver
import antisleep
import weekly

# ── ORDER IS THE FIX ──────────────────────────────────────────
# admin PEHLE, user BAAD ME, callbacks SABSE LAST
from handlers_admin import router as admin_router
from handlers_user import router as user_router
from callbacks import router as cb_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("main")


def build() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(admin_router)
    dp.include_router(user_router)
    dp.include_router(cb_router)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        e = event.exception
        tb = traceback.format_exception(type(e), e, e.__traceback__)
        line = ""
        for row in reversed(tb):
            if "handlers_" in row or "/callbacks.py" in row:
                line = row.strip()
                break
        if not line and len(tb) > 1:
            line = tb[-2].strip()
        log.error("HANDLER ERROR %s: %s || %s", type(e).__name__, e, line)
        try:
            upd = event.update
            msg = upd.message or (upd.callback_query.message if upd.callback_query else None)
            if msg:
                await msg.answer(
                    f"🛠 <b>Error</b>\n"
                    f"<code>{type(e).__name__}: {e}</code>\n"
                    f"<code>{line[:300]}</code>"
                )
        except Exception:
            pass
        return True

    return dp


async def _drop_webhook(bot: Bot) -> None:
    for i in range(6):
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            log.info("webhook dropped")
            return
        except Exception as ex:
            if "409" in str(ex):
                await asyncio.sleep(3 + i * 2)
                continue
            log.warning("delete_webhook: %s", ex)
            return


async def main() -> None:
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN missing")

    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build()

    await storage.init()
    await harvest.bootstrap()
    webserver.start()
    antisleep.start(bot)
    weekly.start(bot)

    await _drop_webhook(bot)
    log.info("polling start")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
