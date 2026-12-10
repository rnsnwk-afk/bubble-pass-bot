"""Paid access logic shared by all handlers: orders, payments, granting, join requests, expiry."""
from __future__ import annotations

import asyncio
import hmac
import logging
from decimal import Decimal
from typing import Any

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import LabeledPrice

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database, PassError, now
from bot.services.cryptobot import CryptoBot, CryptoBotError
from bot.services.platega import Platega, PlategaError
from bot.services.tg import tg_call

log = logging.getLogger(__name__)
ADMIN_STATUSES = ("creator", "administrator")


class Access:
    def __init__(self, bot: Any, db: Database, cfg: Config, platega: Platega | None = None,
                 crypto: CryptoBot | None = None) -> None:
        self.bot, self.db, self.cfg = bot, db, cfg
        self.platega, self.crypto = platega, crypto
        self._locks: dict[int, asyncio.Lock] = {}
        self._me: str | None = None

    async def username(self) -> str:
        if not self._me:
            self._me = (await self.bot.get_me()).username
        return self._me

    def methods(self, plan) -> list[str]:
        out = ["stars"]
        if plan["rub"] and (self.platega or self.cfg.demo_payments):
            out.append("sbp")
        if plan["rub"] and (self.crypto or self.cfg.demo_payments):
            out.append("crypto")
        return out

    # ---- orders ---------------------------------------------------------------------------
    async def create_order(self, user_id: int, plan_id: int, method: str) -> dict:
        async with self._locks.setdefault(user_id, asyncio.Lock()):
            plan = await self.db.get_plan(plan_id)
            group = plan and await self.db.get_group(plan["chat_id"])
            if not plan or not group or not group["active"]:
                raise PassError("Тариф больше недоступен")
            if method not in self.methods(plan):
                raise PassError("Этот способ оплаты недоступен")
            amount = plan["stars"] if method == "stars" else plan["rub"]
            o = await self.db.create_order(plan["chat_id"], user_id, plan, method, amount)
            ref = f"o:{o['id']}:{o['token']}"
            title = f"{group['title']} · {plan['title']}"
            try:
                if method == "stars":
                    o["url"] = None
                    o["invoice"] = {"title": title[:32], "description": texts.invoice_desc(group, plan)[:255],
                                    "payload": ref, "currency": "XTR",
                                    "prices": [LabeledPrice(label=plan["title"][:32], amount=amount)]}
                elif self.cfg.demo_payments and not (self.platega if method == "sbp" else self.crypto):
                    o["url"] = None
                    o["demo"] = True
                elif method == "sbp":
                    pay = await self.platega.create_sbp(amount_rub=amount, description=title, order_ref=ref,
                                                        user_id=user_id, username=None,
                                                        return_url=f"https://t.me/{await self.username()}")
                    await self.db.set_payment(o["id"], pay.id, pay.url)
                    o["url"] = pay.url
                else:
                    inv = await self.crypto.create_invoice(amount, title, ref, self.cfg.order_ttl_min * 60)
                    await self.db.set_payment(o["id"], str(inv.id), inv.url)
                    o["url"] = inv.url
            except (PlategaError, CryptoBotError) as e:
                log.error("invoice for order %s: %s", o["id"], e)
                raise PassError("Платёжный сервис не ответил. Попробуй другой способ или позже") from e
            return o

    async def _order_from_payload(self, payload: str):
        try:
            _, oid, token = payload.split(":")
            o = await self.db.get_order(int(oid))
        except (ValueError, TypeError):
            return None
        return o if o and hmac.compare_digest(o["token"], token) else None

    async def stars_precheck(self, payload: str, user_id: int, currency: str, total: int) -> str | None:
        o = await self._order_from_payload(payload)
        if not o or o["user_id"] != user_id or o["method"] != "stars":
            return "Счёт не найден. Выбери тариф заново."
        if o["applied"]:
            return "Этот счёт уже оплачен."
        if currency != "XTR" or total != o["amount"]:
            return "Сумма не совпадает. Выбери тариф заново."
        return None

    async def stars_paid(self, payload: str, user_id: int, currency: str, total: int, charge_id: str) -> bool:
        o = await self._order_from_payload(payload)
        if not o or o["user_id"] != user_id or currency != "XTR" or total != o["amount"]:
            for aid in self.cfg.admin_ids:
                await tg_call(lambda aid=aid: self.bot.send_message(aid, texts.unmatched(user_id, total, charge_id)),
                              "alert")
            return False
        return await self.apply(o["id"], charge_id)

    async def demo_pay(self, user_id: int, oid: int) -> bool:
        o = await self.db.get_order(oid)
        if not self.cfg.demo_payments or not o or o["user_id"] != user_id or o["method"] == "stars":
            raise PassError("Демо-оплата недоступна")
        return await self.apply(oid, f"demo-{oid}")

    async def check_payment(self, o) -> bool:
        """Asks the payment provider about an SBP/crypto order. True if it got applied now."""
        ref = f"o:{o['id']}:{o['token']}"
        try:
            if o["method"] == "sbp" and self.platega and o["external_id"]:
                st = await self.platega.status(o["external_id"])
                ok = st["status"] == "CONFIRMED" and st.get("amount") is not None \
                    and abs(float(st["amount"]) - o["amount"]) < 0.01
            elif o["method"] == "crypto" and self.crypto and o["external_id"]:
                inv = await self.crypto.get_invoice(int(o["external_id"]))
                ok = bool(inv and inv.status == "paid" and inv.payload == ref and Decimal(inv.amount) == o["amount"])
            else:
                return False
        except (PlategaError, CryptoBotError) as e:
            log.warning("status of order %s: %s", o["id"], e)
            return False
        return ok and await self.apply(o["id"], f"{o['method']}:{o['external_id']}")

    # ---- granting ----------------------------------------------------------------------------
    async def apply(self, oid: int, charge_id: str) -> bool:
        if not await self.db.pay_and_apply(oid, charge_id):
            return False
        o = await self.db.get_order(oid)
        group = await self.db.get_group(o["chat_id"])
        await self.after_grant(o["chat_id"], o["user_id"], paid=o)
        buyer = await self.db.get_user(o["user_id"])
        for aid in {group["owner_id"], *self.cfg.admin_ids}:
            await tg_call(lambda aid=aid: self.bot.send_message(aid, texts.sale(o, group, buyer)), "sale alert")
        return True

    async def grant(self, owner_id: int, chat_id: int, user_id: int, days: int) -> None:
        if not await self.db.owned_group(owner_id, chat_id):
            raise PassError("Группа не найдена")
        await self.db.grant(chat_id, user_id, days)
        await self.after_grant(chat_id, user_id)

    async def after_grant(self, chat_id: int, user_id: int, paid=None) -> None:
        """Let the user in: approve a pending join request, or send the request link."""
        group = await self.db.get_group(chat_id)
        m = await self.db.member(chat_id, user_id)
        approved = False
        if await self.db.pop_request(chat_id, user_id):
            approved = await tg_call(lambda: self.bot.approve_chat_join_request(chat_id, user_id), "approve") is not None
        await tg_call(lambda: self.bot.send_message(
            user_id, texts.granted(group, m, paid, approved),
            reply_markup=None if approved else kb.join(group["invite_link"])), "grant notice")

    # ---- join requests --------------------------------------------------------------------------
    async def on_join_request(self, chat_id: int, user) -> None:
        group = await self.db.get_group(chat_id)
        if not group or not group["active"]:
            return
        await self.db.upsert_user(user.id, user.username, user.first_name)
        if self.db.has_access(await self.db.member(chat_id, user.id)):
            await tg_call(lambda: self.bot.approve_chat_join_request(chat_id, user.id), "approve paid")
            return
        await self.db.add_request(chat_id, user.id)
        # Telegram allows a bot to message a user who has just sent a join request.
        plans = await self.db.plans(chat_id)
        await tg_call(lambda: self.bot.send_message(user.id, texts.storefront(group, plans),
                                                    reply_markup=kb.plans(plans)), "storefront dm")

    # ---- groups ---------------------------------------------------------------------------------
    async def ensure_link(self, chat_id: int, fresh: bool = False) -> str | None:
        """One link per group that needs approval: sharing it is harmless, only payers get in."""
        group = await self.db.get_group(chat_id)
        if group["invite_link"] and not fresh:
            return group["invite_link"]
        try:
            if fresh and group["invite_link"]:
                await tg_call(lambda: self.bot.revoke_chat_invite_link(chat_id, group["invite_link"]), "revoke link")
            link = await self.bot.create_chat_invite_link(chat_id, name="Bubble Pass", creates_join_request=True)
        except (TelegramBadRequest, TelegramForbiddenError) as e:
            log.warning("invite link for %s: %s", chat_id, e)
            return None
        await self.db.set_group(chat_id, invite_link=link.invite_link)
        return link.invite_link

    async def is_chat_admin(self, chat_id: int, user_id: int) -> bool:
        m = await tg_call(lambda: self.bot.get_chat_member(chat_id, user_id), "get member")
        return bool(m) and m.status in ADMIN_STATUSES

    # ---- expiry ----------------------------------------------------------------------------------
    async def remove_expired(self) -> int:
        removed = 0
        for m in await self.db.due_for_removal(self.cfg.kicks_per_tick):
            chat_id, user_id = m["chat_id"], m["user_id"]
            group = await self.db.get_group(chat_id)
            if not await self.db.mark_expired(chat_id, user_id):
                continue                                  # renewed in the meantime
            kicked = False
            if group and group["active"] and not await self.is_chat_admin(chat_id, user_id):
                # ban + unban = remove without a permanent ban, so the user can pay and come back
                ok = await tg_call(lambda: self.bot.ban_chat_member(chat_id, user_id, until_date=now() + 60), "kick")
                if ok:
                    await tg_call(lambda: self.bot.unban_chat_member(chat_id, user_id, only_if_banned=True), "unban")
                    removed += 1
                    kicked = True
            if group and kicked:                         # admins aren't removed, so don't tell them they were
                plans = await self.db.plans(chat_id)
                await tg_call(lambda: self.bot.send_message(user_id, texts.expired(group),
                                                            reply_markup=kb.plans(plans)), "expired notice")
            await asyncio.sleep(0.3)                     # gentle with flood limits
        return removed

    async def reminders(self) -> None:
        for m in await self.db.expiring():
            left = m["expires_at"] - now()
            tag = "1" if left <= 86400 else "3"
            # a short access (e.g. 3 days) would otherwise get "3 days left" right after paying
            period = m["expires_at"] - m["updated_at"]
            if period <= (86400 if tag == "1" else 3 * 86400) + 60:
                continue
            if await self.db.add_notified(m["chat_id"], m["user_id"], tag):
                plans = await self.db.plans(m["chat_id"])
                await tg_call(lambda m=m, tag=tag, plans=plans: self.bot.send_message(
                    m["user_id"], texts.expiring(m, tag), reply_markup=kb.plans(plans)), "reminder")

    async def tick(self) -> None:
        await self.db.expire_orders(self.cfg.order_ttl_min)
        for o in await self.db.to_check():
            await self.check_payment(o)
        await self.reminders()
        await self.remove_expired()

    async def run_jobs(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("jobs tick failed")
            await asyncio.sleep(30)
