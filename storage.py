import random, string, time
import config as C

E = C.EMOJI

class Profile:
    __slots__ = ("uid","name","username","killed","stats","credits",
                 "verified","last","weekly")
    def __init__(s, uid, name="", username=""):
        s.uid=uid; s.name=name; s.username=username
        s.killed=set(); s.verified=False; s.credits=0; s.last=0.0; s.weekly=""
        s.stats={"checked":0,"live":0,"dead":0,"killed":0,"already":0,"ms":0,"n":0}
    def remember(s, pan):
        s.killed.add(pan)
        if len(s.killed) > C.KILLED_CAP: s.killed = set(list(s.killed)[-C.KILLED_CAP:])

PROFILES: dict[int, Profile] = {}
BLOCKED: set[int] = set()
BLOCKED_NAMES: set[str] = set()
UNLIMITED: set[int] = set()
ALLOWED: set[int] = set()
NAMES: dict[str, int] = {}
CODES: dict[str, dict] = {}
ADMIN_EXTRA: set[int] = set()
FIRST = None
NEW_ADMIN = set()
MIN_KEYS = C.MIN_KEYS
KILL_AMOUNT = C.KILL_AMOUNT
MODE = "open"
START = time.time()

def prof(uid, name="", username=""):
    if uid not in PROFILES: PROFILES[uid] = Profile(uid, name, username)
    p = PROFILES[uid]
    if name: p.name = name
    if username:
        p.username = username
        NAMES[username.lower()] = uid
    return p

def touch(u):
    global FIRST
    p = prof(u.id, u.first_name or "", u.username or "")
    p.last = time.time()
    if is_admin(u.id, u.username or ""): UNLIMITED.add(u.id)
    if not C.ADMIN_IDS and not C.ADMIN_NAMES and FIRST is None:
        FIRST = u.id; ADMIN_EXTRA.add(u.id); UNLIMITED.add(u.id); NEW_ADMIN.add(u.id)
    return p

def is_admin(u, username=""):
    if u in C.ADMIN_IDS or u in ADMIN_EXTRA: return True
    un = (username or "").lower().lstrip("@")
    if un and un in C.ADMIN_NAMES:
        ADMIN_EXTRA.add(u); UNLIMITED.add(u); return True
    if FIRST == u: return True
    return False

def grant(u):
    ADMIN_EXTRA.add(u); UNLIMITED.add(u)

def gate(u, username=""):
    if u in BLOCKED or (username and username.lower().lstrip("@") in BLOCKED_NAMES):
        return f"{E['block']} You are blocked"
    if MODE == "closed" and not is_admin(u, username) and u not in ALLOWED:
        return f"{E['lock']} Bot is closed. Ask admin for access"
    return None

def balance(u):
    if u in UNLIMITED or is_admin(u): return 999999999
    p = PROFILES.get(u)
    return p.credits if p else 0

def take(u, cost):
    if u in UNLIMITED or is_admin(u): return True
    p = PROFILES.get(u)
    if not p or p.credits < cost: return False
    p.credits -= cost
    return True

def resolve(name):
    if not name: return None
    return NAMES.get(name.lower().lstrip("@"))

def new_code(credits, seconds):
    for _ in range(80):
        c = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
        if c not in CODES:
            CODES[c] = {"n": credits, "exp": time.time() + seconds}
            return c
    return None

def redeem(code):
    d = CODES.get(code)
    if not d: return None
    left = d["exp"] - time.time()
    if left <= 0:
        CODES.pop(code, None); return None
    CODES.pop(code, None)
    return d["n"], int(left)

def purge_codes():
    now = time.time()
    for c in [c for c, d in CODES.items() if d["exp"] <= now]:
        CODES.pop(c, None)

def fmt_sec(s):
    s = int(s)
    if s >= 86400: return f"{s//86400}d"
    if s >= 3600: return f"{s//3600}h"
    if s >= 60: return f"{s//60}m"
    return f"{s}s"

def uptime():
    s = int(time.time() - START)
    return f"{s//3600}h {(s%3600)//60}m {s%60}s"