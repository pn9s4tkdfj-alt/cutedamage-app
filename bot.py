import asyncio
import json
import logging
import os
from datetime import datetime, timedelta

from aiohttp import web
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
PORT = int(os.getenv("PORT", "8080"))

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

DEFAULT_TIMES = ["12:00", "13:30", "15:00", "16:30", "18:00", "19:30"]
SLOTS_DAYS = 14

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Храним пользователей, от которых ждём скриншот чека (в памяти)
waiting_for_receipt: set[int] = set()


def build_slots(days: int = SLOTS_DAYS) -> list[dict]:
    today = datetime.now().date()
    result = []
    for i in range(days):
        d = today + timedelta(days=i)
        result.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%d.%m"),
                "times": DEFAULT_TIMES,
            }
        )
    return result


# === КНОПКИ И ХЭНДЛЕРЫ БОТА ===
def get_main_keyboard() -> ReplyKeyboardMarkup:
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


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Нажми кнопку ниже, чтобы выбрать прокол, удобное окошко и оставить заявку 💗",
        reply_markup=get_main_keyboard(),
    )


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

    await message.answer(
        f"Заявка отправлена Лизе! 💗\n\n"
        f"📅 {date} в {time}\n"
        f"✨ Услуги: {services}\n"
        f"💰 Сумма: {total} ₽\n\n"
        f"Ожидай одобрения — как только Лиза подтвердит окошко, я пришлю реквизиты для предоплаты 500 ₽."
    )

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


# === HTTP API ДЛЯ MINI APP ===
@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        resp = await handler(request)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


async def handle_get_slots(request: web.Request) -> web.Response:
    return web.json_response({"slots": build_slots()})


async def start_web_server() -> web.AppRunner:
    app = web.Application(middlewares=[cors_middleware])
    app.router.add_get("/api/slots", handle_get_slots)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logging.info("API слотов запущен на порту %s", PORT)
    return runner


async def main():
    runner = await start_web_server()
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
