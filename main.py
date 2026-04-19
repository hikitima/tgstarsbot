import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from fragment_api_lib.client import FragmentAPIClient
from telegram_stars_rates import get_stars_rate
from dotenv import load_dotenv
load_dotenv()
# ========== 1. КОНФИГУРАЦИЯ ИЗ ПЕРЕМЕННЫХ ОКРУЖЕНИЯ ==========
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(id) for id in os.getenv("ADMIN_IDS", "").split(",") if id]

# Данные для Fragment
SEED = os.getenv("TON_SEED")
FRAGMENT_COOKIES = os.getenv("FRAGMENT_COOKIES")

# Адрес кошелька для приема платежей (из Tonkeeper)
MERCHANT_WALLET = os.getenv("MERCHANT_WALLET", "UQBXN-hX6isjS_W9KfkmJ_vDiOWTc9sidw_08TlOqVcH4g0e")

# Настройки
MARKUP_PERCENT = int(os.getenv("MARKUP_PERCENT", "10"))
PAYMENT_TIMEOUT = int(os.getenv("PAYMENT_TIMEOUT", "900"))

# Инициализация
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
fragment_client = FragmentAPIClient()

# Временное хранилище заказов (в реальном проекте используйте БД)
pending_orders = {}


# ========== 2. ФУНКЦИЯ ПОЛУЧЕНИЯ АКТУАЛЬНОЙ ЦЕНЫ ==========
async def get_current_prices():
    """
    Получает актуальные цены на Stars с Fragment и добавляет наценку.
    Возвращает словарь с ценами в TON.
    """
    try:
        # Получаем рыночный курс Stars -> USDT и TON -> USDT
        rates = get_stars_rate()
        usdt_per_star = rates['usdt_per_star']  # Стоимость 1 Star в USDT
        usdt_per_ton = rates['usdt_per_ton']  # Курс TON к USDT

        # Рассчитываем стоимость 1 Star в TON (рыночная)
        ton_per_star_market = usdt_per_star / usdt_per_ton

        # Добавляем вашу наценку
        ton_per_star_final = ton_per_star_market * (1 + MARKUP_PERCENT / 100)

        # Базовая цена за пакеты (50, 100, 500 Stars)
        prices = {
            50: round(ton_per_star_final * 50, 4),
            100: round(ton_per_star_final * 100, 4),
            500: round(ton_per_star_final * 500, 4)
        }

        # Цены на Premium (3, 6, 12 месяцев) в TON
        # Примерные значения, можно скорректировать
        premium_prices = {
            3: round(ton_per_star_final * 250, 2),  # ~250 Stars по курсу
            6: round(ton_per_star_final * 450, 2),  # ~450 Stars
            12: round(ton_per_star_final * 800, 2)  # ~800 Stars
        }

        return {
            "usdt_per_star": usdt_per_star,
            "ton_per_star_market": round(ton_per_star_market, 6),
            "ton_per_star_final": round(ton_per_star_final, 6),
            "prices": prices,
            "premium_prices": premium_prices
        }
    except Exception as e:
        logging.error(f"Ошибка получения курса: {e}")
        # Возвращаем запасные цены на случай ошибки API
        return {
            "usdt_per_star": 0.012,
            "ton_per_star_market": 0.0025,
            "ton_per_star_final": 0.00275,
            "prices": {50: 0.14, 100: 0.28, 500: 1.38},
            "premium_prices": {3: 7.0, 6: 13.0, 12: 24.0}
        }


# ========== 3. КЛАВИАТУРЫ ==========
def get_main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Купить Stars", callback_data="buy_stars")],
        [InlineKeyboardButton(text="💎 Купить Premium", callback_data="buy_premium")],
        [InlineKeyboardButton(text="📊 Текущий курс", callback_data="rates")],
        [InlineKeyboardButton(text="💰 Мой баланс", callback_data="my_balance")],
        [InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")]
    ])


def get_premium_keyboard(prices):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"3 месяца — {prices['premium_prices'][3]} TON", callback_data="premium_3")],
        [InlineKeyboardButton(text=f"6 месяцев — {prices['premium_prices'][6]} TON", callback_data="premium_6")],
        [InlineKeyboardButton(text=f"12 месяцев — {prices['premium_prices'][12]} TON", callback_data="premium_12")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
    ])


# ========== 4. ОБРАБОТЧИКИ КОМАНД ==========
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    prices = await get_current_prices()
    await message.answer(
        f"🤖 *КриптоМагазин Telegram*\n\n"
        f"⭐ Покупайте Stars и Premium по лучшей цене!\n"
        f"💰 *Актуальный курс:*\n"
        f"• 1 Star = {prices['ton_per_star_final']} TON (с нашей наценкой {MARKUP_PERCENT}%)\n"
        f"• Рыночная цена: {prices['ton_per_star_market']} TON\n\n"
        f"👇 Выберите товар:",
        reply_markup=get_main_keyboard(),
        parse_mode="Markdown"
    )


@dp.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: types.CallbackQuery):
    prices = await get_current_prices()
    await callback.message.edit_text(
        f"🤖 *КриптоМагазин Telegram*\n\n"
        f"💰 1 Star = {prices['ton_per_star_final']} TON\n"
        f"👇 Выберите товар:",
        reply_markup=get_main_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()


@dp.callback_query(F.data == "buy_stars")
async def buy_stars_menu(callback: types.CallbackQuery):
    prices = await get_current_prices()
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⭐ 50 Stars — {prices['prices'][50]} TON", callback_data="stars_50")],
        [InlineKeyboardButton(text=f"⭐ 100 Stars — {prices['prices'][100]} TON", callback_data="stars_100")],
        [InlineKeyboardButton(text=f"⭐ 500 Stars — {prices['prices'][500]} TON", callback_data="stars_500")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_menu")]
    ])
    await callback.message.edit_text(
        f"⭐ *Выберите количество Stars:*\n\n"
        f"💰 *Цены с учетом нашей наценки {MARKUP_PERCENT}%:*\n"
        f"• 50 Stars: {prices['prices'][50]} TON\n"
        f"• 100 Stars: {prices['prices'][100]} TON\n"
        f"• 500 Stars: {prices['prices'][500]} TON",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    await callback.answer()


@dp.callback_query(F.data == "buy_premium")
async def buy_premium_menu(callback: types.CallbackQuery):
    prices = await get_current_prices()
    await callback.message.edit_text(
        f"💎 *Выберите период Premium подписки:*\n\n"
        f"💰 *Цены:*\n"
        f"• 3 месяца: {prices['premium_prices'][3]} TON\n"
        f"• 6 месяцев: {prices['premium_prices'][6]} TON\n"
        f"• 12 месяцев: {prices['premium_prices'][12]} TON",
        reply_markup=get_premium_keyboard(prices),
        parse_mode="Markdown"
    )
    await callback.answer()


@dp.callback_query(F.data == "rates")
async def show_rates(callback: types.CallbackQuery):
    prices = await get_current_prices()
    await callback.message.answer(
        f"📊 *Текущие курсы:*\n\n"
        f"💰 *Рынок (Fragment):*\n"
        f"• 1 Star = {prices['usdt_per_star']:.6f} USDT\n"
        f"• 1 Star = {prices['ton_per_star_market']:.6f} TON\n\n"
        f"💎 *Наша цена (+{MARKUP_PERCENT}%):*\n"
        f"• 1 Star = {prices['ton_per_star_final']:.6f} TON\n\n"
        f"⭐ *Пакеты Stars:*\n"
        f"• 50 Stars: {prices['prices'][50]} TON\n"
        f"• 100 Stars: {prices['prices'][100]} TON\n"
        f"• 500 Stars: {prices['prices'][500]} TON\n\n"
        f"💎 *Premium:*\n"
        f"• 3 месяца: {prices['premium_prices'][3]} TON\n"
        f"• 6 месяцев: {prices['premium_prices'][6]} TON\n"
        f"• 12 месяцев: {prices['premium_prices'][12]} TON",
        parse_mode="Markdown"
    )
    await callback.answer()


@dp.callback_query(F.data == "my_balance")
async def check_my_balance(callback: types.CallbackQuery):
    try:
        balance_info = fragment_client.get_balance(seed=SEED)
        if isinstance(balance_info, dict):
            balance = balance_info.get('balance', 0)
        else:
            balance = balance_info
        await callback.message.answer(
            f"💰 *Ваш баланс TON:*\n`{balance} TON`",
            parse_mode="Markdown"
        )
    except Exception as e:
        await callback.message.answer(f"❌ Ошибка при проверке баланса: {e}")
    await callback.answer()


@dp.callback_query(F.data == "help")
async def show_help(callback: types.CallbackQuery):
    await callback.message.answer(
        "ℹ️ *Помощь*\n\n"
        "**Как купить Stars:**\n"
        "1. Нажмите «Купить Stars»\n"
        "2. Выберите количество (50/100/500)\n"
        "3. Оплатите по ссылке в Tonkeeper\n"
        "4. Нажмите «Проверить оплату»\n\n"
        "**Как купить Premium:**\n"
        "1. Нажмите «Купить Premium»\n"
        "2. Выберите период (3/6/12 месяцев)\n"
        "3. Оплатите по ссылке\n"
        "4. Нажмите «Проверить оплату»\n\n"
        "💰 *Все цены обновляются автоматически*\n"
        "📈 *Наценка:* 10%\n\n"
        "По вопросам: @ваша_поддержка",
        parse_mode="Markdown"
    )
    await callback.answer()


# ========== 5. ЛОГИКА ПОКУПКИ STARS ==========
@dp.callback_query(F.data.startswith("stars_"))
async def process_stars_payment(callback: types.CallbackQuery):
    amount = int(callback.data.split("_")[1])
    prices = await get_current_prices()
    price_ton = prices['prices'][amount]

    order_id = f"{callback.from_user.id}_{amount}_{int(asyncio.get_event_loop().time())}"
    pending_orders[order_id] = {
        "user_id": callback.from_user.id,
        "type": "stars",
        "amount": amount,
        "price_ton": price_ton,
        "username": callback.from_user.username
    }

    payment_link = f"ton://transfer/{MERCHANT_WALLET}?amount={price_ton}&text=Order_{order_id}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Оплатить в Tonkeeper", url=payment_link)],
        [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_{order_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="buy_stars")]
    ])

    await callback.message.edit_text(
        f"⭐ *Заказ на {amount} Stars*\n\n"
        f"💰 Сумма к оплате: *{price_ton} TON*\n"
        f"👤 Получатель: @{callback.from_user.username}\n\n"
        f"📱 *Как оплатить:*\n"
        f"1. Нажмите «Оплатить в Tonkeeper»\n"
        f"2. Подтвердите транзакцию\n"
        f"3. Нажмите «✅ Проверить оплату»\n\n"
        f"⏱ Счет действителен {PAYMENT_TIMEOUT // 60} минут.",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    await callback.answer()


# ========== 6. ЛОГИКА ПОКУПКИ PREMIUM ==========
@dp.callback_query(F.data.startswith("premium_"))
async def process_premium_payment(callback: types.CallbackQuery):
    duration = int(callback.data.split("_")[1])
    prices = await get_current_prices()
    price_ton = prices['premium_prices'][duration]

    order_id = f"{callback.from_user.id}_premium_{duration}_{int(asyncio.get_event_loop().time())}"
    pending_orders[order_id] = {
        "user_id": callback.from_user.id,
        "type": "premium",
        "duration": duration,
        "price_ton": price_ton,
        "username": callback.from_user.username
    }

    payment_link = f"ton://transfer/{MERCHANT_WALLET}?amount={price_ton}&text=Order_{order_id}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Оплатить в Tonkeeper", url=payment_link)],
        [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_{order_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="buy_premium")]
    ])

    await callback.message.edit_text(
        f"💎 *Заказ на Premium {duration} месяца*\n\n"
        f"💰 Сумма к оплате: *{price_ton} TON*\n"
        f"👤 Получатель: @{callback.from_user.username}\n\n"
        f"📱 Нажмите «Оплатить в Tonkeeper» и подтвердите транзакцию.\n\n"
        f"⏱ Счет действителен {PAYMENT_TIMEOUT // 60} минут.",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )
    await callback.answer()


# ========== 7. ПРОВЕРКА ОПЛАТЫ И ВЫДАЧА ТОВАРА ==========
@dp.callback_query(F.data.startswith("check_"))
async def check_payment(callback: types.CallbackQuery):
    order_id = callback.data.split("_")[1]
    order = pending_orders.get(order_id)

    if not order:
        await callback.answer("❌ Заказ не найден или уже обработан", show_alert=True)
        return

    # В реальном проекте здесь должен быть запрос к API платежной системы
    # Сейчас имитируем успешную проверку (замените на реальный API запрос)
    payment_received = True  # Допустим, оплата прошла

    if payment_received:
        try:
            if order['type'] == 'stars':
                result = fragment_client.buy_stars_without_kyc(
                    username=f"@{order['username']}",
                    amount=order['amount'],
                    seed=SEED
                )
                await callback.message.edit_text(
                    f"✅ *Оплата получена!*\n\n"
                    f"⭐ {order['amount']} Stars успешно отправлено @{order['username']}!\n"
                    f"🔗 Транзакция: {result.get('transaction_id', 'N/A')}\n\n"
                    f"Спасибо за покупку! 🎉",
                    parse_mode="Markdown"
                )
            else:
                result = fragment_client.buy_premium_without_kyc(
                    username=f"@{order['username']}",
                    duration=order['duration'],
                    fragment_cookies=FRAGMENT_COOKIES,
                    seed=SEED
                )
                await callback.message.edit_text(
                    f"✅ *Оплата получена!*\n\n"
                    f"💎 Premium на {order['duration']} месяца успешно отправлен @{order['username']}!\n"
                    f"🔗 Транзакция: {result.get('transaction_id', 'N/A')}\n\n"
                    f"Спасибо за покупку! 🎉",
                    parse_mode="Markdown"
                )

            # Уведомляем админа
            for admin_id in ADMIN_IDS:
                await bot.send_message(
                    admin_id,
                    f"🟢 *Продажа {order['type'].upper()}*\n"
                    f"👤 Пользователь: @{order['username']}\n"
                    f"📦 Детали: {order.get('amount', order.get('duration'))}\n"
                    f"💰 Сумма: {order['price_ton']} TON",
                    parse_mode="Markdown"
                )

            del pending_orders[order_id]

        except Exception as e:
            await callback.message.answer(f"❌ Ошибка при отправке: {e}")
    else:
        await callback.answer("⏳ Оплата еще не получена. Попробуйте позже.", show_alert=True)


# ========== 8. ЗАПУСК БОТА ==========
async def main():
    print("🤖 Бот запущен и готов к работе!")
    print(f"💰 Наценка: {MARKUP_PERCENT}%")
    print(f"💳 Кошелек для приема платежей: {MERCHANT_WALLET}")
    print(f"👑 Администраторы: {ADMIN_IDS}")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())