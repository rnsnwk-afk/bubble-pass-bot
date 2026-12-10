from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database, PassError
from bot.services.access import Access

router = Router(name="buyer")
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, db: Database, cfg: Config, access: Access) -> None:
    u = message.from_user
    await db.upsert_user(u.id, u.username, u.first_name)
    arg = command.args or ""
    if arg.startswith("g"):
        try:
            group = await db.get_group(int(arg[1:]))
        except ValueError:
            group = None
        if group and group["active"]:
            plans = await db.plans(group["chat_id"])
            await message.answer(texts.storefront(group, plans), reply_markup=kb.plans(plans))
            return
    groups = await db.groups_of(u.id)
    if groups or u.id in cfg.admin_ids:
        await message.answer(texts.owner_home(groups), reply_markup=kb.owner_home(groups, await access.username()))
        return
    await message.answer(texts.welcome(cfg, u.first_name or "друг"),
                         reply_markup=kb.owner_home([], await access.username()))


@router.message(Command("my"))
async def my(message: Message, db: Database) -> None:
    await message.answer(texts.my(await db.memberships(message.from_user.id)))


@router.callback_query(F.data.startswith("buy:"))
async def buy(cb: CallbackQuery, db: Database, access: Access) -> None:
    plan = await db.get_plan(int(cb.data[4:]))
    group = plan and await db.get_group(plan["chat_id"])
    if not plan or not group or not group["active"]:
        await cb.answer("Тариф больше недоступен", show_alert=True)
        return
    await db.upsert_user(cb.from_user.id, cb.from_user.username, cb.from_user.first_name)
    await cb.message.answer(texts.choose_method(group, plan), reply_markup=kb.methods(plan["id"], access.methods(plan)))
    await cb.answer()


@router.callback_query(F.data.startswith("pay:"))
async def pay(cb: CallbackQuery, cfg: Config, access: Access) -> None:
    _, plan_id, method = cb.data.split(":")
    try:
        o = await access.create_order(cb.from_user.id, int(plan_id), method)
    except PassError as e:
        await cb.answer(str(e), show_alert=True)
        return
    await cb.answer()
    if method == "stars":
        await cb.message.answer_invoice(provider_token="", **o["invoice"])
        return
    text = texts.pay_link(o) + (f"\n\n{texts.DEMO_NOTE}" if o.get("demo") else "")
    await cb.message.answer(text, reply_markup=kb.pay(o.get("url"), o["id"], bool(o.get("demo"))))


@router.callback_query(F.data.startswith("check:"))
async def check(cb: CallbackQuery, db: Database, access: Access) -> None:
    o = await db.get_order(int(cb.data[6:]))
    if not o or o["user_id"] != cb.from_user.id:
        await cb.answer("Счёт не найден", show_alert=True)
        return
    if o["applied"] or await access.check_payment(o):
        await cb.answer("Оплата получена")
        await cb.message.edit_reply_markup(reply_markup=None)
    else:
        await cb.answer("Оплата пока не пришла. Если уже оплатил, подожди минуту", show_alert=True)


@router.callback_query(F.data.startswith("demo:"))
async def demo(cb: CallbackQuery, access: Access) -> None:
    try:
        await access.demo_pay(cb.from_user.id, int(cb.data[5:]))
    except PassError as e:
        await cb.answer(str(e), show_alert=True)
        return
    await cb.answer("Оплачено (демо)")
    await cb.message.edit_reply_markup(reply_markup=None)


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery, access: Access) -> None:
    err = await access.stars_precheck(q.invoice_payload, q.from_user.id, q.currency, q.total_amount)
    await q.answer(ok=err is None, error_message=err)


@router.message(F.successful_payment)
async def paid(message: Message, access: Access) -> None:
    p = message.successful_payment
    await access.stars_paid(p.invoice_payload, message.from_user.id, p.currency, p.total_amount,
                            p.telegram_payment_charge_id)


@router.message(Command("paysupport"))
async def paysupport(message: Message, cfg: Config) -> None:
    who = f"@{cfg.support_username}" if cfg.support_username else "владельцу группы"
    await message.answer(f"По вопросам оплаты и возвратов напиши {who} и укажи номер счёта.")
