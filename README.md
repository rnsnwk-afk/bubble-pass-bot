<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="Bubble Pass — Доступ в закрытые группы" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/BubblePassBot"><img src="docs/readme/demo-gold.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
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

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Тариф → Оплата → Приглашение" width="100%"></picture></a>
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

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/bubble-pass-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=ffcc65" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/bubble-pass-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=ffcc65" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/bubble-pass-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=ffcc65" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/bubble-pass-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=ffcc65" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/bubble-pass-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=ffcc65" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/actions"><img src="https://github.com/rnsnwk-afk/bubble-pass-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="10 коммитов в main. Языки проекта — Python, Shell" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 10" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать bubble-pass-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/bubble-pass-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-pass-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/bubble-pass-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
