from datetime import datetime, timezone

import config

TOP = "┏━━━━━━━━━━━━━━━━━━━"
MID = "┠───────────────────"

LIVE = "LIVE"
DEAD = "DEAD"
BLOCKED = "ALREADY BLOCKED"
RETRY = "RETRY"
ERR = "ERROR"

DEAD_CODES = {
    "do_not_honor", "generic_decline", "card_declined", "insufficient_funds",
    "incorrect_cvc", "invalid_cvc", "expired_card", "incorrect_number",
    "invalid_number", "invalid_expiry_month", "invalid_expiry_year",
    "processing_error", "call_issuer",
}
BLOCK_CODES = {
    "pickup_card", "restricted_card", "lost_card", "stolen_card",
    "velocity_exceeded", "card_not_supported", "currency_not_supported",
    "transaction_not_allowed",
}
RETRY_CODES = {"fraudulent", "authentication_required", "approve_with_id", "try_again_later"}


def ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def classify(code: str, raw_status: str = "") -> str:
    c = (code or "").lower()
    s = (raw_status or "").lower()
    if s in ("live", "charged", "succeeded"):
        return LIVE
    if s in ("dead", "blocked", "retry", "err", "error"):
        return {"dead": DEAD, "blocked": BLOCKED, "retry": RETRY}.get(s, ERR)
    if c in DEAD_CODES:
        return DEAD
    if c in BLOCK_CODES:
        return BLOCKED
    if c in RETRY_CODES:
        return RETRY
    return DEAD if c else ERR


def badge(status: str) -> str:
    return {
        LIVE: "🟢 LIVE",
        DEAD: "🔴 DEAD",
        BLOCKED: "🟠 ALREADY BLOCKED",
        RETRY: "🟡 RETRY",
        ERR: "⚫ ERROR",
    }.get(status, "⚫ ERROR")


def _head(kind: str, owner) -> str:
    name = getattr(owner, "username", None) or getattr(owner, "id", "?")
    return (
        f"{TOP}\n"
        f"👑 @{name}\n"
        f"{MID}\n"
        f"{kind}\n"
    )


def _tail(px: str, ms: int) -> str:
    return (
        f"{MID}\n"
        f"🌐 {px}\n"
        f"⚡ {ms} ms\n"
        f"🕒 {ts()}\n"
        f"🤖 {config.BOT_NAME}"
    )


def chk_block(card: str, owner, px: str, status: str, code: str, msg: str, ms: int = 0) -> str:
    st = classify(code, status)
    return (
        _head("✅ <b>CHECK</b>", owner)
        + f"💳 <code>{card}</code>\n"
        + f"{MID}\n"
        + f"{badge(st)}\n"
        + f"📟 {code or '-'}\n"
        + f"💬 {(msg or '-')[:120]}\n"
        + _tail(px, ms)
    )


def kill_block(card: str, owner, px: str, status: str, code: str, msg: str, ms: int = 0) -> str:
    st = classify(code, status)
    return (
        _head("🔪 <b>KILL</b>", owner)
        + f"💳 <code>{card}</code>\n"
        + f"{MID}\n"
        + f"{badge(st)}\n"
        + f"📟 {code or '-'}\n"
        + f"💬 {(msg or '-')[:120]}\n"
        + _tail(px, ms)
    )
