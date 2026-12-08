import html
import time
from datetime import datetime

import telebot
from telebot import types

import db
import server
from config import (BOT_TOKEN, TON_WALLET, ADMIN_ID, TARIFFS, TARIFF_DAYS, PROFESSIONS)
from payments import find_payment

if ":" not in BOT_TOKEN:
    raise SystemExit(
        "BOT_TOKEN не задан или неверный (нет двоеточия). "
        "На Render: Environment -> BOT_TOKEN = 123456789:AAH... (без кавычек и пробелов)"
    )

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
esc = html.escape

# ---------- кнопки меню ----------
B_CUSTOMER = "👤 Заказчик"
B_EXECUTOR = "🛠 Исполнитель"
B_NEW = "➕ Создать заказ"
B_MY = "📋 Мои заказы"
B_TARIFF = "💎 Тариф"
B_CATALOG = "📂 Каталог заказов"
B_PROF = "🎯 Моя профессия"
B_SWITCH = "🔄 Сменить роль"
ALL_BUTTONS = {B_CUSTOMER, B_EXECUTOR, B_NEW, B_MY, B_TARIFF, B_CATALOG, B_PROF, B_SWITCH}


def role_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(B_CUSTOMER, B_EXECUTOR)
    return kb


def customer_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(B_NEW, B_MY)
    kb.row(B_TARIFF, B_SWITCH)
    return kb


def executor_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(B_CATALOG, B_PROF)
    kb.row(B_SWITCH)
    return kb


def prof_kb(prefix, with_all=False):
    kb = types.InlineKeyboardMarkup(row_width=2)
    btns = [types.InlineKeyboardButton(p, callback_data=f"{prefix}:{i}") for i, p in enumerate(PROFESSIONS)]
    kb.add(*btns)
    if with_all:
        kb.add(types.InlineKeyboardButton("📦 Все профессии", callback_data=f"{prefix}:all"))
    return kb


def fmt_date(ts):
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")


# ---------- /start ----------
@bot.message_handler(commands=["start"])
def start(m):
    db.upsert_user(m.from_user)
    bot.send_message(
        m.chat.id,
        "Здравствуйте! Добро пожаловать в <b>ZAKAZUZ</b> 👋\n\nВыберите, кем вы будете:",
        reply_markup=role_kb(),
    )


@bot.message_handler(func=lambda m: m.text == B_SWITCH)
def switch(m):
    db.upsert_user(m.from_user)
    bot.send_message(m.chat.id, "Выберите, кем вы будете:", reply_markup=role_kb())


@bot.message_handler(func=lambda m: m.text == B_CUSTOMER)
def pick_customer(m):
    db.upsert_user(m.from_user)
    db.set_role(m.from_user.id, "customer")
    bot.send_message(m.chat.id, "Вы <b>Заказчик</b>. Создавайте заказы и находите исполнителей 👇",
                     reply_markup=customer_kb())


@bot.message_handler(func=lambda m: m.text == B_EXECUTOR)
def pick_executor(m):
    db.upsert_user(m.from_user)
    db.set_role(m.from_user.id, "executor")
    bot.send_message(m.chat.id,
                     "Вы <b>Исполнитель</b>. Выберите свою профессию, затем смотрите каталог заказов 👇",
                     reply_markup=executor_kb())
    bot.send_message(m.chat.id, "🎯 Кто вы по профессии?", reply_markup=prof_kb("myprof"))


# ---------- ЗАКАЗЧИК: тариф ----------
@bot.message_handler(func=lambda m: m.text == B_TARIFF)
def tariff_menu(m):
    uid = m.from_user.id
    db.upsert_user(m.from_user)
    key = db.active_tariff(uid)
    t = TARIFFS[key]
    u = db.get_user(uid)
    used = db.count_open_orders(uid)
    text = f"💎 <b>Ваш тариф: {t['name']}</b>\n"
    if key != "free":
        text += f"Действует до: {fmt_date(u['tariff_until'])}\n"
    text += f"Открытых заказов: {used} из {t['limit']}\n\n<b>Тарифы</b> (на {TARIFF_DAYS} дней):\n"
    for k, v in TARIFFS.items():
        price = "бесплатно" if v["price"] == 0 else f"{v['price']:g} TON"
        text += f"• {v['name']} — до {v['limit']} заказов одновременно — {price}\n"
    kb = types.InlineKeyboardMarkup()
    for k in ("vip", "premium"):
        v = TARIFFS[k]
        kb.add(types.InlineKeyboardButton(f"Купить {v['name']} — {v['price']:g} TON", callback_data=f"buy:{k}"))
    bot.send_message(m.chat.id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("buy:"))
def buy(c):
    key = c.data.split(":")[1]
    if key not in TARIFFS or key == "free":
        return bot.answer_callback_query(c.id)
    t = TARIFFS[key]
    pid, comment = db.create_payment(c.from_user.id, key, t["price"])
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✅ Проверить оплату", callback_data=f"pay:{pid}"))
    bot.send_message(
        c.message.chat.id,
        f"💳 <b>Оплата тарифа {t['name']}</b>\n\n"
        f"Отправьте <b>{t['price']:g} TON</b> на кошелёк:\n<code>{TON_WALLET}</code>\n\n"
        f"⚠️ Обязательно укажите комментарий к переводу:\n<code>{comment}</code>\n\n"
        f"После перевода нажмите «Проверить оплату» (транзакция может появиться через 10–60 секунд).",
        reply_markup=kb,
    )
    bot.answer_callback_query(c.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("pay:"))
def check_pay(c):
    pid = int(c.data.split(":")[1])
    p = db.get_payment(pid)
    if not p or p["user_id"] != c.from_user.id:
        return bot.answer_callback_query(c.id, "Платёж не найден")
    if p["status"] == "paid":
        return bot.answer_callback_query(c.id, "Этот платёж уже засчитан ✅", show_alert=True)
    tx = find_payment(p["comment"], p["amount"])
    if not tx:
        return bot.answer_callback_query(
            c.id, "Платёж пока не найден. Проверьте сумму и комментарий и попробуйте через минуту.",
            show_alert=True)
    if not db.mark_paid(pid, tx):
        return bot.answer_callback_query(c.id, "Эта транзакция уже использована", show_alert=True)
    until = db.grant_tariff(p["user_id"], p["tariff"])
    bot.answer_callback_query(c.id, "Оплата получена!")
    bot.send_message(
        c.message.chat.id,
        f"🎉 Оплата получена! Тариф <b>{TARIFFS[p['tariff']]['name']}</b> активирован до {fmt_date(until)}.\n"
        f"Лимит: до {TARIFFS[p['tariff']]['limit']} заказов одновременно.",
    )


# ---------- ЗАКАЗЧИК: создание заказа ----------
drafts = {}


@bot.message_handler(func=lambda m: m.text == B_NEW)
def new_order(m):
    uid = m.from_user.id
    key = db.active_tariff(uid)
    limit = TARIFFS[key]["limit"]
    if db.count_open_orders(uid) >= limit:
        return bot.send_message(
            m.chat.id,
            f"❌ Достигнут лимит открытых заказов на тарифе «{TARIFFS[key]['name']}» ({limit}).\n"
            f"Закройте старый заказ или повысите тариф в разделе «{B_TARIFF}».")
    bot.send_message(m.chat.id, "Кого вы ищете? Выберите профессию:", reply_markup=prof_kb("np"))


@bot.callback_query_handler(func=lambda c: c.data.startswith("np:"))
def np_chosen(c):
    prof = PROFESSIONS[int(c.data.split(":")[1])]
    drafts[c.from_user.id] = {"prof": prof}
    bot.answer_callback_query(c.id)
    msg = bot.send_message(c.message.chat.id, f"Профессия: <b>{prof}</b>\n\n✏️ Введите <b>название</b> заказа:")
    bot.register_next_step_handler(msg, step_title)


def _cancelled(m):
    if not m.text or m.text.startswith("/") or m.text in ALL_BUTTONS:
        drafts.pop(m.from_user.id, None)
        bot.send_message(m.chat.id, "Создание заказа отменено.")
        return True
    return False


def step_title(m):
    if _cancelled(m):
        return
    drafts[m.from_user.id]["title"] = m.text[:100]
    msg = bot.send_message(m.chat.id, "📝 Опишите задачу подробно:")
    bot.register_next_step_handler(msg, step_desc)


def step_desc(m):
    if _cancelled(m):
        return
    drafts[m.from_user.id]["desc"] = m.text[:1500]
    msg = bot.send_message(m.chat.id, "💰 Укажите бюджет (например: 5000 ₽ или «договорная»):")
    bot.register_next_step_handler(msg, step_budget)


def step_budget(m):
    if _cancelled(m):
        return
    uid = m.from_user.id
    d = drafts.pop(uid)
    key = db.active_tariff(uid)
    if db.count_open_orders(uid) >= TARIFFS[key]["limit"]:
        return bot.send_message(m.chat.id, "❌ Лимит заказов исчерпан.")
    oid = db.create_order(uid, d["prof"], d["title"], d["desc"], m.text[:50])
    bot.send_message(m.chat.id, f"✅ Заказ <b>#{oid}</b> опубликован! Исполнители смогут его увидеть в каталоге.",
                     reply_markup=customer_kb())


@bot.message_handler(func=lambda m: m.text == B_MY)
def my_orders(m):
    orders = db.my_orders(m.from_user.id)
    if not orders:
        return bot.send_message(m.chat.id, "У вас нет открытых заказов.")
    for o in orders:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("🔒 Закрыть заказ", callback_data=f"close:{o['id']}"))
        bot.send_message(
            m.chat.id,
            f"<b>#{o['id']} {esc(o['title'])}</b>\n🏷 {o['profession']} | 💰 {esc(o['budget'])}\n"
            f"{esc(o['description'])}\n\n👥 Откликов: {db.count_responses(o['id'])}",
            reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("close:"))
def close(c):
    db.close_order(int(c.data.split(":")[1]), c.from_user.id)
    bot.answer_callback_query(c.id, "Заказ закрыт")
    bot.edit_message_reply_markup(c.message.chat.id, c.message.message_id, reply_markup=None)
    bot.send_message(c.message.chat.id, "🔒 Заказ закрыт.")


# ---------- ИСПОЛНИТЕЛЬ ----------
@bot.message_handler(func=lambda m: m.text == B_PROF)
def my_prof(m):
    bot.send_message(m.chat.id, "🎯 Кто вы по профессии?", reply_markup=prof_kb("myprof"))


@bot.callback_query_handler(func=lambda c: c.data.startswith("myprof:"))
def myprof_chosen(c):
    prof = PROFESSIONS[int(c.data.split(":")[1])]
    db.upsert_user(c.from_user)
    db.set_profession(c.from_user.id, prof)
    bot.answer_callback_query(c.id, f"Профессия: {prof}")
    bot.send_message(c.message.chat.id, f"✅ Ваша профессия: <b>{prof}</b>")


@bot.message_handler(func=lambda m: m.text == B_CATALOG)
def catalog_menu(m):
    bot.send_message(m.chat.id, "📂 Выберите категорию заказов:", reply_markup=prof_kb("cat", with_all=True))


def show_catalog(chat_id, token, offset):
    prof = None if token == "all" else PROFESSIONS[int(token)]
    orders = db.catalog(prof, offset)
    if not orders:
        return bot.send_message(chat_id, "Заказов больше нет." if offset else "В этой категории пока нет заказов.")
    for o in orders:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("✋ Откликнуться", callback_data=f"resp:{o['id']}"))
        bot.send_message(
            chat_id,
            f"<b>#{o['id']} {esc(o['title'])}</b>\n🏷 {o['profession']} | 💰 {esc(o['budget'])}\n\n{esc(o['description'])}",
            reply_markup=kb)
    if len(orders) == 5:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("➡️ Показать ещё", callback_data=f"catp:{token}:{offset + 5}"))
        bot.send_message(chat_id, "—", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("cat:"))
def cat(c):
    bot.answer_callback_query(c.id)
    show_catalog(c.message.chat.id, c.data.split(":")[1], 0)


@bot.callback_query_handler(func=lambda c: c.data.startswith("catp:"))
def catp(c):
    _, token, off = c.data.split(":")
    bot.answer_callback_query(c.id)
    show_catalog(c.message.chat.id, token, int(off))


@bot.callback_query_handler(func=lambda c: c.data.startswith("resp:"))
def respond(c):
    oid = int(c.data.split(":")[1])
    o = db.get_order(oid)
    if not o or o["status"] != "open":
        return bot.answer_callback_query(c.id, "Заказ уже закрыт", show_alert=True)
    if o["customer_id"] == c.from_user.id:
        return bot.answer_callback_query(c.id, "Это ваш заказ 🙂", show_alert=True)
    db.upsert_user(c.from_user)
    if not db.add_response(oid, c.from_user.id):
        return bot.answer_callback_query(c.id, "Вы уже откликались на этот заказ", show_alert=True)
    u = db.get_user(c.from_user.id)
    who = f"@{u['username']}" if u["username"] else f'<a href="tg://user?id={u["id"]}">{esc(u["name"] or "Исполнитель")}</a>'
    try:
        bot.send_message(
            o["customer_id"],
            f"🔔 На заказ <b>#{oid} {esc(o['title'])}</b> откликнулся исполнитель:\n"
            f"{who}\n🎯 Профессия: {u['profession'] or 'не указана'}")
    except Exception:
        pass
    bot.answer_callback_query(c.id, "Отклик отправлен заказчику ✅", show_alert=True)


# ---------- админ ----------
@bot.message_handler(commands=["grant"])
def grant(m):
    if m.from_user.id != ADMIN_ID:
        return
    try:
        _, uid, tariff = m.text.split()
        until = db.grant_tariff(int(uid), tariff)
        bot.reply_to(m, f"Выдан {tariff} до {fmt_date(until)}")
    except Exception:
        bot.reply_to(m, "Формат: /grant <user_id> <vip|premium>")


@bot.message_handler(commands=["run"])
def run_cmd(m):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        return bot.reply_to(m, "Формат: /run файл.py (из папки scripts/)")
    bot.reply_to(m, "<pre>" + esc(server.run_script(parts[1])) + "</pre>")


if __name__ == "__main__":
    db.init()
    server.start()  # мини-сервер: слушает $PORT, GET / отвечает ok, POST /run запускает scripts/*.py
    print("ZAKAZUZ запущен")
    bot.infinity_polling(skip_pending=True)
