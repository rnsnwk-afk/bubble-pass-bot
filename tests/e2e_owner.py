"""Careful live e2e from ONE real account (the owner): ~15 actions with pauses, no other people involved.

    API_ID=... API_HASH=... ADMIN_SESSION=... BOT_USERNAME=... python -m tests.e2e_owner

Creates a private test supergroup, makes the bot admin, builds two plans through the owner panel,
buys one with the demo payment via the storefront and checks the owner/admin is never removed.
Joining by a second account is NOT done here on purpose (Telegram anti-spam): it is covered offline.
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
import time

from telethon import TelegramClient
from telethon.tl import functions, types

BOT = os.environ["BOT_USERNAME"]
DB = os.path.join(os.path.dirname(__file__), "..", "pass.db")
PAUSE = 3.0
results: list[bool] = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, extra)


async def last_from_bot(c, bot, after, want=lambda m: True, timeout=20):
    for _ in range(int(timeout * 2)):
        for m in await c.get_messages(bot, limit=8):
            if m.id > after and not m.out and want(m):
                return m
        await asyncio.sleep(0.5)
    return None


async def edited(c, bot, msg_id, want, timeout=15):
    for _ in range(int(timeout * 2)):
        m = await c.get_messages(bot, ids=msg_id)
        if m and want(m):
            return m
        await asyncio.sleep(0.5)
    return None


def btn_data(m, startswith: str) -> bytes | None:
    for row in (m.buttons or []):
        for b in row:
            d = getattr(b, "data", None)
            if d and d.decode().startswith(startswith):
                return d
    return None


async def main() -> None:
    c = TelegramClient(os.environ["ADMIN_SESSION"], int(os.environ["API_ID"]), os.environ["API_HASH"])
    await c.start()
    bot = await c.get_entity(BOT)
    me = await c.get_me()

    s = await c.send_message(bot, "/start")
    m = await last_from_bot(c, bot, s.id)
    ce = sum(isinstance(x, types.MessageEntityCustomEmoji) for x in (m.entities or [])) if m else 0
    check("/start у владельца открывает панель", m and "Панель владельца" in m.raw_text)
    check("премиум-эмодзи доходят", ce > 0, f"{ce} шт.")
    await asyncio.sleep(PAUSE)

    # 1. private test supergroup + bot as admin (invite + ban rights)
    if os.getenv("GROUP_ID"):        # reuse the existing test group instead of creating another one
        chat = await c.get_entity(int(os.environ["GROUP_ID"]))
        old = os.getenv("OLD_BOT")
        if old:                       # the previous bot leaves the group
            await c.kick_participant(chat, old)
            await asyncio.sleep(PAUSE)
    else:
        res = await c(functions.channels.CreateChannelRequest(title="Bubble Pass · тест", about="Тестовая группа",
                                                              megagroup=True))
        chat = res.chats[0]
    chat_id = int(f"-100{chat.id}")
    await asyncio.sleep(PAUSE)
    last = (await c.get_messages(bot, limit=1))[0].id
    await c(functions.channels.EditAdminRequest(
        channel=chat, user_id=bot, rank="pass",
        admin_rights=types.ChatAdminRights(invite_users=True, ban_users=True, delete_messages=True)))
    m = await last_from_bot(c, bot, last, lambda m: "подключена" in m.raw_text)
    check("бот стал админом → «Группа подключена»", m, chat.title)
    await asyncio.sleep(PAUSE)

    # 2. plan wizard: 7 days, 10 stars, 50 rub, default title
    await m.click(data=btn_data(m, "gp:"))
    menu = await edited(c, bot, m.id, lambda x: "Тарифы" in x.raw_text)
    await asyncio.sleep(1.5)
    await menu.click(data=btn_data(menu, "pn:"))
    await asyncio.sleep(1.5)
    await menu.click(data=b"nt:t")
    await asyncio.sleep(1.5)
    await menu.click(data=b"nd:7")
    await asyncio.sleep(1.5)
    s = await c.send_message(bot, "10")
    await last_from_bot(c, bot, s.id, lambda x: "рублях" in x.raw_text)
    await asyncio.sleep(1.5)
    s = await c.send_message(bot, "50")
    t = await last_from_bot(c, bot, s.id, lambda x: "Название" in x.raw_text)
    await asyncio.sleep(1.5)
    await t.click(data=b"nn")
    saved = await last_from_bot(c, bot, t.id, lambda x: "Тариф добавлен" in x.raw_text)
    check("мастер: тариф «Неделя · 7 дней · 10 ⭐ / 50 ₽»", saved and "Неделя" in saved.raw_text and "50 ₽" in saved.raw_text,
          saved.raw_text.split("\n")[0] if saved else "")
    await asyncio.sleep(PAUSE)

    # 3. second plan: forever, Stars only
    await saved.click(data=btn_data(saved, "pn:"))
    await asyncio.sleep(1.5)
    await saved.click(data=b"nt:0")
    await asyncio.sleep(1.5)
    s = await c.send_message(bot, "50")
    r = await last_from_bot(c, bot, s.id, lambda x: "рублях" in x.raw_text)
    await asyncio.sleep(1.5)
    await r.click(data=b"nr:0")
    t = await last_from_bot(c, bot, r.id, lambda x: "Название" in x.raw_text)
    await asyncio.sleep(1.5)
    await t.click(data=b"nn")
    saved2 = await last_from_bot(c, bot, t.id, lambda x: "Тариф добавлен" in x.raw_text)
    check("мастер: тариф «Навсегда · 50 ⭐» (только Stars)", saved2 and "Навсегда" in saved2.raw_text)
    await asyncio.sleep(PAUSE)

    # 4. storefront → buy weekly with demo SBP
    s = await c.send_message(bot, f"/start g{chat_id}")
    shop = await last_from_bot(c, bot, s.id, lambda x: "платный" in x.raw_text)
    check("витрина показывает оба тарифа", shop and len(shop.buttons or []) == 2)
    await asyncio.sleep(1.5)
    await shop.click(0)
    meth = await last_from_bot(c, bot, shop.id, lambda x: "Как оплатишь" in x.raw_text)
    check("способы оплаты: Stars, СБП, крипта", meth and len(meth.buttons) == 3)
    await asyncio.sleep(1.5)
    await meth.click(data=btn_data(meth, "pay:") and next(b.data for row in meth.buttons for b in row
                                                          if b.data.decode().endswith(":sbp")))
    bill = await last_from_bot(c, bot, meth.id, lambda x: "Счёт" in x.raw_text)
    await asyncio.sleep(1.5)
    await bill.click(data=btn_data(bill, "demo:"))
    ok = await last_from_bot(c, bot, bill.id, lambda x: "Оплата прошла" in x.raw_text)
    check("демо-оплата → «Оплата прошла» + кнопка заявки", ok and ok.buttons, ok.raw_text.split("\n")[2] if ok else "")
    sale = await last_from_bot(c, bot, bill.id, lambda x: "Продажа" in x.raw_text)
    check("владельцу пришло уведомление о продаже", sale)
    await asyncio.sleep(PAUSE)

    # 5. expire it in the DB: the owner is admin of the group, so the bot must NOT remove them
    con = sqlite3.connect(DB)
    con.execute("UPDATE members SET expires_at = ? WHERE chat_id = ? AND user_id = ?", (int(time.time()) - 5, chat_id, me.id))
    con.commit()
    for _ in range(80):
        st = con.execute("SELECT status FROM members WHERE chat_id = ? AND user_id = ?", (chat_id, me.id)).fetchone()[0]
        if st != "active":
            break
        await asyncio.sleep(1)
    part = await c(functions.channels.GetParticipantRequest(channel=chat, participant=me))
    check("срок истёк: запись помечена, но владелец (админ) остался в группе",
          st == "expired" and isinstance(part.participant, types.ChannelParticipantCreator), st)
    con.close()

    print(f"\ntest group: {chat.title} ({chat_id})")
    await c.disconnect()
    print(f"\n{sum(results)}/{len(results)} passed")


asyncio.run(main())
