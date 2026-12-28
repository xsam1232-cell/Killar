from aiogram import Router, F
from aiogram.types import CallbackQuery
import config as C, storage

router = Router()
E = C.EMOJI

@router.callback_query(F.data == "verify")
async def cb_verify(q: CallbackQuery):
    p = storage.touch(q.from_user)
    if p.verified: return await q.answer("Already verified ☑️", show_alert=True)
    try:
        mem = await q.bot.get_chat_member(C.GROUP_ID, q.from_user.id)
        ok = mem.status in ("member", "administrator", "creator")
    except Exception: ok = False
    if not ok: return await q.answer("Join the group first 🔗", show_alert=True)
    p.verified = True; p.credits += C.VERIFY_BONUS
    try:
        await q.message.edit_text(f'{E["verify"]} Verified\n{E["credit"]} +{C.VERIFY_BONUS}\n'
                                  f'{E["money"]} {p.credits}')
    except Exception: pass
    await q.answer("Verified ☑️")