import asyncio

from aiogram import Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import config
import storage
import cards
import report
import stripe_api
import proxy

router = Router(name="user")

ASK_CHK = "ask_chk"
ASK_FUK = "ask_fuk"

# ── har registered command yahan. Sirf isse bahar wale ko "Invalid" milta hai.
KNOWN = {
    "start", "help", "cmds", "chk", "chl", "fuk", "kill", "pool", "me",
    "stats", "keys", "ping", "id", "whoami", "claim", "redeem",
    "seed", "fill", "harvest", "diag", "testkey", "reval", "revoke",
    "code", "codes", "addkey", "block", "health",
}


def _cmd(text: str) -> str:
    return (text or "").split(maxsplit=1)[0].lstrip("/").split("@")[0].lower()


def _raw(m: Message) -> str:
    return (m.text or "").partition(" ")[2].strip()


class NotKnown(BaseFilter):
    """Known command par False -> command agle router tak jaati hai."""
    async def __call__(self, m: Message) -> bool:
        return _cmd(m.text or "") not in KNOWN


async def _need(m: Message, cost: int) -> bool:
    uid = m.from_user.id
    if storage.is_admin(uid):
        return True
    bal = storage.balance(uid)
    if bal >= cost:
        return True
    await m.answer(
        f"🪙 <b>Credits khatam</b>\n"
        f"┠ Balance: {bal}\n"
        f"┠ Chahiye: {cost}\n"
        f"┖ 🎁 /redeem CODE"
    )
    return False


def _charge(m: Message, cost: int) -> None:
    if not storage.is_admin(m.from_user.id):
        storage.charge(m.from_user.id, cost)


# ───────────────────────────── start / help ─────────────────────────────

@router.message(Command("start"))
async def h_start(m: Message):
    await m.answer(
        f"👑 <b>{config.BOT_NAME}</b>\n"
        f"┠ ✅ /chk &lt;card&gt; — check\n"
        f"┠ 🔪 /fuk &lt;card&gt; — kill\n"
        f"┠ 🎯 /pool — pool status\n"
        f"┠ 👤 /me — profile\n"
        f"┖ 🤖 /help — full list"
    )


@router.message(Command("help", "cmds"))
async def h_help(m: Message):
    admin = storage.is_admin(m.from_user.id)
    txt = (
        "┏━━━━━━━━━━━━━━━━━━━\n"
        f"👑 @{m.from_user.username or m.from_user.id}\n"
        "┠───────────────────\n"
        "🤖 <b>Commands</b>\n\n"
        "✅ /chk &lt;card&gt;\n"
        "🔪 /fuk &lt;card&gt;\n"
        "🎁 /redeem CODE\n"
        "🎯 /pool\n"
        "👤 /me /stats /keys /ping /id /whoami /claim"
    )
    if admin:
        txt += (
            "\n\n⚙️ <b>Admin</b>\n"
            "🌱 /seed — harvest chalu\n"
            "🧹 /fill — turant harvest\n"
            "🛰 /harvest — status\n"
            "🩺 /diag — sources test\n"
            "🔑 /testkey &lt;key&gt; — key verify\n"
            "♻️ /reval &lt;key&gt; — re-validate\n"
            "🚫 /revoke &lt;key&gt; — key hatao\n"
            "🎟 /code &lt;credits&gt; &lt;time&gt;\n"
            "📜 /codes — active codes\n"
            "➕ /addkey &lt;key&gt; — manual add\n"
            "⛔ /block &lt;bin&gt; — bin block\n"
            "❤️ /health — system"
        )
    await m.answer(txt)


# ───────────────────────────── check ─────────────────────────────

async def _run_check(m: Message, raw: str):
    card = cards.parse(raw)
    if not card:
        await m.answer("❌ <b>Galat format</b>\n<code>num|mm|yy|cvv</code>")
        return
    if not await _need(m, config.COST_CHK):
        return
    px = await proxy.pick()
    if not px:
        await m.answer("🌐 Proxy nahi mila — 10s baad try karo")
        return

    wait = await m.answer("⏳ <b>Checking…</b>")
    try:
        r = await stripe_api.check(card, px)
    except Exception as e:
        await wait.edit_text(report.chk_block(card, m.from_user, px, "ERR", "-", str(e), 0))
        return

    _charge(m, config.COST_CHK)
    storage.bump(m.from_user.id, "chk", r.get("status"))
    await wait.edit_text(
        report.chk_block(card, m.from_user, px, r.get("status"), r.get("code"), r.get("msg"), r.get("ms", 0))
    )


@router.message(Command("chk", "chl"))
async def h_chk(m: Message, state: FSMContext):
    raw = _raw(m)
    if not raw:
        await state.set_state(ASK_CHK)
        await m.answer("✅ <b>Card bhejo</b>\nFormat: <code>num|mm|yy|cvv</code>")
        return
    await state.clear()
    await _run_check(m, raw)


@router.message(lambda m: m.text and "|" in m.text and len(m.text) < 40)
async def h_chk_paste(m: Message, state: FSMContext):
    if await state.get_state() != ASK_CHK:
        return
    await state.clear()
    await _run_check(m, m.text.strip())


# ───────────────────────────── kill ─────────────────────────────

async def _run_kill(m: Message, raw: str):
    card = cards.parse(raw)
    if not card:
        await m.answer("❌ <b>Galat format</b>\n<code>num|mm|yy|cvv</code>")
        return
    if not await _need(m, config.COST_KILL):
        return
    px = await proxy.pick()
    if not px:
        await m.answer("🌐 Proxy nahi mila — 10s baad try karo")
        return

    wait = await m.answer("🔪 <b>Killing…</b>")
    try:
        r = await stripe_api.kill(card, px)
    except Exception as e:
        await wait.edit_text(report.kill_block(card, m.from_user, px, "ERR", "-", str(e), 0))
        return

    _charge(m, config.COST_KILL)
    storage.bump(m.from_user.id, "kill", r.get("status"))
    await wait.edit_text(
        report.kill_block(card, m.from_user, px, r.get("status"), r.get("code"), r.get("msg"), r.get("ms", 0))
    )


@router.message(Command("fuk", "kill"))
async def h_fuk(m: Message, state: FSMContext):
    raw = _raw(m)
    if not raw:
        await state.set_state(ASK_FUK)
        await m.answer("🔪 <b>Card bhejo</b>\nFormat: <code>num|mm|yy|cvv</code>")
        return
    await state.clear()
    await _run_kill(m, raw)


@router.message(lambda m: m.text and "|" in m.text and len(m.text) < 40)
async def h_fuk_paste(m: Message, state: FSMContext):
    if await state.get_state() != ASK_FUK:
        return
    await state.clear()
    await _run_kill(m, m.text.strip())


# ───────────────────────────── info ─────────────────────────────

@router.message(Command("me", "stats"))
async def h_me(m: Message):
    p = storage.get(m.from_user.id)
    u = m.from_user
    await m.answer(
        "┏━━━━━━━━━━━━━━━━━━━\n"
        f"👑 @{u.username or u.id}\n"
        "┠───────────────────\n"
        "👤 <b>Your data</b>\n"
        f"🪙 {storage.balance(u.id)}\n"
        f"🧠 {p.get('total', 0)}\n"
        f"📊 {p.get('chk', 0)}\n"
        f"✅ {p.get('live', 0)}\n"
        f"❌ {p.get('dead', 0)}\n"
        f"♻️ {p.get('blocked', 0)}\n"
        f"🔪 {p.get('kill', 0)}\n"
        f"⚡ {storage.ping(u.id)} ms\n"
        f"🕒 {report.ts()}"
    )


@router.message(Command("keys"))
async def h_keys(m: Message):
    await m.answer(
        f"🔑 <b>Keys</b>\n"
        f"┠ tier1: {storage.key_count(1)}\n"
        f"┠ tier2: {storage.key_count(2)}\n"
        f"┖ total: {storage.key_count(0)}"
    )


@router.message(Command("pool"))
async def h_pool(m: Message):
    t1, t2 = storage.key_count(1), storage.key_count(2)
    await m.answer(
        "┏━━━━━━━━━━━━━━━━━━━\n"
        "🎯 <b>Pool</b>\n"
        "┠───────────────────\n"
        f"🟡 tier1: {t1}\n"
        f"🟢 tier2: {t2}\n"
        f"📦 total: {t1 + t2}\n"
        f"🕒 {report.ts()}"
    )


@router.message(Command("ping"))
async def h_ping(m: Message):
    await m.answer(f"🏓 {storage.ping(m.from_user.id)} ms")


@router.message(Command("id"))
async def h_id(m: Message):
    await m.answer(f"🆔 <code>{m.from_user.id}</code>")


@router.message(Command("whoami"))
async def h_whoami(m: Message):
    u = m.from_user
    await m.answer(
        f"🆔 {u.id}\n"
        f"👤 @{u.username or '-'}\n"
        f"⚙️ admin: {'YES' if storage.is_admin(u.id) else 'NO'}\n"
        f"👑 owner env: {config.OWNER_NAME or '-'}\n"
        f"🔑 keys: {storage.key_count(0)}"
    )


@router.message(Command("claim"))
async def h_claim(m: Message):
    if storage.is_admin(m.from_user.id):
        await m.answer("⚙️ Pehle se admin ho.")
        return
    if not storage.claim(m.from_user.id):
        await m.answer("👎 Claim band — pehle admin maujood hai.")
        return
    await m.answer("👑 <b>Admin ban gaya.</b>")


@router.message(Command("redeem"))
async def h_redeem(m: Message):
    code = _raw(m).upper()
    if not code:
        await m.answer("🎁 Format: <code>/redeem CODE</code>")
        return
    ok, msg = storage.redeem(m.from_user.id, code)
    await m.answer(("✅ " if ok else "❌ ") + msg)


# ───────────────────────────── catch-all ─────────────────────────────

@router.message(NotKnown())
async def h_bad(m: Message):
    await m.answer(f"👎 Invalid command /{_cmd(m.text or '')}\n🤖 /help se list dekho")
