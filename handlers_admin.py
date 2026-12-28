import asyncio, re
from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
import config as C, keys, storage, proxy
from harvest import harvest, bootstrap, validate_deep, diag, add_manual, check_key

router = Router()
E = C.EMOJI
DUR = re.compile(r"^(\d+)([smhd])$")

def adm(fn):
    async def w(m: Message, *a, **k):
        if not storage.is_admin(m.from_user.id, m.from_user.username or ""):
            return await m.answer(f'{E["lock"]} Admin only — /whoami ya /claim')
        return await fn(m, *a, **k)
    return w

def target(m, arg):
    if m.reply_to_message: return m.reply_to_message.from_user.id, None
    arg = (arg or "").strip()
    if not arg: return None, None
    if arg.lstrip("@").isdigit(): return int(arg.lstrip("@")), None
    return storage.resolve(arg), arg.lstrip("@").lower()

def parse_dur(s):
    m = DUR.match((s or "").strip().lower())
    if not m: return None
    n, u = int(m.group(1)), m.group(2)
    return min(n * {"s":1,"m":60,"h":3600,"d":86400}[u], C.CODE_MAX_SEC)

@router.message(Command("code"))
@adm
async def h_code(m: Message, cmd: CommandObject):
    parts = (cmd.args or "").split()
    if not parts:
        return await m.answer(
            f'{E["gift"]} <b>Format</b>\n\n'
            f'<code>/code 499 25d</code> — 499 credits, 25 din\n'
            f'<code>/code 30 44m</code> — 30 credits, 44 minute\n'
            f'<code>/code 1000 24h</code> — 1000 credits, 24 ghante\n'
            f'<code>/code @user</code> — unlimited credits\n\n'
            f's = second • m = minute • h = hour • d = day\n'
            f'{E["warn"]} duration optional (default 24h)')

    if not parts[0].lstrip("@").isdigit():
        uid = storage.resolve(parts[0])
        if not uid: return await m.answer(f'{E["no"]} User must /start first')
        storage.UNLIMITED.add(uid)
        return await m.answer(f'{E["inf"]} @{parts[0].lstrip("@")} unlimited credits\n'
                              f'{E["warn"]} admin commands nahi milenge')

    try: n = int(parts[0])
    except Exception: return await m.answer(f'{E["warn"]} /code 499 25d')
    if n < 1: return await m.answer(f'{E["warn"]} credits 1+')
    if n > C.CODE_MAX_CREDITS:
        return await m.answer(f'{E["warn"]} max {C.CODE_MAX_CREDITS} credits')

    sec = C.CODE_DEFAULT_SEC
    if len(parts) > 1:
        got = parse_dur(parts[1])
        if got is None:
            return await m.answer(f'{E["warn"]} duration galat — 30s 44m 12h 3d')
        sec = got

    storage.purge_codes()
    code = storage.new_code(n, sec)
    if not code: return await m.answer(f'{E["error"]} generate fail')

    await m.answer(f'{E["gift"]} <b>Code ready</b>\n'
                   f'{E["credit"]} {n} credits\n'
                   f'{E["timer"]} {storage.fmt_sec(sec)} valid\n\n'
                   f'<code>/redeem {code}</code>\n'
                   f'{E["warn"]} ek baar chalega, phir expire')

@router.message(Command("codes"))
@adm
async def h_codes(m: Message):
    storage.purge_codes()
    if not storage.CODES: return await m.answer(f'{E["ok"]} koi active code nahi')
    import time
    out = [f'{E["gift"]} <b>Active codes</b> ({len(storage.CODES)})']
    for c, d in list(storage.CODES.items())[:40]:
        left = max(int(d["exp"] - time.time()), 0)
        out.append(f'• <code>{c}</code> — {d["n"]}🪙 • {storage.fmt_sec(left)}')
    await m.answer("\n".join(out))

@router.message(Command("testkey"))
@adm
async def h_testkey(m: Message, cmd: CommandObject):
    raw = cmd.args or ""
    if not raw and m.reply_to_message and m.reply_to_message.text:
        raw = m.reply_to_message.text
    found = [k.strip() for k in raw.replace("\n", ",").split(",") if k.strip().startswith("sk_")]
    if not found: return await m.answer(f'{E["test"]} /testkey sk_live_xxx')
    out = []
    for k in found[:5]:
        d = await check_key(k)
        if d["ok"]:
            out.append(f'🟢 <code>{keys.mask(k)}</code>\n'
                       f'{E["money"]} {d["balance"]} • charge: '
                       f'{"✅" if d["charge"] else "❌"}')
        else:
            out.append(f'🔴 <code>{keys.mask(k)}</code>\n{E["warn"]} {d["why"]}')
    await m.answer(f'{E["test"]} <b>Key test</b>\n\n' + "\n\n".join(out))

@router.message(Command("addkey"))
@adm
async def h_addkey(m: Message, cmd: CommandObject):
    raw = cmd.args or ""
    if not raw and m.reply_to_message and m.reply_to_message.text:
        raw = m.reply_to_message.text
    found = [k.strip() for k in raw.replace("\n", ",").split(",") if k.strip().startswith("sk_")]
    if not found: return await m.answer(f'{E["key"]} /addkey sk_live_xxx')
    ok = bad = dup = 0
    for k in found[:20]:
        r = await add_manual(k)
        if r == "ok": ok += 1
        elif r == "dup": dup += 1
        else: bad += 1
    await m.answer(f'{E["key"]} added {ok} • invalid {bad} • dup {dup}\n'
                   f'{E["pool"]} pool {len(keys.alive())} • {E["tier"]} {keys.deep_count()}')

@router.message(Command("diag"))
@adm
async def h_diag(m: Message):
    d = await diag()
    await m.answer(f'{E["diag"]} <b>Sources</b>\n' + "\n".join(f'• {k}: {v}' for k, v in d.items()))

@router.message(Command("seed", "harvest"))
@adm
async def h_seed(m: Message):
    x = await m.answer(f'{E["seed"]} Bootstrapping...')
    await bootstrap(5, 100)
    await x.edit_text(f'{E["harvest"]} pool {len(keys.alive())} • {E["tier"]} {keys.deep_count()}')

@router.message(Command("fill"))
@adm
async def h_fill(m: Message):
    x = await m.answer(f'{E["harvest"]} Harvesting...')
    n = await harvest(300)
    await x.edit_text(f'{E["ok"]} +{n} • pool {len(keys.alive())} • {E["tier"]} {keys.deep_count()}')

@router.message(Command("reval"))
@adm
async def h_reval(m: Message):
    x = await m.answer(f'{E["check"]} Revalidating...')
    pool = [k for k in keys.KEYS if k["alive"]]
    res = await asyncio.gather(*(validate_deep(k["key"]) for k in pool)) if pool else []
    drop = 0
    for k, ok in zip(pool, res):
        if not ok: k["alive"] = False; drop += 1
    keys.prune()
    await x.edit_text(f'{E["check"]} {drop} dropped • {len(keys.alive())} left')

@router.message(Command("revoke"))
@adm
async def h_revoke(m: Message, cmd: CommandObject):
    arg = (cmd.args or "").strip().lstrip("@")
    if arg:
        uid = int(arg) if arg.isdigit() else storage.resolve(arg)
        if uid:
            for s in (storage.ALLOWED, storage.UNLIMITED, storage.BLOCKED): s.discard(uid)
        storage.BLOCKED_NAMES.discard(arg.lower())
        return await m.answer(f'{E["revoke"]} {arg} reset')
    x = await m.answer(f'{E["revoke"]} Flushing...')
    keys.wipe(keep=C.KEEP_KEYS)
    await bootstrap(3, 60)
    await x.edit_text(f'{E["fresh"]} pool {len(keys.alive())} • {E["tier"]} {keys.deep_count()}')

@router.message(Command("proxy"))
@adm
async def h_proxy(m: Message):
    await m.answer(f'{E["proxy"]} {proxy.show()}\n{len(proxy.POOL)} ({len(proxy.healthy())} ok)')

@router.message(Command("iprotate"))
@adm
async def h_iprotate(m: Message):
    x = await m.answer(f'{E["reload"]} Rotating...')
    n = await proxy.force_rotate()
    await x.edit_text(f'{E["net"]} {proxy.show()} • +{n}')

@router.message(Command("min"))
@adm
async def h_min(m: Message, cmd: CommandObject):
    try: storage.MIN_KEYS = max(3, min(200, int(cmd.args)))
    except Exception: return await m.answer(f'{E["warn"]} /min 25')
    await m.answer(f'{E["pool"]} {storage.MIN_KEYS}')

@router.message(Command("amt"))
@adm
async def h_amt(m: Message, cmd: CommandObject):
    try:
        a = round(float(cmd.args.replace("$","")) * 100); assert 50 <= a <= 50000
    except Exception: return await m.answer(f'{E["warn"]} /amt 1')
    storage.KILL_AMOUNT = a
    await m.answer(f'{E["money"]} ${a/100:.2f}')

@router.message(Command("mode"))
@adm
async def h_mode(m: Message, cmd: CommandObject):
    v = (cmd.args or "").strip().lower()
    if v not in ("open","closed"): return await m.answer(f'{E["mode"]} open | closed')
    storage.MODE = v
    await m.answer(f'{E["mode"]} {v}')

@router.message(Command("allow"))
@adm
async def h_allow(m: Message, cmd: CommandObject):
    uid, name = target(m, cmd.args)
    if not uid: return await m.answer(f'{E["warn"]} /allow @user | 123')
    storage.ALLOWED.add(uid); storage.BLOCKED.discard(uid)
    if name: storage.BLOCKED_NAMES.discard(name)
    await m.answer(f'{E["allow"]} {uid}')

@router.message(Command("block"))
@adm
async def h_block(m: Message, cmd: CommandObject):
    uid, name = target(m, cmd.args)
    if not uid and not name: return await m.answer(f'{E["warn"]} /block @user | 123')
    if uid:
        storage.BLOCKED.add(uid); storage.UNLIMITED.discard(uid); storage.ALLOWED.discard(uid)
    if name: storage.BLOCKED_NAMES.add(name)
    await m.answer(f'{E["block"]} {"@"+name if name else uid}')

@router.message(Command("unblock"))
@adm
async def h_unblock(m: Message, cmd: CommandObject):
    uid, name = target(m, cmd.args)
    if uid: storage.BLOCKED.discard(uid)
    if name: storage.BLOCKED_NAMES.discard(name)
    await m.answer(f'{E["unblock"]} {"@"+name if name else uid}')

@router.message(Command("blocked"))
@adm
async def h_blocked(m: Message):
    if not storage.BLOCKED and not storage.BLOCKED_NAMES:
        return await m.answer(f'{E["ok"]} none')
    out = [f'{E["block"]}']
    for u in list(storage.BLOCKED)[:50]: out.append(f'• <code>{u}</code>')
    for n in list(storage.BLOCKED_NAMES)[:50]: out.append(f'• @{n}')
    await m.answer("\n".join(out))

@router.message(Command("credit"))
@adm
async def h_credit(m: Message, cmd: CommandObject):
    parts = (cmd.args or "").split()
    if len(parts) < 2: return await m.answer(f'{E["warn"]} /credit @user 100')
    uid = int(parts[0]) if parts[0].isdigit() else storage.resolve(parts[0])
    if not uid: return await m.answer(f'{E["no"]} not found')
    try: n = int(parts[1])
    except Exception: return await m.answer(f'{E["warn"]} /credit @user 100')
    p = storage.prof(uid); p.credits = max(0, p.credits + n)
    await m.answer(f'{E["credit"]} {uid} → {p.credits}')

@router.message(Command("unlimited"))
@adm
async def h_unlimited(m: Message, cmd: CommandObject):
    uid, name = target(m, cmd.args)
    if not uid: return await m.answer(f'{E["warn"]} /unlimited @user')
    if uid in storage.UNLIMITED:
        storage.UNLIMITED.discard(uid)
        return await m.answer(f'{E["no"]} @{name or uid} normal')
    storage.UNLIMITED.add(uid)
    await m.answer(f'{E["inf"]} @{name or uid} unlimited credits')

@router.message(Command("user"))
@adm
async def h_user(m: Message, cmd: CommandObject):
    uid, _ = target(m, cmd.args)
    if not uid: return await m.answer(f'{E["warn"]} /user @name | 123')
    p = storage.PROFILES.get(uid)
    if not p: return await m.answer(f'{E["no"]} no data')
    tag = f'{E["inf"]} unlimited' if uid in storage.UNLIMITED else f'{E["credit"]} {p.credits}'
    await m.answer(f'{E["user"]} <code>{uid}</code> @{p.username or "—"}\n{tag}\n'
                   f'{E["memory"]} {len(p.killed)}\n{E["stats"]} {p.stats["checked"]}')

@router.message(Command("health"))
@adm
async def h_health(m: Message):
    import webserver, antisleep, harvest
    await m.answer(f'{E["health"]} OK\n{E["port"]} {webserver.STATE.get("port")}\n'
                   f'{E["proxy"]} {proxy.show()}\n{E["key"]} {len(keys.alive())}/{storage.MIN_KEYS}\n'
                   f'{E["tier"]} {keys.deep_count()}\n{E["research"]} {harvest.STATS}\n'
                   f'{E["gift"]} {len(storage.CODES)} codes\n'
                   f'{E["sleep"]} {antisleep.STATE["pings"]}\n{E["up"]} {storage.uptime()}')

@router.message(Command("broadcast"))
@adm
async def h_broadcast(m: Message, cmd: CommandObject):
    if not cmd.args: return await m.answer(f'{E["warn"]} /broadcast text')
    ok = bad = 0
    for uid in list(storage.PROFILES):
        try: await m.bot.send_message(uid, f'{E["broadcast"]} {cmd.args}'); ok += 1
        except Exception: bad += 1
        await asyncio.sleep(0.05)
    await m.answer(f'{E["ok"]} {ok} / {bad}')