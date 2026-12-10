from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup as Kb

from bot.ui import DANGER, PRIMARY, SUCCESS, btn, markup

METHOD_BTN = {"stars": ("Telegram Stars", "⭐"), "sbp": ("СБП", "⚡"), "crypto": ("Криптовалюта", "💎")}


# ---- buyer ------------------------------------------------------------------------------------
def plans(rows) -> Kb | None:
    from bot.texts import period
    if not rows:
        return None
    return markup(*[[btn(f"{p['title']} · {period(p['days'])} · {p['stars']} ⭐", "🔑", style=SUCCESS,
                         callback_data=f"buy:{p['id']}")] for p in rows])


def methods(plan_id: int, methods_: list[str]) -> Kb:
    rows = [[btn(METHOD_BTN[m][0], METHOD_BTN[m][1], callback_data=f"pay:{plan_id}:{m}")] for m in methods_]
    return markup(*rows)


def pay(url: str | None, oid: int, demo: bool) -> Kb:
    rows = []
    if url:
        rows.append([btn("Оплатить", "💸", style=SUCCESS, url=url)])
    if demo:
        rows.append([btn("Оплатить (демо)", "🧪", style=SUCCESS, callback_data=f"demo:{oid}")])
    rows.append([btn("Проверить оплату", "🔄", callback_data=f"check:{oid}")])
    return markup(*rows)


def join(link: str | None) -> Kb | None:
    return markup([btn("Подать заявку в группу", "🚀", style=SUCCESS, url=link)]) if link else None


# ---- owner ----------------------------------------------------------------------------------------
def owner_home(groups, bot_username: str) -> Kb:
    rows = [[btn(g["title"][:40], "👥", callback_data=f"g:{g['chat_id']}")] for g in groups]
    rows.append([btn("Добавить в группу", "➕", style=PRIMARY,
                     url=f"https://t.me/{bot_username}?startgroup=pass&admin=invite_users+restrict_members")])
    return markup(*rows)


def group(chat_id: int, bot_username: str) -> Kb:
    return markup(
        [btn("Тарифы", "⭐", callback_data=f"gp:{chat_id}"), btn("Участники", "👥", callback_data=f"gm:{chat_id}")],
        [btn("Выдать доступ", "🎁", callback_data=f"gg:{chat_id}"), btn("Описание", "✏️", callback_data=f"ga:{chat_id}")],
        [btn("Витрина", "🛒", url=f"https://t.me/{bot_username}?start=g{chat_id}"),
         btn("Новая ссылка", "🔄", callback_data=f"gl:{chat_id}")],
        [btn("Проверить права", "🔍", callback_data=f"gr:{chat_id}"), btn("Назад", "➡️", callback_data="home")],
    )


def plans_menu(chat_id: int, rows) -> Kb:
    from bot.texts import plan_plain
    k = [[btn(plan_plain(p)[:60], None, callback_data=f"pl:{p['id']}")] for p in rows]
    k.append([btn("Новый тариф", "➕", style=SUCCESS, callback_data=f"pn:{chat_id}")])
    k.append([btn("Назад", "➡️", callback_data=f"g:{chat_id}")])
    return markup(*k)


def plan_edit(plan) -> Kb:
    return markup([btn("Изменить цену", "✏️", callback_data=f"pe:{plan['id']}")],
                  [btn("Удалить тариф", "🗑", style=DANGER, callback_data=f"pdq:{plan['id']}")],
                  [btn("Назад", "➡️", callback_data=f"gp:{plan['chat_id']}")])


def confirm_delete(plan_id: int, chat_id: int) -> Kb:
    return markup([btn("Да, удалить", "🗑", style=DANGER, callback_data=f"pd:{plan_id}"),
                   btn("Отмена", None, callback_data=f"gp:{chat_id}")])


def plan_type() -> Kb:
    return markup([btn("Навсегда", "💎", callback_data="nt:0"), btn("На время", "⏳", callback_data="nt:t")],
                  [btn("Отмена", "❌", callback_data="cancel")])


def plan_days() -> Kb:
    return markup([btn("7 дней", None, callback_data="nd:7"), btn("30 дней", None, callback_data="nd:30")],
                  [btn("90 дней", None, callback_data="nd:90"), btn("365 дней", None, callback_data="nd:365")],
                  [btn("Свой срок", "✏️", callback_data="nd:c"), btn("Отмена", "❌", callback_data="cancel")])


def skip_rub() -> Kb:
    return markup([btn("Только Stars", "⭐", callback_data="nr:0")], [btn("Отмена", "❌", callback_data="cancel")])


def keep_title(title: str) -> Kb:
    return markup([btn(f"Оставить «{title}»", "✅", style=SUCCESS, callback_data="nn")],
                  [btn("Отмена", "❌", callback_data="cancel")])


def back(chat_id: int) -> Kb:
    return markup([btn("Назад", "➡️", callback_data=f"g:{chat_id}")])


def cancel() -> Kb:
    return markup([btn("Отмена", "❌", callback_data="cancel")])
