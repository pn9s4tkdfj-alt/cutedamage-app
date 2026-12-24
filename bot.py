import re
from datetime import datetime
from aiohttp import web
import asyncio
import json
import logging
import os
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# === НАСТРОЙКИ ИЗ ПЕРЕМЕННЫХ ОКРУЖЕНИЯ ===
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
PAYMENT_DETAILS = os.getenv("PAYMENT_DETAILS", "Уточните реквизиты у Лизы")
CHANNEL_ID = os.getenv("CHANNEL_ID", "")  #@cutedamageyou
SLOTS_CACHE = []
if not BOT_TOKEN or not ADMIN_ID or not WEBAPP_URL:
    raise RuntimeError(
        "Пожалуйста, задай переменные окружения BOT_TOKEN, ADMIN_ID и WEBAPP_URL!"
    )

# === ТЕКСТЫ ===
ADDRESS_MESSAGE = (
    "Адрес :\n"
    "Тц Ледокол. (Около Огней)\n"
    "Цокольный этаж\n"
    "18 кабинет\n"
    "Плотно покушай перед записью и исключи алко/энергетики за день и в день сеанса <//3"
)

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Храним пользователей, от которых ждём скриншот чека (в памяти)
waiting_for_receipt = set()


# Кнопка открытия Mini App (@cutedamage_app)
def get_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="🎀 Записаться на пирсинг",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ]
        ],
        resize_keyboard=True,
    )


# 1. Команда /start
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Нажми кнопку ниже, чтобы выбрать прокол, удобное окошко и оставить заявку 💗",
        reply_markup=get_main_keyboard(),
    )


# 2. Получение заявки из Telegram Mini App
@dp.message(F.web_app_data)
async def handle_web_app_data(message: types.Message):
    try:
        data = json.loads(message.web_app_data.data)
    except Exception:
        await message.answer("Не удалось прочитать заявку, попробуй ещё раз :(")
        return

    user = message.from_user
    username = f"@{user.username}" if user.username else "без username"

    services = ", ".join(data.get("services", [])) or "Не выбраны"
    date = data.get("date", "—")
    time = data.get("time", "—")
    total = data.get("total", "—")
    comment = data.get("comment") or "—"
    name = data.get("name") or user.first_name

    # Подтверждение клиенту
    await message.answer(
        f"Заявка отправлена Лизе! 💗\n\n"
        f"📅 {date} в {time}\n"
        f"✨ Услуги: {services}\n"
        f"💰 Сумма: {total} ₽\n\n"
        f"Ожидай одобрения — как только Лиза подтвердит окошко, я пришлю реквизиты для предоплаты 500 ₽."
    )

    # Кнопки для администратора (Лизы)
    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Одобрить",
                    callback_data=f"approve:{user.id}:{date}:{time}",
                ),
                InlineKeyboardButton(
                    text="❌ Отклонить",
                    callback_data=f"reject:{user.id}:{date}:{time}",
                ),
            ]
        ]
    )

    # Уведомление администратору
    await bot.send_message(
        ADMIN_ID,
        f"🎀 <b>Новая заявка на пирсинг!</b>\n\n"
        f"👤 Клиент: {name} ({username})\n"
        f"📅 Дата и время: <b>{date} в {time}</b>\n"
        f"✨ Услуги: {services}\n"
        f"💰 Сумма: {total} ₽\n"
        f"💬 Комментарий: {comment}",
        parse_mode="HTML",
        reply_markup=admin_kb,
    )


# 3. Администратор нажала «Одобрить» или «Отклонить»
@dp.callback_query(F.data.startswith(("approve:", "reject:")))
async def handle_booking_decision(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return

    action, user_id_str, date, time = callback.data.split(":", 3)
    user_id = int(user_id_str)

    if action == "approve":
        waiting_for_receipt.add(user_id)
        await bot.send_message(
            user_id,
            f"Лиза одобрила твою запись на <b>{date} в {time}</b>! 💗\n\n"
            f"Для закрепления окошка переведи, пожалуйста, предоплату <b>500 ₽</b> по реквизитам:\n"
            f"<code>{PAYMENT_DETAILS}</code>\n\n"
            f"И отправь сюда <b>скриншот чека</b> (или фото оплаты). "
            f"При отмене менее чем за 48 часов предоплата не возвращается.",
            parse_mode="HTML",
        )
        await callback.message.edit_text(
            callback.message.text + "\n\n✅ <b>Заявка одобрена</b> — ждём чек 500 ₽",
            parse_mode="HTML",
        )
    else:
        await bot.send_message(
            user_id,
            f"К сожалению, окошко на <b>{date} в {time}</b> уже недоступно 💔\n"
            f"Попробуй выбрать другое время в приложении или напиши Лизе в лс.",
            parse_mode="HTML",
        )
        await callback.message.edit_text(
            callback.message.text + "\n\n❌ <b>Заявка отклонена</b>",
            parse_mode="HTML",
        )

    await callback.answer()


# 4. Клиент присылает скриншот/фото чека
@dp.message(F.photo | F.document)
async def handle_receipt(message: types.Message):
    user = message.from_user
    if user.id not in waiting_for_receipt:
        return

    username = f"@{user.username}" if user.username else user.first_name
    confirm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💸 Оплата пришла — отправить адрес",
                    callback_data=f"paid:{user.id}",
                )
            ]
        ]
    )

    await message.forward(ADMIN_ID)
    await bot.send_message(
        ADMIN_ID,
        f"Чек предоплаты от {username}. Подтвердить оплату и отправить адрес?",
        reply_markup=confirm_kb,
    )
    await message.answer("Спасибо! Передала чек Лизе. Как только она проверит, пришлю адрес 💗")


# 5. Администратор нажала «Оплата пришла — отправить адрес»
@dp.callback_query(F.data.startswith("paid:"))
async def handle_payment_confirmed(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return

    user_id = int(callback.data.split(":", 1)[1])
    waiting_for_receipt.discard(user_id)

    await bot.send_message(user_id, ADDRESS_MESSAGE)
    await callback.message.edit_text(
        callback.message.text + "\n\n💗 <b>Оплата подтверждена, адрес отправлен!</b>",
        parse_mode="HTML",
    )
    await callback.answer("Адрес отправлен клиенту!")

async def sync_slots_once() -> None:
    global SLOTS_CACHE
    if not CHANNEL_ID_RAW:
        logging.warning("CHANNEL_ID не задан")
        return

    channel_id = parse_channel_id(CHANNEL_ID_RAW)
    try:
        chat = await bot.get_chat(channel_id)
        pinned = getattr(chat, "pinned_message", None)
        logging.info("CHANNEL_RAW=%r pinned_is_none=%s", CHANNEL_ID_RAW, pinned is None)
        slots = parse_slots_from_message(pinned)
        SLOTS_CACHE = slots
        logging.info("Синхронизировано дней: %s", len(SLOTS_CACHE))
    except Exception as e:
        logging.error("Ошибка чтения закрепа ТГК: %s", e)
def parse_slots_from_message(msg: types.Message) -> list[dict]:
    text = msg.text or msg.caption or ""
    entities = msg.entities or msg.caption_entities or []
import re
from aiogram.types import Message

DATE_LINE_RE = re.compile(r"^\s*(\d{2}\.\d{2})\s*[-–—]\s*(.+?)\s*$")
TIME_RE = re.compile(r"\b(\d{2}:\d{2})\b")


def _is_strikethrough(offset: int, length: int, entities) -> bool:
    if not entities:
        return False
    end = offset + length
    for ent in entities:
        if ent.type == "strikethrough":
            ent_start = ent.offset
            ent_end = ent.offset + ent.length
            if max(offset, ent_start) < min(end, ent_end):
                return True
    return False



def parse_slots_from_message(message: Message) -> list[dict]:
    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []
    if not text.strip():
        return []

    slots_by_date: list[dict] = []
    cursor = 0

    for line in text.splitlines():
        line_start = text.find(line, cursor)
        if line_start == -1:
            line_start = cursor
        cursor = line_start + len(line)

        match = DATE_LINE_RE.match(line)
        if not match:
            continue

        date_str, times_part = match.group(1), match.group(2)
        times_rel_start = line.find(times_part, match.start(2))
        free_times: list[str] = []

        for t_match in TIME_RE.finditer(times_part):
            t_str = t_match.group(1)
            abs_offset = line_start + times_rel_start + t_match.start(1)
            if not _is_strikethrough(abs_offset, len(t_str), entities):
                free_times.append(t_str)

        if free_times:
            slots_by_date.append({
                "date": date_str,
                "label": date_str,
                "times": free_times,
            })

    return slots_by_date
    striked_ranges = [
        (e.offset, e.offset + e.length)
        for e in entities
        if e.type == "strikethrough"
    ]

    def is_striked(char_start: int, char_end: int) -> bool:
        u_start = len(text[:char_start].encode("utf-16-le")) // 2
        u_end = len(text[:char_end].encode("utf-16-le")) // 2
        return any(s <= u_start and u_end <= e for s, e in striked_ranges)

    now = datetime.now()
    slots = []
    date_pattern = re.compile(r"(\d{1,2})\.(\d{1,2})\s*[—–-]\s*")
    time_pattern = re.compile(r"\b(\d{1,2}:\d{2})\b")

    matches = list(date_pattern.finditer(text))
    for i, m in enumerate(matches):
        day, month = int(m.group(1)), int(m.group(2))
        year = now.year + 1 if (month < now.month and now.month >= 11) else now.year
        date_str = f"{year}-{month:02d}-{day:02d}"

        block_start = m.end()
        block_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block_text = text[block_start:block_end]

        free_times = [
            tm.group(1)
            for tm in time_pattern.finditer(block_text)
            if not is_striked(block_start + tm.start(), block_start + tm.end())
        ]
        if free_times:
            slots.append({"date": date_str, "label": f"{day:02d}.{month:02d}", "times": free_times})
    return slots


async def sync_slots_once():
    global SLOTS_CACHE
    if not CHANNEL_ID:
        return
    try:
        chat = await bot.get_chat(CHANNEL_ID)
        if chat.pinned_message:
            SLOTS_CACHE = parse_slots_from_message(chat.pinned_message)
            logging.info("Синхронизировано дней: %s", len(SLOTS_CACHE))
    except Exception as e:
        logging.error("Ошибка чтения закрепа ТГК: %s", e)


async def slots_sync_loop():
    while True:
        await sync_slots_once()
        await asyncio.sleep(120)  # проверка каждые 2 минуты


async def handle_get_slots(request: web.Request):
    return web.json_response(
        {"slots": SLOTS_CACHE},
        headers={"Access-Control-Allow-Origin": "*"},
    )


async def start_web_server():
    app = web.Application()
    app.router.add_get("/api/slots", handle_get_slots)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("API слотов запущен на порту %s", port)


async def main():
    await start_web_server()
    asyncio.create_task(slots_sync_loop())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
