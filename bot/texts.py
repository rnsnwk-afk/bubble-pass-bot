from __future__ import annotations

from datetime import datetime
from html import escape
from typing import Any

from bot.ui import LINE, e

METHOD = {"stars": "Telegram Stars", "sbp": "СБП", "crypto": "CryptoBot"}


def h(t: Any) -> str:
    return escape(str(t or ""), quote=False)


def d(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")


def plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = n % 10, n % 100
    w = one if n10 == 1 and n100 != 11 else few if 2 <= n10 <= 4 and not 12 <= n100 <= 14 else many
    return f"{n} {w}"


def period(days: int) -> str:
    if days == 0:
        return "навсегда"
    for n, one, few, many in ((365, "год", "года", "лет"), (30, "месяц", "месяца", "месяцев"), (7, "неделя", "недели", "недель")):
        if days % n == 0 and days >= n:
            return plural(days // n, one, few, many)
    return plural(days, "день", "дня", "дней")


def default_title(days: int) -> str:
    return {0: "Навсегда", 7: "Неделя", 30: "Месяц", 90: "3 месяца", 180: "Полгода", 365: "Год"}.get(days, period(days).capitalize())


def price(plan) -> str:
    return f"{plan['stars']} ⭐" + (f" / {plan['rub']} ₽" if plan["rub"] else "")


def plan_plain(plan) -> str:
    return f"{plan['title']} · {period(plan['days'])} · {price(plan)}"


def plan_line(plan) -> str:
    return h(plan_plain(plan))


def access_line(m) -> str:
    return "навсегда" if m["lifetime"] else f"до {d(m['expires_at'])}"


# ---- buyer -----------------------------------------------------------------------------------
def welcome(cfg: Any, name: str) -> str:
    return (f"{e('🔑')} <b>{h(cfg.brand)}</b>\n<i>платный доступ в закрытые группы</i>\n{LINE}\n"
            f"Привет, <b>{h(name)}</b>! {e('👋')}\n\n"
            f"Если ты пришёл по ссылке на группу, подай заявку на вступление: я пришлю тарифы и пущу сразу после оплаты.\n\n"
            f"{e('👥')} Владельцу группы: добавь меня в свою группу админом и продавай доступ навсегда или на время.")


def storefront(group, plans) -> str:
    about = f"\n{h(group['about'])}\n" if group["about"] else ""
    body = "\n".join(f"{e('⭐')} {plan_line(p)}" for p in plans) if plans else f"{e('⏳')} Владелец ещё не настроил тарифы."
    return (f"{e('🔒')} <b>Вход в «{h(group['title'])}» платный</b>\n{LINE}{about}\n{body}\n\n"
            f"Выбери тариф: после оплаты пущу в группу автоматически {e('👇')}")


def choose_method(group, plan) -> str:
    return (f"{e('🛒')} <b>{h(group['title'])}</b>\n{plan_line(plan)}\n\nКак оплатишь?")


def invoice_desc(group, plan) -> str:
    return f"Доступ в группу «{group['title']}»: {period(plan['days'])}"


def pay_link(o) -> str:
    return (f"{e('💸')} <b>Счёт #{o['id']}</b> · {o['amount']} ₽ · {METHOD[o['method']]}\n"
            f"Оплати по кнопке. Доступ откроется сам, обычно за минуту. Если не открылся, нажми «Проверить оплату».")


DEMO_NOTE = f"{e('🧪')} Демо-режим: оплата имитируется, деньги не списываются."


def granted(group, m, paid, approved: bool) -> str:
    head = f"{e('🎉')} <b>Оплата прошла!</b>" if paid else f"{e('🎁')} <b>Тебе открыли доступ</b>"
    when = access_line(m)
    tail = (f"{e('✅')} Заявка одобрена: заходи в группу." if approved else
            f"{e('👇')} Нажми кнопку и подай заявку: одобрю автоматически.")
    return f"{head}\n{LINE}\n{e('👥')} «{h(group['title'])}»: доступ <b>{when}</b>\n\n{tail}"


def expiring(m, tag: str) -> str:
    left = "завтра" if tag == "1" else "через 3 дня"
    return (f"{e('⏳')} <b>Доступ в «{h(m['title'])}» закончится {left}</b> ({d(m['expires_at'])})\n"
            f"Продли заранее, чтобы не выпасть из группы. Оставшиеся дни сохранятся.")


def expired(group) -> str:
    return (f"{e('🔒')} <b>Доступ в «{h(group['title'])}» закончился</b>\n"
            f"Я убрал тебя из группы без бана: продли, и сможешь вернуться в любой момент.")


def my(rows) -> str:
    if not rows:
        return f"{e('📭')} У тебя пока нет платных доступов."
    lines = "\n".join(f"{e('✅')} «{h(r['title'])}» · {access_line(r)}" for r in rows)
    return f"{e('🔑')} <b>Мои доступы</b>\n{LINE}\n{lines}"


# ---- owner ----------------------------------------------------------------------------------------
def owner_home(groups) -> str:
    if not groups:
        return (f"{e('⚙️')} <b>Панель владельца</b>\n{LINE}\n"
                f"Пока нет подключённых групп.\n\n"
                f"<b>1.</b> Нажми «Добавить в группу» и выбери свою группу.\n"
                f"<b>2.</b> Оставь права «Приглашать» и «Блокировать».\n"
                f"<b>3.</b> Вернись сюда: группа появится, останется задать тарифы.")
    return f"{e('⚙️')} <b>Панель владельца</b>\n{LINE}\nВыбери группу:"


def group_card(g, st, plans, link: str | None) -> str:
    rights = []
    if not g["can_invite"]:
        rights.append("приглашать по ссылке")
    if not g["can_restrict"]:
        rights.append("блокировать")
    warn = (f"\n{e('⚠️')} <b>Не хватает прав:</b> {', '.join(rights)}. Дай их боту в настройках администраторов."
            if rights else "")
    off = f"\n{e('🚫')} Бот больше не админ в группе, продажи остановлены." if not g["active"] else ""
    plan_text = "\n".join(f"  • {plan_line(p)}" for p in plans) or "  пока нет: добавь хотя бы один"
    return (f"{e('👥')} <b>{h(g['title'])}</b>\n{LINE}{warn}{off}\n"
            f"{e('⭐')} <b>Тарифы</b>\n{plan_text}\n\n"
            f"{e('📈')} Участников с доступом: <b>{st['active']}</b> (навсегда: {st['lifetime']}, кончается за 3 дня: {st['soon']})\n"
            f"{e('💰')} За 30 дней: <b>{st['sales']}</b> {plural(st['sales'], 'продажа', 'продажи', 'продаж').split(' ', 1)[1]}"
            f" · {st['stars']} ⭐ · {st['rub']} ₽\n\n"
            f"{e('🔗')} Ссылка для продажи (вход по заявке):\n<code>{h(link or 'не удалось создать: проверь права')}</code>")


def plans_menu(g, plans) -> str:
    body = "\n".join(f"• {plan_line(p)}" for p in plans) or "Тарифов пока нет."
    return f"{e('⭐')} <b>Тарифы «{h(g['title'])}»</b>\n{LINE}\n{body}\n\nНажми на тариф, чтобы изменить цену или удалить."


ASK_TYPE = f"{e('➕')} <b>Новый тариф</b>\nКак продаём доступ?"
ASK_DAYS = f"{e('⏳')} На какой срок?"
ASK_CUSTOM_DAYS = f"{e('✏️')} Напиши срок в днях, числом от 1 до 3650."
ASK_STARS = f"{e('⭐')} Цена в Telegram Stars? Напиши число, например <code>99</code>."
ASK_RUB = f"{e('💰')} Цена в рублях для СБП и криптовалюты? Напиши число или нажми «Только Stars»."
ASK_GRANT = (f"{e('🎁')} <b>Выдать доступ вручную</b>\nПришли ID пользователя (число). "
             f"Он должен хотя бы раз запустить бота, чтобы я мог ему написать.")
ASK_GRANT_DAYS = f"{e('⏳')} На сколько дней? Число, или <code>0</code> = навсегда."
ASK_ABOUT = f"{e('✏️')} Пришли короткое описание группы для витрины (до 300 символов) или <code>-</code>, чтобы убрать."
BAD_NUMBER = f"{e('⚠️')} Нужно целое число. Попробуй ещё раз."


def ask_title(days: int) -> str:
    return f"{e('📝')} Название тарифа? Напиши своё или оставь «{default_title(days)}»."


def plan_saved(plan) -> str:
    return f"{e('✅')} Тариф добавлен: {plan_line(plan)}"


def members_list(g, rows) -> str:
    if not rows:
        return f"{e('👥')} <b>{h(g['title'])}</b>\nПока никто не купил доступ."
    lines = []
    for r in rows:
        who = f"@{h(r['username'])}" if r["username"] else h(r["first_name"] or r["user_id"])
        lines.append(f"• {who} <code>{r['user_id']}</code> · {access_line(r)}")
    return f"{e('👥')} <b>Участники с доступом</b> · {h(g['title'])}\n{LINE}\n" + "\n".join(lines)


def group_connected(title: str) -> str:
    return (f"{e('✅')} <b>Группа «{h(title)}» подключена</b>\n"
            f"Теперь задай тарифы: навсегда, на время или и то, и другое.")


def group_lost(title: str) -> str:
    return f"{e('⚠️')} Меня убрали из админов группы «{h(title)}». Продажи остановлены, пока не вернёшь права."


def sale(o, group, buyer) -> str:
    who = f"@{h(buyer['username'])}" if buyer and buyer["username"] else f"<code>{o['user_id']}</code>"
    cur = "⭐" if o["method"] == "stars" else "₽"
    return (f"{e('💰')} <b>Продажа #{o['id']}</b> · «{h(group['title'])}»\n"
            f"{who} · {h(o['title'])} ({period(o['days'])}) · {o['amount']} {cur} · {METHOD[o['method']]}")


def unmatched(user_id: int, total: int, charge: str) -> str:
    return (f"{e('⚠️')} <b>Платёж Stars без заказа</b>\nОт <code>{user_id}</code>, {total} ⭐\n"
            f"charge: <code>{h(charge)}</code>. Проверь и при необходимости верни.")
