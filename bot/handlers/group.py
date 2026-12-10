"""Events from groups: the bot being promoted/demoted, join requests, supergroup migration."""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import ChatJoinRequest, ChatMemberUpdated, Message

from bot import keyboards as kb
from bot import texts
from bot.db import Database
from bot.services.access import ADMIN_STATUSES, Access
from bot.services.tg import tg_call

log = logging.getLogger(__name__)
router = Router(name="group")


@router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def bot_status(upd: ChatMemberUpdated, db: Database, access: Access) -> None:
    chat, new = upd.chat, upd.new_chat_member
    group = await db.get_group(chat.id)
    if new.status == "administrator":
        adder = upd.from_user
        # only a real admin of this group may connect it (and becomes its owner in the panel)
        if not group and not await access.is_chat_admin(chat.id, adder.id):
            log.info("ignored promotion in %s by non-admin %s", chat.id, adder.id)
            return
        await db.upsert_user(adder.id, adder.username, adder.first_name)
        is_new = await db.upsert_group(chat.id, adder.id, chat.title or "Группа",
                                       bool(getattr(new, "can_invite_users", False)),
                                       bool(getattr(new, "can_restrict_members", False)))
        await access.ensure_link(chat.id)
        if is_new:
            g = await db.get_group(chat.id)
            await tg_call(lambda: access.bot.send_message(
                g["owner_id"], texts.group_connected(g["title"]),
                reply_markup=kb.markup([kb.btn("Настроить тарифы", "⭐", style=kb.SUCCESS, callback_data=f"gp:{chat.id}")])),
                "connected notice")
    elif group and group["active"]:
        # demoted / removed: stop selling, tell the owner
        await db.set_group(chat.id, active=0)
        await tg_call(lambda: access.bot.send_message(group["owner_id"], texts.group_lost(group["title"])), "lost notice")


@router.chat_join_request()
async def join_request(req: ChatJoinRequest, access: Access) -> None:
    await access.on_join_request(req.chat.id, req.from_user)


@router.message(F.migrate_to_chat_id)
async def migrated(message: Message, db: Database) -> None:
    await db.migrate_chat(message.chat.id, message.migrate_to_chat_id)
    log.info("group %s migrated to %s", message.chat.id, message.migrate_to_chat_id)


