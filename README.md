# Бот записи для @cutedamage_app (Лиза Бейбикошка)

## Файлы в архиве
- `bot.py` — основной код бота на `aiogram 3` с переменными окружения.
- `requirements.txt` — зависимость `aiogram>=3.0.0`.
- `.env.example` — пример переменных окружения, которые нужно задать на хостинге.

## Запуск на Railway или Render (24/7)
1. Создай репозиторий на GitHub и загрузи в него `bot.py` и `requirements.txt`.
2. Подключи этот репозиторий к **Railway** или **Render** (выбери тип **Background Worker** / **Worker**).
3. Команда запуска (Start Command): `python bot.py`
4. В разделе **Environment Variables** добавь 4 переменные:
   - `BOT_TOKEN` — токен бота `@cutedamage_app` от `@BotFather`
   - `ADMIN_ID` — твой числовой Telegram ID (можно узнать у `@userinfobot`)
   - `WEBAPP_URL` — ссылка на загруженный `index.html` (GitHub Pages или Vercel)
   - `PAYMENT_DETAILS` — твои реквизиты для предоплаты 500 ₽
5. В `@BotFather` выбери `@cutedamage_app` -> **Bot Settings** -> **Menu Button** и укажи `WEBAPP_URL`.
