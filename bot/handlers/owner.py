"""Owner panel in private chat: groups, plans (forever / timed), members, manual grants, description."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import MAX_DAYS, Database, PassError
from bot.services.access import Access

router = Router(name="owner")
router.message.filter(F.chat.type == "private")


class NewPlan(StatesGroup):
    days = State()
    stars = State()
    rub = State()
    title = State()


class EditPrice(StatesGroup):
    stars = State()
    rub = State()


class Grant(StatesGroup):
    user = State()
    days = State()


class About(StatesGroup):
    text = State()


async def _group(cb_or_msg, db: Database, chat_id: int):
    """The group, only if the caller owns it."""
    return await db.owned_group(cb_or_msg.from_user.id, chat_id)


async def _num(message: Message, lo: int, hi: int) -> int | None:
    try:
        n = int((message.text or "").strip().replace(" ", ""))
    except ValueError:
        n = None
    if n is None or not lo <= n <= hi:
        await message.answer(texts.BAD_NUMBER + f" ({lo}–{hi})", reply_markup=kb.cancel())
        return None
    return n


async def show_group(target: Message, db: Database, access: Access, chat_id: int, edit: bool = True) -> None:
    g = await db.get_group(chat_id)
    link = await access.ensure_link(chat_id) if g["active"] else g["invite_link"]
    text = texts.group_card(g, await db.stats(chat_id), await db.plans(chat_id), link)
    markup = kb.group(chat_id, await access.username())
    if edit:
        await target.edit_text(text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


# ---- navigation ------------------------------------------------------------------------------------
@router.message(Command("admin", "panel"))
async def panel(message: Message, db: Database, access: Access) -> None:
    groups = await db.groups_of(message.from_user.id)
    await message.answer(texts.owner_home(groups), reply_markup=kb.owner_home(groups, await access.username()))


@router.callback_query(F.data == "home")
async def home(cb: CallbackQuery, db: Database, access: Access, state: FSMContext) -> None:
    await state.clear()
    groups = await db.groups_of(cb.from_user.id)
    await cb.message.edit_text(texts.owner_home(groups), reply_markup=kb.owner_home(groups, await access.username()))
    await cb.answer()


@router.callback_query(F.data == "cancel")
async def cancel(cb: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    await cb.message.edit_text("Отменено.", reply_markup=kb.back(data["chat_id"]) if data.get("chat_id") else None)
    await cb.answer()


@router.callback_query(F.data.startswith("g:"))
async def group_card(cb: CallbackQuery, db: Database, access: Access, state: FSMContext) -> None:
    await state.clear()
    chat_id = int(cb.data[2:])
    if not await _group(cb, db, chat_id):
        await cb.answer("Это не твоя группа", show_alert=True)
        return
    await show_group(cb.message, db, access, chat_id)
    await cb.answer()


@router.callback_query(F.data.startswith("gr:"))
async def recheck_rights(cb: CallbackQuery, db: Database, access: Access) -> None:
    chat_id = int(cb.data[3:])
    if not await _group(cb, db, chat_id):
        return
    me = await access.bot.get_me()
    try:
        m = await access.bot.get_chat_member(chat_id, me.id)
        ok = m.status == "administrator"
        await db.set_group(chat_id, active=int(ok), can_invite=int(bool(getattr(m, "can_invite_users", False))),
                           can_restrict=int(bool(getattr(m, "can_restrict_members", False))))
    except Exception:
        await db.set_group(chat_id, active=0)
    await show_group(cb.message, db, access, chat_id)
    await cb.answer("Права обновлены")


@router.callback_query(F.data.startswith("gl:"))
async def new_link(cb: CallbackQuery, db: Database, access: Access) -> None:
    chat_id = int(cb.data[3:])
    if not await _group(cb, db, chat_id):
        return
    link = await access.ensure_link(chat_id, fresh=True)
    await show_group(cb.message, db, access, chat_id)
    await cb.answer("Старая ссылка отключена, создана новая" if link else "Не получилось: проверь права бота",
                    show_alert=not link)


# ---- plans --------------------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("gp:"))
async def plans_menu(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    await state.clear()
    chat_id = int(cb.data[3:])
    g = await _group(cb, db, chat_id)
    if not g:
        await cb.answer("Это не твоя группа", show_alert=True)
        return
    rows = await db.plans(chat_id)
    await cb.message.edit_text(texts.plans_menu(g, rows), reply_markup=kb.plans_menu(chat_id, rows))
    await cb.answer()


@router.callback_query(F.data.startswith("pn:"))
async def new_plan(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    chat_id = int(cb.data[3:])
    if not await _group(cb, db, chat_id):
        return
    await state.set_data({"chat_id": chat_id})
    await cb.message.edit_text(texts.ASK_TYPE, reply_markup=kb.plan_type())
    await cb.answer()


@router.callback_query(F.data.startswith("nt:"))
async def new_plan_type(cb: CallbackQuery, state: FSMContext) -> None:
    if "chat_id" not in await state.get_data():
        return await cb.answer()
    if cb.data == "nt:0":
        await state.update_data(days=0)
        await state.set_state(NewPlan.stars)
        await cb.message.edit_text(texts.ASK_STARS, reply_markup=kb.cancel())
    else:
        await cb.message.edit_text(texts.ASK_DAYS, reply_markup=kb.plan_days())
    await cb.answer()


@router.callback_query(F.data.startswith("nd:"))
async def new_plan_days(cb: CallbackQuery, state: FSMContext) -> None:
    if "chat_id" not in await state.get_data():
        return await cb.answer()
    if cb.data == "nd:c":
        await state.set_state(NewPlan.days)
        await cb.message.edit_text(texts.ASK_CUSTOM_DAYS, reply_markup=kb.cancel())
    else:
        await state.update_data(days=int(cb.data[3:]))
        await state.set_state(NewPlan.stars)
        await cb.message.edit_text(texts.ASK_STARS, reply_markup=kb.cancel())
    await cb.answer()


@router.message(NewPlan.days)
async def new_plan_custom_days(message: Message, state: FSMContext) -> None:
    n = await _num(message, 1, MAX_DAYS)
    if n is not None:
        await state.update_data(days=n)
        await state.set_state(NewPlan.stars)
        await message.answer(texts.ASK_STARS, reply_markup=kb.cancel())


@router.message(NewPlan.stars)
async def new_plan_stars(message: Message, state: FSMContext) -> None:
    n = await _num(message, 1, 100_000)
    if n is not None:
        await state.update_data(stars=n)
        await state.set_state(NewPlan.rub)
        await message.answer(texts.ASK_RUB, reply_markup=kb.skip_rub())


async def _ask_title(target: Message, state: FSMContext) -> None:
    days = (await state.get_data())["days"]
    await state.set_state(NewPlan.title)
    await target.answer(texts.ask_title(days), reply_markup=kb.keep_title(texts.default_title(days)))


@router.message(NewPlan.rub)
async def new_plan_rub(message: Message, state: FSMContext) -> None:
    n = await _num(message, 0, 1_000_000)
    if n is not None:
        await state.update_data(rub=n)
        await _ask_title(message, state)


@router.callback_query(F.data == "nr:0", NewPlan.rub)
async def new_plan_no_rub(cb: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(rub=0)
    await _ask_title(cb.message, state)
    await cb.answer()


async def _save_plan(target: Message, user_id: int, title: str | None, db: Database, cfg: Config,
                     state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    if not await db.owned_group(user_id, data["chat_id"]):
        return
    try:
        pid = await db.add_plan(data["chat_id"], title or texts.default_title(data["days"]), data["days"],
                                data["stars"], data.get("rub", 0), cfg.max_plans)
    except PassError as e:
        await target.answer(str(e), reply_markup=kb.back(data["chat_id"]))
        return
    plan = await db.get_plan(pid)
    rows = await db.plans(data["chat_id"])
    await target.answer(texts.plan_saved(plan), reply_markup=kb.plans_menu(data["chat_id"], rows))


@router.message(NewPlan.title)
async def new_plan_title(message: Message, db: Database, cfg: Config, state: FSMContext) -> None:
    await _save_plan(message, message.from_user.id, (message.text or "").strip()[:32], db, cfg, state)


@router.callback_query(F.data == "nn", NewPlan.title)
async def new_plan_default_title(cb: CallbackQuery, db: Database, cfg: Config, state: FSMContext) -> None:
    await _save_plan(cb.message, cb.from_user.id, None, db, cfg, state)
    await cb.answer()


@router.callback_query(F.data.startswith("pl:"))
async def plan_view(cb: CallbackQuery, db: Database) -> None:
    plan = await db.get_plan(int(cb.data[3:]))
    if not plan or not await _group(cb, db, plan["chat_id"]):
        await cb.answer("Тариф не найден", show_alert=True)
        return
    await cb.message.edit_text(f"⭐ <b>{texts.plan_line(plan)}</b>", reply_markup=kb.plan_edit(plan))
    await cb.answer()


@router.callback_query(F.data.startswith("pdq:"))
async def plan_delete_ask(cb: CallbackQuery, db: Database) -> None:
    plan = await db.get_plan(int(cb.data[4:]))
    if not plan or not await _group(cb, db, plan["chat_id"]):
        return await cb.answer()
    await cb.message.edit_text(f"Удалить тариф «{texts.h(plan['title'])}»? Купившие сохранят доступ до конца срока.",
                               reply_markup=kb.confirm_delete(plan["id"], plan["chat_id"]))
    await cb.answer()


@router.callback_query(F.data.startswith("pd:"))
async def plan_delete(cb: CallbackQuery, db: Database) -> None:
    plan = await db.get_plan(int(cb.data[3:]))
    if not plan or not (g := await _group(cb, db, plan["chat_id"])):
        return await cb.answer()
    await db.delete_plan(plan["id"])
    rows = await db.plans(plan["chat_id"])
    await cb.message.edit_text(texts.plans_menu(g, rows), reply_markup=kb.plans_menu(plan["chat_id"], rows))
    await cb.answer("Тариф удалён")


@router.callback_query(F.data.startswith("pe:"))
async def plan_price(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    plan = await db.get_plan(int(cb.data[3:]))
    if not plan or not await _group(cb, db, plan["chat_id"]):
        return await cb.answer()
    await state.set_data({"plan_id": plan["id"], "chat_id": plan["chat_id"]})
    await state.set_state(EditPrice.stars)
    await cb.message.edit_text(texts.ASK_STARS, reply_markup=kb.cancel())
    await cb.answer()


@router.message(EditPrice.stars)
async def plan_price_stars(message: Message, state: FSMContext) -> None:
    n = await _num(message, 1, 100_000)
    if n is not None:
        await state.update_data(stars=n)
        await state.set_state(EditPrice.rub)
        await message.answer(texts.ASK_RUB, reply_markup=kb.skip_rub())


async def _save_price(target: Message, user_id: int, rub: int, db: Database, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    plan = await db.get_plan(data["plan_id"])
    if not plan or not await db.owned_group(user_id, plan["chat_id"]):
        return
    await db.update_plan_price(plan["id"], data["stars"], rub)
    rows = await db.plans(plan["chat_id"])
    await target.answer(f"✅ Цена обновлена: {texts.plan_line(await db.get_plan(plan['id']))}",
                        reply_markup=kb.plans_menu(plan["chat_id"], rows))


@router.message(EditPrice.rub)
async def plan_price_rub(message: Message, db: Database, state: FSMContext) -> None:
    n = await _num(message, 0, 1_000_000)
    if n is not None:
        await _save_price(message, message.from_user.id, n, db, state)


@router.callback_query(F.data == "nr:0", EditPrice.rub)
async def plan_price_no_rub(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    await _save_price(cb.message, cb.from_user.id, 0, db, state)
    await cb.answer()


# ---- members & grants ------------------------------------------------------------------------------------
@router.callback_query(F.data.startswith("gm:"))
async def members(cb: CallbackQuery, db: Database) -> None:
    chat_id = int(cb.data[3:])
    g = await _group(cb, db, chat_id)
    if not g:
        return await cb.answer()
    await cb.message.edit_text(texts.members_list(g, await db.members_of(chat_id)), reply_markup=kb.back(chat_id))
    await cb.answer()


@router.callback_query(F.data.startswith("gg:"))
async def grant_start(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    chat_id = int(cb.data[3:])
    if not await _group(cb, db, chat_id):
        return await cb.answer()
    await state.set_data({"chat_id": chat_id})
    await state.set_state(Grant.user)
    await cb.message.edit_text(texts.ASK_GRANT, reply_markup=kb.cancel())
    await cb.answer()


@router.message(Grant.user)
async def grant_user(message: Message, state: FSMContext) -> None:
    n = await _num(message, 1, 10 ** 13)
    if n is not None:
        await state.update_data(user_id=n)
        await state.set_state(Grant.days)
        await message.answer(texts.ASK_GRANT_DAYS, reply_markup=kb.cancel())


@router.message(Grant.days)
async def grant_days(message: Message, access: Access, state: FSMContext) -> None:
    n = await _num(message, 0, MAX_DAYS)
    if n is None:
        return
    data = await state.get_data()
    await state.clear()
    try:
        await access.grant(message.from_user.id, data["chat_id"], data["user_id"], n)
    except PassError as e:
        await message.answer(str(e))
        return
    await message.answer(f"✅ Доступ выдан: <code>{data['user_id']}</code> · {texts.period(n)}",
                         reply_markup=kb.back(data["chat_id"]))


# ---- storefront description ----------------------------------------------------------------------------
@router.callback_query(F.data.startswith("ga:"))
async def about_start(cb: CallbackQuery, db: Database, state: FSMContext) -> None:
    chat_id = int(cb.data[3:])
    if not await _group(cb, db, chat_id):
        return await cb.answer()
    await state.set_data({"chat_id": chat_id})
    await state.set_state(About.text)
    await cb.message.edit_text(texts.ASK_ABOUT, reply_markup=kb.cancel())
    await cb.answer()


@router.message(About.text)
async def about_save(message: Message, db: Database, access: Access, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    if not await db.owned_group(message.from_user.id, data["chat_id"]):
        return
    text = (message.text or "").strip()
    await db.set_group(data["chat_id"], about=None if text in ("", "-") else text[:300])
    await show_group(message, db, access, data["chat_id"], edit=False)
