import random, time
import config as C

KEYS: list[dict] = []
SEEN: set[str] = set()

def alive(tier_min=1):
    return [k for k in KEYS if k["alive"] and k["fails"] < 3 and k.get("tier", 1) >= tier_min]
def deep_count(): return len(alive(2))
def total(): return len(KEYS)
def mask(k): return k[:11] + "…" + k[-4:] if len(k) > 20 else k

def add(key, tier=1):
    if key in SEEN: return False
    SEEN.add(key)
    KEYS.append({"key": key, "alive": True, "fails": 0, "tier": tier, "ts": int(time.time())})
    return True

def promote(key):
    for k in KEYS:
        if k["key"] == key: k["tier"] = 2

def wipe(keep=0):
    if keep <= 0:
        KEYS.clear(); SEEN.clear(); return
    best = sorted(KEYS, key=lambda k: (-k.get("tier", 1), k["fails"]))[:keep]
    KEYS.clear(); KEYS.extend(best)
    SEEN.clear(); SEEN.update(k["key"] for k in best)

def prune():
    for k in KEYS:
        if k["fails"] >= 3: k["alive"] = False
    if len(KEYS) > C.POOL_CAP:
        for k in [k for k in KEYS if not k["alive"]]: KEYS.remove(k)
    if len(KEYS) > C.POOL_CAP: del KEYS[:-C.POOL_CAP]

def pick(exclude=None, tier_min=1):
    pool = [k for k in alive(tier_min) if not exclude or k["key"] not in exclude]
    if not pool and tier_min > 1:
        pool = [k for k in alive(1) if not exclude or k["key"] not in exclude]
    if not pool: return None
    pool.sort(key=lambda k: (-k.get("tier", 1), k["fails"]))
    return random.choice(pool[:max(1, len(pool)//2)])["key"]

def bump(key, hard=True):
    for k in KEYS:
        if k["key"] == key:
            if hard: k["fails"] += 1
            else: k["fails"] = max(0, k["fails"]-1)