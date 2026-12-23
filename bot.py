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


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
