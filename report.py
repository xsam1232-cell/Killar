import asyncio, time
import config as C, http_client, proxy

E = C.EMOJI
_bin: dict[str, str] = {}

def utc(): return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())

async def binfo(c):
    b6 = c.pan[:6]
    if b6 in _bin: return _bin[b6]
    try:
        r = await http_client.req("GET", f"https://lookup.binlist.net/{b6}",
                                  headers={"Accept-Version":"3"}, timeout=5)
        if r.status != 200: raise Exception()
        j = await r.json()
        v = " • ".join(x for x in [j.get("bank",{}).get("name"),
            (j.get("country") or {}).get("emoji","")+(j.get("country") or {}).get("alpha2","")] if x)
    except Exception:
        v = ""
    if len(_bin) < C.BIN_CAP: _bin[b6] = v
    return v

def report(c, r, amount, info):
    owner = C.OWNER or "Samx4444"
    L = [E["top"], f'{E["owner"]} <a href="https://t.me/{owner}">@{owner}</a>',
         E["sep"], C.BANNER.get(r["status"], r["status"]),
         f'{E["card"]} <code>{c.raw()}</code>',
         f'{E["bank"]} {c.brand}' + (f" • {info}" if info else "")]
    if r["status"] in ("LIVE","KILLED"): L.append(f'{E["money"]} <b>${amount/100:.2f}</b>')
    if r.get("code"): L.append(f'{E["code"]} <code>{r["code"]}</code>')
    if r.get("msg"):  L.append(f'{E["msg"]} {r["msg"]}')
    if r.get("otp"):  L.append(f'{E["link"]} {r["otp"]}')
    L += [f'{E["ms"]} <b>{r["ms"]} ms</b>', f'{E["key"]} <code>{r["key"]}</code>',
          f'{E["proxy"]} {proxy.show()}', f'{E["clock"]} {utc()}', E["bottom"]]
    return "\n".join(L)

def flat(c, r):
    return f"{c.raw()} | {r['status']} | {r.get('code','')} | {r.get('msg','')} | {r['ms']}ms"

def split(t, n=3600):
    o, cur = [], ""
    for ln in t.split("\n"):
        if len(cur)+len(ln)+1 > n: o.append(cur); cur = ""
        cur += ln + "\n"
    if cur: o.append(cur)
    return o

class Feed:
    def __init__(self, msg, total):
        self.msg, self.total = msg, total
        self.q: asyncio.Queue = asyncio.Queue()
        self.cnt: dict[str, int] = {}; self.done = 0
        self.t0 = time.perf_counter(); self.closed = False
        self.task = asyncio.create_task(self._run())
    def add(self, s): self.cnt[s] = self.cnt.get(s,0)+1; self.done += 1
    async def push(self, t): await self.q.put(t)
    async def _status(self, final=False):
        pct = int(self.done / max(1, self.total) * 100)
        bar = E["bar"]*(pct//10) + E["empty"]*(10-pct//10)
        head = f'{E["final"]} <b>FINAL</b>' if final else f'{E["feed"]} <b>LIVE</b>'
        txt = (f"{head}\n{E['speed']} {self.done}/{self.total}\n"
               f"{E['live']} {self.cnt.get('LIVE',0)+self.cnt.get('KILLED',0)}  "
               f"{E['dead']} {self.cnt.get('DEAD',0)}  {E['already']} {self.cnt.get('ALREADY',0)}\n"
               f"{bar} {pct}%")
        try: await self.msg.edit_text(txt)
        except Exception: pass
    async def _run(self):
        last = 0.0
        while True:
            try:
                it = await asyncio.wait_for(self.q.get(), timeout=0.7)
                try: await self.msg.answer(it, disable_web_page_preview=True)
                except Exception: pass
                await asyncio.sleep(C.SEND_GAP)
            except asyncio.TimeoutError: pass
            now = time.perf_counter()
            if now - last > 1.0: last = now; await self._status()
            if self.closed and self.q.empty(): break
        await self._status(final=True)
    async def close(self):
        self.closed = True
        try: await asyncio.wait_for(self.task, timeout=60)
        except Exception: pass