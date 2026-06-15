# AskBot

Telegram-бот: студенты задают вопросы в групповом чате через `/ask` / `/ask_anon`, админ перед еженедельным созвоном делает `/export` в личке и получает Markdown-файл + по сообщению на каждый открытый вопрос с кнопкой «Разобран». Полный продуктовый контекст — в `.brief/BRIEF.md`.

## Стек

- Python 3.11+ (локально и на fly.io используется 3.12/3.13)
- aiogram 3.x (long polling)
- aiosqlite + SQLite (single-file БД)
- python-dotenv, zoneinfo (stdlib)
- Хостинг: fly.io с persistent volume для SQLite

Виртуальное окружение лежит в `.venv/`. Установка: `pip install -e .`.

## Запуск

Локально:
```bash
cp .env.example .env  # вписать BOT_TOKEN
.venv/bin/askbot
```

Деплой:
```bash
fly volumes create askbot_data --region fra --size 1
fly secrets set BOT_TOKEN=<token>
fly deploy
```

## Архитектура

```
src/askbot/
  bot.py              # Dispatcher, setup_commands (setMyCommands со scope), main()
  config.py           # env: BOT_TOKEN, DB_PATH, DEFAULT_TIMEZONE
  db.py               # SQLite: chats, questions; миграция seq_no
  session.py          # current_session_start(tz) → понедельник 00:00 локального времени → UTC
  admins.py           # is_chat_admin с кэшем 60 сек (getChatAdministrators)
  handlers/
    chat_lifecycle.py # приветствие при добавлении бота в группу
    ask.py            # /ask, /ask_anon — только в группах
    export.py         # /export — только в личке; выбор чата если их несколько
    resolve.py        # callback «✅ Разобран» на каждом вопросе
```

DI через aiogram `dp["db"]`, `dp["config"]` — хендлеры получают их как kwargs.

## Ключевые продуктовые решения

- **Сессии** — недельные, граница в понедельник 00:00. Таймзона берётся из `DEFAULT_TIMEZONE` (Bot API не отдаёт таймзону чата, per-chat настройка убрана). Расчёт ленивый — на каждом `/ask`, без планировщика.
- **Нумерация вопросов** (`questions.seq_no`) — счётчик уникален в рамках `(chat_id, session_start_utc)`. Сбрасывается каждую неделю. Глобальный `id` (autoincrement) используется только во внутренних callback-data.
- **Анонимность** — отдельная команда `/ask_anon`. `author_id` сохраняется в БД (для модерации), но при экспорте показывается «анонимно».
- **Lifecycle вопроса** — одно действие «разобран» (status `open` → `resolved`). Никаких «скрыть» / «удалить» — намеренно.
- **Авторизация админов** — `getChatAdministrators` через aiogram, кэш 60 сек. Бот в `BotFather` должен быть с **Group Privacy OFF**, иначе не видит `/ask` без mention.
- **HTML parse mode** — все исходящие сообщения. Пользовательский текст (`q.text`, `q.author_name`) обязан проходить через `html.escape`. Длинные вопросы оборачиваются в `<blockquote expandable>`.

## База данных

```sql
chats(chat_id PK, title, timezone, created_at)
questions(id PK, chat_id FK, session_start_utc, seq_no, author_id, author_name,
          is_anon, text, status, created_at_utc, resolved_at_utc)
```

`session_start_utc` хранится как ISO-строка в UTC. Поле `chats.timezone` сейчас всегда равно `DEFAULT_TIMEZONE` — оставлено на случай возврата per-chat настройки, миграция на удаление не делалась.

Миграции — в `db._migrate()`, идемпотентны через `PRAGMA table_info`. Не использовать Alembic — оверкилл для одного файла.

## Git / commit conventions

Репозиторий пока без git. При инициализации — не коммитить `.env`, `data/`, `.venv/` (см. `.gitignore`).

## Что НЕ делать

- Не возвращать `/set_timezone` — было удалено осознанно после того, как стало понятно, что Bot API не отдаёт таймзону чата и per-chat настройка усложняет UX без пользы.
- Не пытаться использовать Bot API 10.1 `sendRichMessage` — aiogram пока не поддерживает, для нашего use case (короткие сообщения + inline кнопки) обычного HTML достаточно.
- Не добавлять «скрыть из списка» как отдельный статус — было отброшено как дублирующее с «разобран».
- Не кодить миграции «на будущее» — миграция пишется только когда меняется схема прямо сейчас.
