<p align="center">
  <picture>
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <img src="docs/readme/cover.svg" width="100%" alt="Bubble Pass — Доступ в закрытые группы">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/BubblePassBot"><img src="docs/readme/demo-gold.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a>
</p>

<p align="center"><strong>Платный вход в Telegram-группы: доступ навсегда или на время, оплата Stars, СБП и CryptoBot.</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/bubble-pass-bot/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Telegram_Stars-F5B700?logo=telegram&logoColor=white" alt="Telegram Stars">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center"><b>Попробовать:</b> <a href="https://t.me/BubblePassBot">@BubblePassBot</a>. Добавь бота админом в свою тестовую группу и настрой тарифы. Оплата в демо-режиме.</p>

## <a><img src="docs/readme/key.svg" width="35" alt="" align="absmiddle"></a>Как выглядит

<p align="center"><img src="docs/chat.png" width="380" alt="чат с ботом"></p>

## <a><img src="docs/readme/key.svg" width="35" alt="" align="absmiddle"></a>Описание

Бот продаёт вход в закрытую группу. Владелец сам настраивает, как продавать: **навсегда**, **на время** (7, 30, 90, 365 дней или свой срок) или и так, и так. Оплата через Telegram Stars, СБП (Platega) или CryptoBot. Когда срок заканчивается, бот сам исключает из группы и предлагает продлить.

## <a><img src="docs/readme/book.svg" width="35" alt="" align="absmiddle"></a>Как это работает

```
владелец добавляет бота админом ─► группа появляется в /admin ─► тарифы
                                                                    │
покупатель: ссылка группы ─► «Подать заявку» ─► бот пишет в личку с тарифами
                                                    │ оплата (Stars / СБП / крипта)
                                                    ▼
                                    бот одобряет заявку ─► человек в группе
                                                    │ срок вышел
                                                    ▼
                                 напоминания за 3 дня и 1 день ─► мягкое исключение + «Продлить»
```

- **Вход только по заявке.** Бот создаёт для группы ссылку с одобрением заявок (`creates_join_request`). Ссылку можно публиковать где угодно: пустит только тех, кто заплатил. Telegram разрешает боту написать человеку, который подал заявку, поэтому витрина приходит в личку сама.
- **Витрина без заявки:** `t.me/<бот>?start=g<id группы>` (кнопка «Витрина» в панели).
- **Продление** добавляет дни к оставшимся. «Навсегда» не понижается покупкой срочного тарифа.
- **Исключение без бана:** `ban` + `unban(only_if_banned)`, чтобы человек мог оплатить и вернуться.

## <a><img src="docs/readme/key.svg" width="35" alt="" align="absmiddle"></a>Панель владельца (`/admin`)

- **Группы.** Кнопка «Добавить в группу» открывает выбор группы с уже отмеченными правами «приглашать» и «блокировать».
- **Тарифы.** Мастер «Навсегда / На время» → срок → цена в ⭐ → цена в ₽ (или «Только Stars») → название. Цену можно менять, тариф можно удалить: купившие сохранят доступ до конца срока.
- **Участники** с доступом и сроками. **Выдать доступ** вручную по ID на N дней или навсегда.
- **Описание** группы для витрины, **новая ссылка** (старая отключается), **проверка прав** бота.
- Уведомление о каждой продаже владельцу группы и админам бота. Выручка за 30 дней в карточке группы.

## <a><img src="docs/readme/shield.svg" width="35" alt="" align="absmiddle"></a>Безопасность и надёжность

- **Бот исключает только по своей базе.** Кандидаты на исключение — только записи об оплаченном срочном доступе с истёкшим сроком. Бот никогда не перебирает участников группы, поэтому никого лишнего не тронет: ни тех, кто был в группе до него, ни админов. Админов он дополнительно проверяет через `getChatMember` перед каждым исключением.
- **Нет гонки при продлении.** Если человек продлил доступ в момент проверки, условный `UPDATE` не даст его исключить.
- **Оплата применяется ровно один раз:** статус заказа и продление меняются в одной транзакции (`applied`). На pre-checkout Stars сверяются владелец, токен заказа, валюта и сумма.
- **Чужие группы недоступны.** Подключить группу может только её админ (проверяется через `getChatMember`), и каждый запрос панели проверяет владельца.
- **Сбои учтены:**
  - если у бота отобрали права, продажи останавливаются, а владелец получает уведомление;
  - если группа стала супергруппой (сменился id), все данные переезжают на новый id;
  - исключения идут не больше 20 за раз с паузой, чтобы не упереться в лимиты Telegram.

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Запуск

```bash
pip install -r requirements.txt
cp .env.example .env        # BOT_TOKEN, ADMIN_IDS
./run.sh
```

Mini App и туннель здесь не нужны: бот работает через long polling. Заявки на вступление работают в супергруппах. Обычная группа становится супергруппой, если, например, открыть историю чата для новых участников.

## <a><img src="docs/readme/check.svg" width="35" alt="" align="absmiddle"></a>Тесты

```bash
python -m unittest -v tests.test_pass   # 24 теста, Telegram не нужен
```

Покрыто:
- тарифы: ограничения, способы оплаты, удаление;
- продление, «навсегда», однократное применение оплаты, проверки Stars;
- заявки: витрина, одобрение после оплаты, мгновенное одобрение для тех, у кого есть доступ;
- исключение: только по истёкшему сроку, никогда админов, без гонки с продлением;
- напоминания;
- права владельца, подключение группы только её админом, лишение прав, перенос группы на новый id;
- мастер тарифов через настоящие обработчики.

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-gold.svg" alt="Написать в Telegram" width="222"></a>
</p>

[Портфолио severom](https://github.com/rnsnwk-afk) · [Лицензия](LICENSE)
