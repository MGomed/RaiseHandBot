# AskBot

Telegram-бот для сбора вопросов из группового чата к еженедельному созвону. Любой участник пишет `/ask вопрос` (или `/ask_anon` для анонимного), бот сохраняет вопрос в текущую недельную сессию. Админ чата заходит в личку, делает `/export` и получает Markdown-файл + сообщения по каждому вопросу с кнопкой «Разобран».

См. `.brief/BRIEF.md` для полного описания.

## Команды

В групповом чате (для всех):
- `/ask <текст>` — задать вопрос с указанием автора
- `/ask_anon <текст>` — задать вопрос анонимно

В личке с ботом (только админы):
- `/export` — выгрузка вопросов текущей недели

Таймзона для границ недельных сессий берётся из переменной окружения `DEFAULT_TIMEZONE` (по умолчанию `Europe/Moscow`).

## Локальный запуск

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
# отредактируй .env: вставь BOT_TOKEN от @BotFather

askbot
```

## Деплой на fly.io

```bash
fly launch --no-deploy        # создаст приложение, выбери имя
fly volumes create askbot_data --region fra --size 1
fly secrets set BOT_TOKEN=<твой_токен>
fly deploy
```

После деплоя добавь бота в Telegram-группу и выдай ему права админа (нужно для чтения сообщений / отправки документов и для `getChatAdministrators`).

## Архитектура

- `src/askbot/bot.py` — main, dispatcher, polling
- `src/askbot/config.py` — env конфиг
- `src/askbot/db.py` — SQLite + схема (chats, questions)
- `src/askbot/session.py` — расчёт начала недельной сессии в таймзоне чата
- `src/askbot/admins.py` — проверка админ-статуса с кэшем 60 сек
- `src/askbot/handlers/` — роутеры:
  - `chat_lifecycle.py` — приветствие при добавлении в чат
  - `ask.py` — `/ask`, `/ask_anon`
  - `export.py` — `/export` + выбор чата
  - `resolve.py` — callback «Разобран»
