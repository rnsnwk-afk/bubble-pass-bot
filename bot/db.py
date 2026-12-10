"""SQLite storage for paid group access.

Safety rules baked in here:
* a member row is the ONLY reason the bot ever removes someone: kicks are selected from
  `members` (paid, timed, expired), never from the group's member list;
* applying a paid order is idempotent (orders.applied) and done in one transaction;
* every owner query is scoped by owner_id.
"""
from __future__ import annotations

import asyncio
import secrets
import time

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS groups (
    chat_id       INTEGER PRIMARY KEY,
    owner_id      INTEGER NOT NULL,
    title         TEXT NOT NULL,
    invite_link   TEXT,
    can_invite    INTEGER NOT NULL DEFAULT 0,
    can_restrict  INTEGER NOT NULL DEFAULT 0,
    active        INTEGER NOT NULL DEFAULT 1,
    about         TEXT,
    created_at    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS plans (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id   INTEGER NOT NULL,
    title     TEXT NOT NULL,
    days      INTEGER NOT NULL,            -- 0 = forever
    stars     INTEGER NOT NULL,
    rub       INTEGER NOT NULL DEFAULT 0,  -- 0 = only Stars
    active    INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
    chat_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    lifetime    INTEGER NOT NULL DEFAULT 0,
    expires_at  INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'active',   -- active | expired | removed
    source      TEXT NOT NULL DEFAULT 'paid',     -- paid | grant
    notified    TEXT NOT NULL DEFAULT '',
    updated_at  INTEGER NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS requests (
    chat_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS orders (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id      INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    plan_id      INTEGER NOT NULL,
    title        TEXT NOT NULL,
    days         INTEGER NOT NULL,
    method       TEXT NOT NULL,             -- stars | sbp | crypto
    amount       INTEGER NOT NULL,
    token        TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    external_id  TEXT,
    pay_url      TEXT,
    charge_id    TEXT,
    applied      INTEGER NOT NULL DEFAULT 0,
    created_at   INTEGER NOT NULL,
    paid_at      INTEGER
);
CREATE INDEX IF NOT EXISTS members_exp ON members(status, lifetime, expires_at);
"""

MAX_DAYS = 3650


def now() -> int:
    return int(time.time())


class PassError(Exception):
    """User-facing error."""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    async def _exec(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await self.conn.execute(sql, args)

    async def _all(self, sql: str, args: tuple = ()):
        async with self.lock:
            return list(await (await self.conn.execute(sql, args)).fetchall())

    async def _one(self, sql: str, args: tuple = ()):
        async with self.lock:
            return await (await self.conn.execute(sql, args)).fetchone()

    async def _tx(self, fn):
        async with self.lock:
            await self.conn.execute("BEGIN IMMEDIATE")
            try:
                res = await fn(self.conn)
            except BaseException:
                await self.conn.execute("ROLLBACK")
                raise
            await self.conn.execute("COMMIT")
            return res

    # ---- users --------------------------------------------------------------------------
    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        await self._exec("INSERT INTO users (user_id, username, first_name, created_at) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, first_name = excluded.first_name",
                         (user_id, username, first_name, now()))

    async def get_user(self, user_id: int):
        return await self._one("SELECT * FROM users WHERE user_id = ?", (user_id,))

    # ---- groups ----------------------------------------------------------------------------
    async def upsert_group(self, chat_id: int, owner_id: int, title: str, can_invite: bool, can_restrict: bool) -> bool:
        """Registers the group (first adder becomes the owner). Returns True if it is new."""
        row = await self.get_group(chat_id)
        if row:
            await self._exec("UPDATE groups SET title = ?, can_invite = ?, can_restrict = ?, active = 1 WHERE chat_id = ?",
                             (title, int(can_invite), int(can_restrict), chat_id))
            return False
        await self._exec("INSERT INTO groups (chat_id, owner_id, title, can_invite, can_restrict, created_at) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (chat_id, owner_id, title, int(can_invite), int(can_restrict), now()))
        return True

    async def get_group(self, chat_id: int):
        return await self._one("SELECT * FROM groups WHERE chat_id = ?", (chat_id,))

    async def owned_group(self, owner_id: int, chat_id: int):
        return await self._one("SELECT * FROM groups WHERE chat_id = ? AND owner_id = ?", (chat_id, owner_id))

    async def groups_of(self, owner_id: int):
        return await self._all("SELECT * FROM groups WHERE owner_id = ? ORDER BY created_at", (owner_id,))

    async def set_group(self, chat_id: int, **fields) -> None:
        allowed = {"invite_link", "can_invite", "can_restrict", "active", "about", "title", "chat_id"}
        assert set(fields) <= allowed
        sets = ", ".join(f"{k} = ?" for k in fields)
        await self._exec(f"UPDATE groups SET {sets} WHERE chat_id = ?", (*fields.values(), chat_id))

    async def migrate_chat(self, old_id: int, new_id: int) -> None:
        """A group upgraded to a supergroup gets a new id: carry everything over."""
        async def fn(c):
            for table in ("groups", "plans", "members", "requests", "orders"):
                await c.execute(f"UPDATE {table} SET chat_id = ? WHERE chat_id = ?", (new_id, old_id))
        await self._tx(fn)

    # ---- plans ------------------------------------------------------------------------------
    async def plans(self, chat_id: int):
        return await self._all("SELECT * FROM plans WHERE chat_id = ? AND active = 1 ORDER BY days = 0, days, stars",
                               (chat_id,))

    async def get_plan(self, plan_id: int):
        return await self._one("SELECT * FROM plans WHERE id = ? AND active = 1", (plan_id,))

    async def add_plan(self, chat_id: int, title: str, days: int, stars: int, rub: int, limit: int) -> int:
        if not 0 <= days <= MAX_DAYS:
            raise PassError(f"Срок от 1 до {MAX_DAYS} дней (или навсегда)")
        if not 1 <= stars <= 100_000 or not 0 <= rub <= 1_000_000:
            raise PassError("Цена вне допустимого диапазона")
        if len(await self.plans(chat_id)) >= limit:
            raise PassError(f"Не больше {limit} тарифов на группу")
        cur = await self._exec("INSERT INTO plans (chat_id, title, days, stars, rub, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                               (chat_id, title.strip()[:32] or "Доступ", days, stars, rub, now()))
        return cur.lastrowid

    async def update_plan_price(self, plan_id: int, stars: int, rub: int) -> None:
        if not 1 <= stars <= 100_000 or not 0 <= rub <= 1_000_000:
            raise PassError("Цена вне допустимого диапазона")
        await self._exec("UPDATE plans SET stars = ?, rub = ? WHERE id = ?", (stars, rub, plan_id))

    async def delete_plan(self, plan_id: int) -> None:
        # soft delete: old orders keep their reference, buyers can't pick it anymore
        await self._exec("UPDATE plans SET active = 0 WHERE id = ?", (plan_id,))

    # ---- members ------------------------------------------------------------------------------
    async def member(self, chat_id: int, user_id: int):
        return await self._one("SELECT * FROM members WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    @staticmethod
    def has_access(m) -> bool:
        return bool(m) and m["status"] == "active" and (m["lifetime"] or m["expires_at"] > now())

    async def _extend(self, c, chat_id: int, user_id: int, days: int, source: str) -> None:
        if days == 0:
            await c.execute(
                "INSERT INTO members (chat_id, user_id, lifetime, expires_at, status, source, notified, updated_at) "
                "VALUES (?, ?, 1, 0, 'active', ?, '', ?) ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "lifetime = 1, expires_at = 0, status = 'active', source = excluded.source, notified = '', updated_at = excluded.updated_at",
                (chat_id, user_id, source, now()))
        else:
            # time is added to what's left (renewing early loses nothing); lifetime stays lifetime
            await c.execute(
                "INSERT INTO members (chat_id, user_id, lifetime, expires_at, status, source, notified, updated_at) "
                "VALUES (?, ?, 0, ? + ?, 'active', ?, '', ?) ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "expires_at = CASE WHEN members.lifetime = 1 THEN 0 "
                "  ELSE MAX(CASE WHEN members.status = 'active' THEN members.expires_at ELSE 0 END, ?) + ? END, "
                "status = 'active', notified = '', updated_at = excluded.updated_at",
                (chat_id, user_id, now(), days * 86400, source, now(), now(), days * 86400))

    async def grant(self, chat_id: int, user_id: int, days: int) -> None:
        if not 0 <= days <= MAX_DAYS:
            raise PassError(f"Срок от 1 до {MAX_DAYS} дней или 0 = навсегда")
        await self._tx(lambda c: self._extend(c, chat_id, user_id, days, "grant"))

    async def revoke(self, chat_id: int, user_id: int) -> bool:
        cur = await self._exec("UPDATE members SET status = 'removed', updated_at = ? WHERE chat_id = ? AND user_id = ? "
                               "AND status = 'active'", (now(), chat_id, user_id))
        return bool(cur.rowcount)

    async def members_of(self, chat_id: int, limit: int = 15):
        return await self._all(
            "SELECT m.*, u.username, u.first_name FROM members m LEFT JOIN users u ON u.user_id = m.user_id "
            "WHERE m.chat_id = ? AND m.status = 'active' ORDER BY m.lifetime, m.expires_at LIMIT ?", (chat_id, limit))

    async def memberships(self, user_id: int):
        return await self._all(
            "SELECT m.*, g.title FROM members m JOIN groups g ON g.chat_id = m.chat_id "
            "WHERE m.user_id = ? AND m.status = 'active' ORDER BY g.title", (user_id,))

    async def due_for_removal(self, limit: int):
        """Paid, timed, active memberships whose time is up. The only source of kicks."""
        return await self._all("SELECT * FROM members WHERE status = 'active' AND lifetime = 0 AND expires_at > 0 "
                               "AND expires_at <= ? ORDER BY expires_at LIMIT ?", (now(), limit))

    async def mark_expired(self, chat_id: int, user_id: int) -> bool:
        cur = await self._exec("UPDATE members SET status = 'expired', updated_at = ? WHERE chat_id = ? AND user_id = ? "
                               "AND status = 'active' AND lifetime = 0 AND expires_at <= ?", (now(), chat_id, user_id, now()))
        return bool(cur.rowcount)

    async def expiring(self):
        return await self._all("SELECT m.*, g.title FROM members m JOIN groups g ON g.chat_id = m.chat_id "
                               "WHERE m.status = 'active' AND m.lifetime = 0 AND m.expires_at > ? AND m.expires_at < ?",
                               (now(), now() + 3 * 86400))

    async def add_notified(self, chat_id: int, user_id: int, tag: str) -> bool:
        cur = await self._exec("UPDATE members SET notified = notified || ? WHERE chat_id = ? AND user_id = ? "
                               "AND instr(notified, ?) = 0", (f",{tag}", chat_id, user_id, f",{tag}"))
        return bool(cur.rowcount)

    # ---- join requests ----------------------------------------------------------------------------
    async def add_request(self, chat_id: int, user_id: int) -> None:
        await self._exec("INSERT OR REPLACE INTO requests (chat_id, user_id, created_at) VALUES (?, ?, ?)",
                         (chat_id, user_id, now()))

    async def pop_request(self, chat_id: int, user_id: int) -> bool:
        cur = await self._exec("DELETE FROM requests WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
        return bool(cur.rowcount)

    # ---- orders -------------------------------------------------------------------------------------
    async def create_order(self, chat_id: int, user_id: int, plan, method: str, amount: int) -> dict:
        cur = await self._exec(
            "INSERT INTO orders (chat_id, user_id, plan_id, title, days, method, amount, token, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (chat_id, user_id, plan["id"], plan["title"], plan["days"], method, amount, secrets.token_hex(8), now()))
        return dict(await self.get_order(cur.lastrowid))

    async def get_order(self, oid: int):
        return await self._one("SELECT * FROM orders WHERE id = ?", (oid,))

    async def set_payment(self, oid: int, external_id: str, url: str) -> None:
        await self._exec("UPDATE orders SET external_id = ?, pay_url = ? WHERE id = ?", (external_id, url, oid))

    async def pay_and_apply(self, oid: int, charge_id: str) -> bool:
        """Mark paid AND grant access in one transaction, exactly once."""
        async def fn(c):
            o = await (await c.execute("SELECT * FROM orders WHERE id = ?", (oid,))).fetchone()
            if not o:
                return False
            cur = await c.execute("UPDATE orders SET status = 'paid', applied = 1, charge_id = ?, paid_at = ? "
                                  "WHERE id = ? AND applied = 0 AND status IN ('pending', 'expired')", (charge_id, now(), oid))
            if not cur.rowcount:
                return False
            await self._extend(c, o["chat_id"], o["user_id"], o["days"], "paid")
            return True
        return await self._tx(fn)

    async def to_check(self):
        return await self._all("SELECT * FROM orders WHERE status = 'pending' AND method IN ('sbp', 'crypto') "
                               "AND external_id IS NOT NULL")

    async def expire_orders(self, ttl_min: int) -> None:
        await self._exec("UPDATE orders SET status = 'expired' WHERE status = 'pending' AND created_at < ?",
                         (now() - ttl_min * 60,))

    async def stats(self, chat_id: int) -> dict:
        row = await self._one(
            "SELECT (SELECT COUNT(*) FROM members WHERE chat_id = ? AND status = 'active') AS active,"
            " (SELECT COUNT(*) FROM members WHERE chat_id = ? AND status = 'active' AND lifetime = 1) AS lifetime,"
            " (SELECT COUNT(*) FROM members WHERE chat_id = ? AND status = 'active' AND lifetime = 0"
            "   AND expires_at < ?) AS soon,"
            " (SELECT COUNT(*) FROM orders WHERE chat_id = ? AND status = 'paid' AND paid_at > ?) AS sales,"
            " (SELECT COALESCE(SUM(amount), 0) FROM orders WHERE chat_id = ? AND status = 'paid' AND method = 'stars'"
            "   AND paid_at > ?) AS stars,"
            " (SELECT COALESCE(SUM(amount), 0) FROM orders WHERE chat_id = ? AND status = 'paid' AND method != 'stars'"
            "   AND paid_at > ?) AS rub",
            (chat_id, chat_id, chat_id, now() + 3 * 86400, chat_id, now() - 30 * 86400, chat_id, now() - 30 * 86400,
             chat_id, now() - 30 * 86400))
        return dict(row)
