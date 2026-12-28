import asyncio, time
from aiogram import Router
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import Message, BufferedInputFile
import config as C, keys, storage, proxy
from cards import parse_many, expired
from report import report, flat, binfo, split, Feed, utc
from stripe_api import charge

router = Router()
E = C.EMOJI
OWNER_TAG = C.OWNER or "owner"

ASK_CHK = (f'{E["card"]} <b>Please paste your card</b>\n\n'
           f'<code>number|month|year|cvv</code>\n'
           f'<code>4242424242424242|12|2029|123</code>')
ASK_FUK = (f'{E["killed"]} <b>Please paste the card to kill</b>\n\n'
           f'<code>number|month|year|cvv</code>\n'
           f'<code>4242424242424242|12|2029|123</code>')

def head(t):
    return (f'{E["top"]}\n{E["owner"]} <a href="https://t.me/{OWNER_TAG}">@{OWNER_TAG}</a>\n'
            f'{E["sep"]}\n{t}')

async def verify_gate(m: Message) -> bool:
    p = storage.prof(m.from_user.id)
    if p.verified or not C.GROUP_ID: return False
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔗 Join group", url=C.GROUP_LINK or "https://t.me")],
        [InlineKeyboardButton(text="☑️ Verify", callback_data="verify")]])
    await m.answer(f'{E["join"]} <b>Join group first, then verify</b>\n'
                   f'{E["credit"]} +{C.VERIFY_BONUS} credits', reply_markup=kb)
    return True

@router.message(CommandStart())
async def h_start(m: Message):
    p = storage.touch(m.from_user)
    g = storage.gate(m.from_user.id, m.from_user.username or "")
    if g: return await m.answer(g)
    if await verify_gate(m): return
    admin = storage.is_admin(m.from_user.id, m.from_user.username or "")
    line = f'{E["inf"]} <b>Admin • unlimited</b>' if admin else \
           f'{E["credit"]} Balance: <b>{storage.balance(p.uid)}</b>'
    note = ""
    if m.from_user.id in storage.NEW_ADMIN:
        storage.NEW_ADMIN.discard(m.from_user.id)
        note = f'\n{E["admin"]} <b>Tumhe admin bana diya gaya</b>'
    await m.answer(head(
        f'{E["bot"]} <b>Card Checker</b>\n\n'
        f'{E["live"]} /chk — check card\n{E["killed"]} /fuk — kill card\n'
        f'{E["redeem"]} /redeem CODE\n{E["pool"]} /pool\n\n{line}{note}\n'
        f'{E["memory"]} Killed: {len(p.killed)}\n'
        f'{E["key"]} Keys: {len(keys.alive())}/{storage.MIN_KEYS} • {E["tier"]} {keys.deep_count()}\n'
        f'{E["proxy"]} {proxy.show()}\n\n{E["admin"]} /help /me /stats /keys /ping /id /whoami'))

@router.message(Command("claim"))
async def h_claim(m: Message):
    storage.touch(m.from_user)
    if storage.is_admin(m.from_user.id, m.from_user.username or ""):
        return await m.answer(f'{E["ok"]} You are already admin')
    if not C.ADMIN_IDS and not C.ADMIN_NAMES:
        storage.grant(m.from_user.id)
        return await m.answer(f'{E["admin"]} <b>Admin granted</b> — unlimited')
    un = (m.from_user.username or "").lower()
    if un and un == (C.OWNER or "").lower():
        storage.grant(m.from_user.id)
        return await m.answer(f'{E["owner"]} <b>Owner verified — admin granted</b>')
    await m.answer(f'{E["no"]} Admin already set\n{E["id"]} id: <code>{m.from_user.id}</code>')

@router.message(Command("whoami"))
async def h_whoami(m: Message):
    storage.touch(m.from_user)
    adm = storage.is_admin(m.from_user.id, m.from_user.username or "")
    await m.answer(f'{E["id"]} <code>{m.from_user.id}</code>\n'
                   f'{E["user"]} @{m.from_user.username or "—"}\n'
                   f'{E["admin"]} admin: <b>{"YES" if adm else "NO"}</b>\n'
                   f'{E["owner"]} owner env: {C.OWNER or "—"}\n'
                   f'{E["key"]} keys: {len(keys.alive())}')

@router.message(Command("pool"))
async def h_pool(m: Message):
    storage.touch(m.from_user)
    import harvest
    await m.answer(f'{E["pool"]} Keys: <b>{len(keys.alive())}</b>/{storage.MIN_KEYS}\n'
                   f'{E["tier"]} Deep: {keys.deep_count()}\n'
                   f'{E["proxy"]} {proxy.show()}\n'
                   f'{E["research"]} rounds {harvest.STATS["rounds"]} • '
                   f'valid {harvest.STATS["live"]}')

@router.message(Command("verify"))
async def h_verify(m: Message):
    p = storage.touch(m.from_user)
    if p.verified: return await m.answer(f'{E["ok"]} Already verified')
    if not C.GROUP_ID: return await m.answer(f'{E["warn"]} Group not set')
    try:
        mem = await m.bot.get_chat_member(C.GROUP_ID, m.from_user.id)
        ok = mem.status in ("member", "administrator", "creator")
    except Exception: ok = False
    if not ok: return await m.answer(f'{E["no"]} You are not in the group')
    p.verified = True; p.credits += C.VERIFY_BONUS
    await m.answer(f'{E["verify"]} Verified\n{E["credit"]} +{C.VERIFY_BONUS}\n'
                   f'{E["money"]} {storage.balance(p.uid)}')

@router.message(Command("redeem"))
async def h_redeem(m: Message, cmd: CommandObject):
    p = storage.touch(m.from_user)
    g = storage.gate(m.from_user.id, m.from_user.username or "")
    if g: return await m.answer(g)
    if await verify_gate(m): return
    code = (cmd.args or "").strip().upper()
    if not code: return await m.answer(f'{E["gift"]} /redeem CODE')
    got = storage.redeem(code)
    if not got:
        return await m.answer(f'{E["no"]} Invalid, used or expired code')
    n, left = got
    p.credits += n
    await m.answer(f'{E["redeem"]} Redeemed\n{E["credit"]} +{n}\n'
                   f'{E["money"]} {p.credits}\n{E["timer"]} {storage.fmt_sec(left)} me expire')

@router.message(Command("id"))
async def h_id(m: Message):
    storage.touch(m.from_user)
    await m.answer(f'{E["id"]} <code>{m.from_user.id}</code>\n'
                   f'{E["user"]} @{m.from_user.username or "—"}\n'
                   f'{E["credit"]} {storage.balance(m.from_user.id)}')

@router.message(Command("me"))
async def h_me(m: Message):
    p = storage.touch(m.from_user)
    g = storage.gate(m.from_user.id, m.from_user.username or "")
    if g: return await m.answer(g)
    s = p.stats; avg = int(s["ms"]/s["n"]) if s["n"] else 0
    await m.answer(head(
        f'{E["user"]} <b>Your data</b>\n{E["credit"]} {storage.balance(p.uid)}\n'
        f'{E["memory"]} {len(p.killed)}\n{E["stats"]} {s["checked"]}\n'
        f'{E["live"]} {s["live"]}\n{E["dead"]} {s["dead"]}\n'
        f'{E["already"]} {s["already"]}\n{E["killed"]} {s["killed"]}\n'
        f'{E["speed"]} {avg} ms\n{E["clock"]} {utc()}'))

@router.message(Command("stats"))
async def h_stats(m: Message):
    storage.touch(m.from_user)
    if not storage.is_admin(m.from_user.id, m.from_user.username or ""): return await h_me(m)
    import harvest
    await m.answer(head(
        f'{E["stats"]} <b>Global</b>\n{E["user"]} {len(storage.PROFILES)}\n'
        f'{E["block"]} {len(storage.BLOCKED)+len(storage.BLOCKED_NAMES)}\n'
        f'{E["inf"]} {len(storage.UNLIMITED)}\n{E["gift"]} {len(storage.CODES)}\n'
        f'{E["key"]} {len(keys.alive())}/{storage.MIN_KEYS} • {E["tier"]} {keys.deep_count()}\n'
        f'{E["research"]} {harvest.STATS}\n'
        f'{E["proxy"]} {proxy.show()}\n{E["health"]} {storage.uptime()}'))

@router.message(Command("keys"))
async def h_keys(m: Message):
    storage.touch(m.from_user)
    g = storage.gate(m.from_user.id, m.from_user.username or "")
    if g: return await m.answer(g)
    if not storage.is_admin(m.from_user.id, m.from_user.username or ""):
        return await m.answer(f'{E["key"]} {len(keys.alive())}/{storage.MIN_KEYS}\n'
                              f'{E["memory"]} {len(storage.prof(m.from_user.id).killed)}')
    if not keys.KEYS: return await m.answer(f'{E["key"]} Empty — /seed ya /addkey')
    lines = [f'{E["key"]} {keys.total()} total • {E["tier"]} {keys.deep_count()}\n']
    for i, k in enumerate(keys.KEYS, 1):
        st = "🟢" if (k["alive"] and k["fails"] < 3) else "🔴"
        t = "💎" if k.get("tier", 1) >= 2 else "·"
        lines.append(f'{st}{t} <code>{i}. {keys.mask(k["key"])}</code> f{k["fails"]}')
    for part in split("\n".join(lines)):
        await m.answer(part)

@router.message(Command("ping"))
async def h_ping(m: Message):
    t = time.perf_counter()
    x = await m.answer(f'{E["ping"]}')
    await x.edit_text(f'{E["ping"]} <b>{int((time.perf_counter()-t)*1000)} ms</b>\n'
                      f'{E["key"]} {len(keys.alive())}\n{E["health"]} {storage.uptime()}\n'
                      f'{E["clock"]} {utc()}')

@router.message(Command("chk", "chl", "fuk", "kill"))
async def h_check(m: Message, cmd: CommandObject):
    try:
        p = storage.touch(m.from_user)
        g = storage.gate(m.from_user.id, m.from_user.username or "")
        if g: return await m.answer(g)
        if await verify_gate(m): return

        mode = "chk" if cmd.command in ("chk","chl") else "fuk"
        cost = C.CHK_COST if mode == "chk" else C.FUK_COST
        amount = C.CHK_AMOUNT if mode == "chk" else storage.KILL_AMOUNT

        raw = cmd.args or ""
        force = False
        if raw.lower().startswith("force "):
            force = True; raw = raw[6:].strip()
        if not raw and m.reply_to_message:
            rt = m.reply_to_message
            if rt.document:
                try: raw = (await m.bot.download(rt.document)).read().decode("utf-8","ignore")
                except Exception: raw = ""
            elif rt.text: raw = rt.text

        if not raw.strip():
            return await m.answer(f'{ASK_CHK if mode=="chk" else ASK_FUK}\n\n'
                                  f'{E["credit"]} {cost} • {storage.balance(p.uid)}')

        cards = parse_many(raw, C.MAX_CARDS)
        if not cards:
            return await m.answer(f'{E["no"]} No valid card\n\n'
                                  f'{ASK_CHK if mode=="chk" else ASK_FUK}')

        need = cost * len(cards)
        if storage.balance(p.uid) < need:
            return await m.answer(f'{E["credit"]} Need {need}, have {storage.balance(p.uid)}')

        if not keys.alive():
            w = await m.answer(f'{E["research"]} Keys research pe hain, wait karo...')
            from harvest import bootstrap
            asyncio.create_task(bootstrap(3, 150))
            got = 0
            for _ in range(40):
                await asyncio.sleep(1)
                if keys.alive(): got = len(keys.alive()); break
            try: await w.delete()
            except Exception: pass
            if not got:
                return await m.answer(f'{E["wait"]} Pool ban raha hai — 30-60 sec baad '
                                      f'/chk dobara bhejo\n{E["key"]} Admin: /addkey se key daalo')

        if len(cards) == 1:
            c = cards[0]
            storage.take(p.uid, cost)
            if expired(c):
                r = {"status":"EXPIRED","msg":"Card expired","key":"-","ms":0}
                return await m.answer(report(c, r, amount, await binfo(c)))
            r, info = await asyncio.gather(charge(p, c, mode, amount, force), binfo(c))
            s = p.stats; s["checked"] += 1
            if r["status"] in ("LIVE","KILLED"): s["live"] += 1
            if r["status"] == "DEAD": s["dead"] += 1
            if r["status"] == "KILLED": s["killed"] += 1
            return await m.answer(report(c, r, amount, info), disable_web_page_preview=True)

        for _ in range(len(cards)): storage.take(p.uid, cost)

        total = len(cards); res = [None]*total; done = 0
        use_file = total > C.FILE_ABOVE
        feed = Feed(await m.answer(f'{E["start"]} {total} cards...'), total) if total <= C.STREAM_BELOW else None
        prog = None if feed else await m.answer(f'{E["start"]} {total} queued...')

        q: asyncio.Queue = asyncio.Queue()
        for i, c in enumerate(cards): q.put_nowait((i, c))

        async def worker():
            nonlocal done
            while True:
                try: i, c = q.get_nowait()
                except asyncio.QueueEmpty: return
                if expired(c):
                    r, info = {"status":"EXPIRED","msg":"expired","key":"-","ms":0}, ""
                else:
                    r, info = await charge(p, c, mode, amount, force), await binfo(c)
                res[i] = (r, info); done += 1
                if feed:
                    feed.add(r["status"]); await feed.push(report(c, r, amount, info))
                elif prog and (done % 100 == 0 or done == total):
                    try: await prog.edit_text(f'{E["speed"]} {done}/{total}')
                    except Exception: pass

        await asyncio.gather(*(worker() for _ in range(min(C.WORKERS, total))))

        cnt = {}
        for r, _ in res:
            if r: cnt[r["status"]] = cnt.get(r["status"],0)+1
        s = p.stats; s["checked"] += total
        s["live"] += cnt.get("LIVE",0)+cnt.get("KILLED",0)
        s["dead"] += cnt.get("DEAD",0)+cnt.get("EXPIRED",0)
        s["killed"] += cnt.get("KILLED",0)
        s["already"] += cnt.get("ALREADY",0)

        summary = (f'{E["stats"]} <b>RESULT</b> — {total}\n'
                   f'{E["live"]} {cnt.get("LIVE",0)+cnt.get("KILLED",0)}  '
                   f'{E["dead"]} {cnt.get("DEAD",0)}  {E["already"]} {cnt.get("ALREADY",0)}  '
                   f'{E["otp"]} {cnt.get("OTP",0)}  {E["expired"]} {cnt.get("EXPIRED",0)}  '
                   f'{E["error"]} {cnt.get("ERROR",0)}\n{E["killed"]} {cnt.get("KILLED",0)} '
                   f'| {E["clock"]} {utc()}')

        if feed:
            await feed.close(); return
        if prog:
            try: await prog.delete()
            except Exception: pass

        if use_file:
            body = "\n".join(flat(c, r) for c, (r, _) in zip(cards, res) if r)
            doc = BufferedInputFile(body.encode(), filename=f"results_{int(time.time())}.txt")
            return await m.answer_document(doc, caption=summary)

        body = head(summary) + f'\n{E["bottom"]}\n\n' + "\n\n".join(
            report(c, r, amount, i) for c, (r, i) in zip(cards, res) if r)
        for part in split(body):
            await m.answer(part, disable_web_page_preview=True)
    except Exception as e:
        import logging
        logging.getLogger("chk").exception("h_check")
        try:
            await m.answer(f'{E["error"]} <b>Error</b>\n<code>{type(e).__name__}: {e}</code>')
        except Exception: pass

@router.message(Command("help", "cmds"))
async def h_help(m: Message):
    await m.answer(head(
        f'{E["bot"]} <b>Commands</b>\n\n'
        f'{E["live"]} /chk &lt;card&gt;\n{E["killed"]} /fuk &lt;card&gt;\n'
        f'{E["redeem"]} /redeem CODE\n{E["pool"]} /pool\n'
        f'{E["user"]} /me /stats /keys /ping /id /whoami /claim\n'
        f'{E["admin"]} /seed /fill /harvest /diag /testkey /reval /revoke /code /codes /addkey /block /health'))

@router.message(lambda m: m.text and m.text.startswith("/"))
async def h_invalid(m: Message):
    storage.touch(m.from_user)
    cmd = (m.text or "").split()[0]
    await m.answer(f'{E["no"]} <b>Invalid command</b> <code>{cmd}</code>\n'
                   f'{E["bot"]} /help se list dekho')