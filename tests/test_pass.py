"""Offline tests for paid group access. Nothing here talks to Telegram.

    python -m unittest -v tests.test_pass
"""
from __future__ import annotations

import os
import tempfile
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace

os.environ.setdefault("BOT_TOKEN", "123456:TEST")

from aiogram.fsm.context import FSMContext  # noqa: E402
from aiogram.fsm.storage.base import StorageKey  # noqa: E402
from aiogram.fsm.storage.memory import MemoryStorage  # noqa: E402

from bot.config import load_config  # noqa: E402
from bot.db import Database, PassError, now  # noqa: E402
from bot.handlers import group as group_h  # noqa: E402
from bot.handlers import owner as owner_h  # noqa: E402
from bot.services.access import Access  # noqa: E402

CHAT, OWNER, BUYER, OTHER, ADMIN2 = -100500, 11, 22, 33, 44


class FakeBot:
    def __init__(self):
        self.calls: list = []
        self.admins = {OWNER, ADMIN2}

    def _log(self, *a):
        self.calls.append(a)

    async def get_me(self):
        return SimpleNamespace(username="pass_bot", id=1)

    async def send_message(self, chat_id, text, **kw):
        self._log("send", chat_id, text)
        return SimpleNamespace(message_id=1)

    async def approve_chat_join_request(self, chat_id, user_id):
        self._log("approve", chat_id, user_id)
        return True

    async def ban_chat_member(self, chat_id, user_id, **kw):
        self._log("ban", chat_id, user_id)
        return True

    async def unban_chat_member(self, chat_id, user_id, **kw):
        self._log("unban", chat_id, user_id, kw.get("only_if_banned"))
        return True

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status="administrator" if user_id in self.admins else "member")

    async def create_chat_invite_link(self, chat_id, **kw):
        self._log("link", chat_id, kw.get("creates_join_request"))
        return SimpleNamespace(invite_link=f"https://t.me/+req{len(self.calls)}")

    async def revoke_chat_invite_link(self, chat_id, link):
        self._log("revoke", chat_id, link)
        return True

    def sent_to(self, uid):
        return [c[2] for c in self.calls if c[0] == "send" and c[1] == uid]

    def kicked(self):
        return [c[2] for c in self.calls if c[0] == "ban"]


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Database(os.path.join(tempfile.mkdtemp(), "p.db"))
        await self.db.connect()
        self.cfg = replace(load_config(), admin_ids=frozenset(), demo_payments=True)
        self.bot = FakeBot()
        self.access = Access(self.bot, self.db, self.cfg)
        for u in (OWNER, BUYER, OTHER):
            await self.db.upsert_user(u, f"u{u}", f"U{u}")
        await self.db.upsert_group(CHAT, OWNER, "Клуб трейдеров", True, True)
        await self.access.ensure_link(CHAT)
        self.month = await self.db.add_plan(CHAT, "Месяц", 30, 99, 149, 6)
        self.forever = await self.db.add_plan(CHAT, "Навсегда", 0, 990, 1490, 6)

    async def asyncTearDown(self):
        await self.db.close()

    async def buy(self, plan_id, user=BUYER, method="sbp"):
        o = await self.access.create_order(user, plan_id, method)
        await self.access.demo_pay(user, o["id"])
        return o


class PlansTest(Base):
    async def test_validation_and_limit(self):
        with self.assertRaises(PassError):
            await self.db.add_plan(CHAT, "x", 5000, 10, 0, 6)
        with self.assertRaises(PassError):
            await self.db.add_plan(CHAT, "x", 7, 0, 0, 6)
        for i in range(4):
            await self.db.add_plan(CHAT, f"p{i}", 7 + i, 10, 0, 6)
        with self.assertRaises(PassError):
            await self.db.add_plan(CHAT, "seventh", 7, 10, 0, 6)

    async def test_methods_follow_rub_price(self):
        stars_only = await self.db.get_plan(await self.db.add_plan(CHAT, "Stars", 7, 10, 0, 6))
        self.assertEqual(self.access.methods(stars_only), ["stars"])
        self.assertEqual(self.access.methods(await self.db.get_plan(self.month)), ["stars", "sbp", "crypto"])
        with self.assertRaises(PassError):
            await self.access.create_order(BUYER, stars_only["id"], "sbp")

    async def test_deleted_plan_cant_be_bought(self):
        await self.db.delete_plan(self.month)
        with self.assertRaises(PassError):
            await self.access.create_order(BUYER, self.month, "stars")


class AccessTest(Base):
    async def test_timed_then_renew_adds_remaining(self):
        await self.buy(self.month)
        m = await self.db.member(CHAT, BUYER)
        self.assertAlmostEqual(m["expires_at"], now() + 30 * 86400, delta=5)
        await self.buy(self.month)
        self.assertAlmostEqual((await self.db.member(CHAT, BUYER))["expires_at"], now() + 60 * 86400, delta=5)

    async def test_lifetime_stays_lifetime(self):
        await self.buy(self.forever)
        await self.buy(self.month)                              # a later timed purchase must not downgrade
        m = await self.db.member(CHAT, BUYER)
        self.assertEqual((m["lifetime"], m["expires_at"]), (1, 0))
        self.assertTrue(self.db.has_access(m))

    async def test_applied_exactly_once(self):
        o = await self.access.create_order(BUYER, self.month, "sbp")
        self.assertTrue(await self.access.apply(o["id"], "x"))
        self.assertFalse(await self.access.apply(o["id"], "x"))
        self.assertAlmostEqual((await self.db.member(CHAT, BUYER))["expires_at"], now() + 30 * 86400, delta=5)

    async def test_expired_member_renews_from_now(self):
        await self.buy(self.month)
        await self.db._exec("UPDATE members SET expires_at = ?, status = 'expired' WHERE user_id = ?",
                            (now() - 10 * 86400, BUYER))
        await self.buy(self.month)
        self.assertAlmostEqual((await self.db.member(CHAT, BUYER))["expires_at"], now() + 30 * 86400, delta=5)

    async def test_stars_checks(self):
        o = await self.access.create_order(BUYER, self.month, "stars")
        payload = o["invoice"]["payload"]
        self.assertIsNone(await self.access.stars_precheck(payload, BUYER, "XTR", 99))
        self.assertIsNotNone(await self.access.stars_precheck(payload, OTHER, "XTR", 99))
        self.assertIsNotNone(await self.access.stars_precheck(payload, BUYER, "XTR", 1))
        self.assertIsNotNone(await self.access.stars_precheck(payload[:-2] + "zz", BUYER, "XTR", 99))
        self.assertTrue(await self.access.stars_paid(payload, BUYER, "XTR", 99, "c1"))
        self.assertIsNotNone(await self.access.stars_precheck(payload, BUYER, "XTR", 99))   # already paid
        with self.assertRaises(PassError):
            await self.access.demo_pay(BUYER, o["id"])                                       # no demo for Stars

    async def test_demo_owner_only(self):
        o = await self.access.create_order(BUYER, self.month, "sbp")
        with self.assertRaises(PassError):
            await self.access.demo_pay(OTHER, o["id"])


class JoinFlowTest(Base):
    async def test_request_without_access_gets_storefront_then_approved_after_payment(self):
        user = SimpleNamespace(id=BUYER, username="b", first_name="B")
        await self.access.on_join_request(CHAT, user)
        self.assertNotIn(("approve", CHAT, BUYER), self.bot.calls)
        self.assertIn("платный", self.bot.sent_to(BUYER)[-1])
        await self.buy(self.month)
        self.assertIn(("approve", CHAT, BUYER), self.bot.calls)
        self.assertIn("Оплата прошла", self.bot.sent_to(BUYER)[-1])
        self.assertIn("Продажа", self.bot.sent_to(OWNER)[-1])

    async def test_request_with_access_is_approved_immediately(self):
        await self.buy(self.forever)
        self.bot.calls.clear()
        await self.access.on_join_request(CHAT, SimpleNamespace(id=BUYER, username="b", first_name="B"))
        self.assertEqual(self.bot.calls, [("approve", CHAT, BUYER)])

    async def test_paid_without_request_gets_link(self):
        await self.buy(self.month)
        self.assertNotIn(("approve", CHAT, BUYER), self.bot.calls)
        self.assertIn("подай заявку", self.bot.sent_to(BUYER)[-1])

    async def test_inactive_group_ignores_requests(self):
        await self.db.set_group(CHAT, active=0)
        await self.access.on_join_request(CHAT, SimpleNamespace(id=BUYER, username="b", first_name="B"))
        self.assertEqual(self.bot.calls[-1][0], "link")      # nothing new after setUp
        with self.assertRaises(PassError):
            await self.access.create_order(BUYER, self.month, "stars")


class ExpiryTest(Base):
    async def expire(self, uid):
        await self.db._exec("UPDATE members SET expires_at = ? WHERE user_id = ?", (now() - 5, uid))

    async def test_only_expired_timed_paid_members_are_removed(self):
        await self.buy(self.month, BUYER)
        await self.buy(self.forever, OTHER)
        await self.expire(BUYER)
        await self.db._exec("UPDATE members SET expires_at = ? WHERE user_id = ?", (now() - 5, OTHER))  # lifetime row
        self.assertEqual(await self.access.remove_expired(), 1)
        self.assertEqual(self.bot.kicked(), [BUYER])
        self.assertIn(("unban", CHAT, BUYER, True), self.bot.calls)     # soft kick, no permanent ban
        self.assertEqual((await self.db.member(CHAT, BUYER))["status"], "expired")
        self.assertTrue(self.db.has_access(await self.db.member(CHAT, OTHER)))
        self.assertIn("закончился", self.bot.sent_to(BUYER)[-1])
        self.assertEqual(await self.access.remove_expired(), 0)        # idempotent

    async def test_admins_are_never_kicked(self):
        await self.db.grant(CHAT, ADMIN2, 1)
        await self.expire(ADMIN2)
        await self.access.remove_expired()
        self.assertEqual(self.bot.kicked(), [])
        self.assertFalse(any("закончился" in t for t in self.bot.sent_to(ADMIN2)))

    async def test_renewed_in_between_is_not_kicked(self):
        await self.buy(self.month)
        await self.expire(BUYER)
        due = await self.db.due_for_removal(10)
        await self.buy(self.month)                                    # pays right before the job runs
        self.assertFalse(await self.db.mark_expired(due[0]["chat_id"], due[0]["user_id"]))
        await self.access.remove_expired()
        self.assertEqual(self.bot.kicked(), [])

    async def test_reminders_once_and_not_for_short_access(self):
        await self.buy(self.month)
        # bought 28 days ago, 2 days left
        await self.db._exec("UPDATE members SET expires_at = ?, updated_at = ? WHERE user_id = ?",
                            (now() + 2 * 86400, now() - 28 * 86400, BUYER))
        await self.access.reminders()
        await self.access.reminders()
        self.assertEqual(sum("через 3 дня" in t for t in self.bot.sent_to(BUYER)), 1)
        await self.access.grant(OWNER, CHAT, OTHER, 3)                # a 3-day grant: no instant "3 days left"
        await self.access.reminders()
        self.assertFalse(any("закончится" in t for t in self.bot.sent_to(OTHER)))


class OwnerTest(Base):
    async def test_grant_requires_ownership(self):
        with self.assertRaises(PassError):
            await self.access.grant(OTHER, CHAT, BUYER, 30)
        self.assertIsNone(await self.db.owned_group(OTHER, CHAT))
        await self.access.grant(OWNER, CHAT, BUYER, 0)
        self.assertEqual((await self.db.member(CHAT, BUYER))["lifetime"], 1)

    async def test_connection_by_non_admin_is_ignored(self):
        upd = SimpleNamespace(chat=SimpleNamespace(id=-777, title="Чужая", type="supergroup"),
                              new_chat_member=SimpleNamespace(status="administrator", can_invite_users=True,
                                                              can_restrict_members=True),
                              from_user=SimpleNamespace(id=OTHER, username="o", first_name="O"))
        await group_h.bot_status(upd, self.db, self.access)
        self.assertIsNone(await self.db.get_group(-777))
        upd.from_user = SimpleNamespace(id=OWNER, username="w", first_name="W")
        await group_h.bot_status(upd, self.db, self.access)
        g = await self.db.get_group(-777)
        self.assertEqual((g["owner_id"], g["can_invite"], bool(g["invite_link"])), (OWNER, 1, True))
        self.assertIn("подключена", self.bot.sent_to(OWNER)[-1])

    async def test_demotion_stops_sales(self):
        upd = SimpleNamespace(chat=SimpleNamespace(id=CHAT, title="Клуб", type="supergroup"),
                              new_chat_member=SimpleNamespace(status="member"),
                              from_user=SimpleNamespace(id=OWNER, username="w", first_name="W"))
        await group_h.bot_status(upd, self.db, self.access)
        self.assertEqual((await self.db.get_group(CHAT))["active"], 0)
        self.assertIn("убрали", self.bot.sent_to(OWNER)[-1])

    async def test_new_link_revokes_old(self):
        old = (await self.db.get_group(CHAT))["invite_link"]
        new = await self.access.ensure_link(CHAT, fresh=True)
        self.assertNotEqual(old, new)
        self.assertIn(("revoke", CHAT, old), self.bot.calls)

    async def test_migration_moves_everything(self):
        await self.buy(self.month)
        await self.db.migrate_chat(CHAT, -100999)
        self.assertIsNone(await self.db.get_group(CHAT))
        self.assertEqual(len(await self.db.plans(-100999)), 2)
        self.assertTrue(self.db.has_access(await self.db.member(-100999, BUYER)))

    async def test_new_plan_wizard(self):
        """Forever plan through the real handlers: type → stars → rub → title."""
        storage = MemoryStorage()
        state = FSMContext(storage, StorageKey(bot_id=1, chat_id=OWNER, user_id=OWNER))
        answers: list[str] = []

        def msg(text=""):
            async def answer(t, **kw):
                answers.append(t)
            async def edit_text(t, **kw):
                answers.append(t)
            return SimpleNamespace(text=text, from_user=SimpleNamespace(id=OWNER), answer=answer, edit_text=edit_text)

        def cb(data):
            async def ack(*a, **k):
                pass
            return SimpleNamespace(data=data, from_user=SimpleNamespace(id=OWNER), message=msg(), answer=ack)

        await owner_h.new_plan(cb(f"pn:{CHAT}"), self.db, state)
        await owner_h.new_plan_type(cb("nt:0"), state)
        await owner_h.new_plan_stars(msg("abc"), state)                   # bad input is rejected
        self.assertIn("целое число", answers[-1])
        await owner_h.new_plan_stars(msg("500"), state)
        await owner_h.new_plan_rub(msg("750"), state)
        await owner_h.new_plan_default_title(cb("nn"), self.db, self.cfg, state)
        plans = await self.db.plans(CHAT)
        p = [x for x in plans if x["stars"] == 500][0]
        self.assertEqual((p["title"], p["days"], p["rub"]), ("Навсегда", 0, 750))
        self.assertIn("Тариф добавлен", answers[-1])

    async def test_wizard_rejects_foreign_group(self):
        storage = MemoryStorage()
        state = FSMContext(storage, StorageKey(bot_id=1, chat_id=OTHER, user_id=OTHER))
        acked = []

        async def ack(*a, **k):
            acked.append(a)
        fake = SimpleNamespace(data=f"pn:{CHAT}", from_user=SimpleNamespace(id=OTHER), message=None, answer=ack)
        await owner_h.new_plan(fake, self.db, state)
        self.assertEqual(await state.get_data(), {})


if __name__ == "__main__":
    unittest.main()
