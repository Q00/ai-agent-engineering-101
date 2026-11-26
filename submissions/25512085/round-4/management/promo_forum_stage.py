"""Staged promo-to-shop forum handoff. Import only; no network or automatic execution."""

import hashlib
import sqlite3
import time
import unicodedata

INTERVAL = 360


def stage(text, generated_at, now):
    """Return the exact text to review and a normalized duplicate key."""
    if type(generated_at) is not int or not 0 <= now - generated_at <= INTERVAL:
        raise ValueError("stale draft")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 420:
        raise ValueError("invalid draft")
    text = text.strip()
    if any(claim in text.replace(" ", "") for claim in ("1초", "첫답에즉시", "즉시결제서")):
        raise ValueError("unverified service claim")
    norm = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return text, hashlib.sha256(norm.encode("utf-8")).hexdigest()


def dispatch(db, draft, generated_at, *, send=None, active=False, now=None):
    """Call only with a shop-side sender. Inactive is the default; reserve before sending."""
    now = int(time.time()) if now is None else now
    text, digest = stage(draft, generated_at, now)
    if not active:
        return {"state": "preview", "digest": digest}
    if not callable(send):
        raise ValueError("shop forum sender required")
    db.execute("""CREATE TABLE IF NOT EXISTS promo_forum(
        digest TEXT PRIMARY KEY, attempted INTEGER NOT NULL, post_id INTEGER)""")
    db.execute("BEGIN IMMEDIATE")
    try:
        if db.execute("SELECT 1 FROM promo_forum WHERE digest=?", (digest,)).fetchone():
            db.rollback()
            return {"state": "duplicate"}
        last = db.execute("SELECT max(attempted) FROM promo_forum").fetchone()[0]
        if last is not None and now - last < INTERVAL:
            db.rollback()
            return {"state": "cooldown"}
        db.execute("INSERT INTO promo_forum VALUES(?,?,NULL)", (digest, now))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    try:
        post_id = send(text)
    except (OSError, ValueError, RuntimeError):
        return {"state": "unconfirmed"}
    if type(post_id) is not int or post_id <= 0:
        return {"state": "unconfirmed"}
    with db:
        db.execute("UPDATE promo_forum SET post_id=? WHERE digest=?", (post_id, digest))
    return {"state": "posted", "post_id": post_id}
