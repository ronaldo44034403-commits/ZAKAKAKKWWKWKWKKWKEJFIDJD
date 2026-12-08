import os

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "9093495529:AAFVX3fVVUsOrAS8pIfUZxfwVDOLkMLgZ1k").strip().strip("'\"").strip()
TON_WALLET = os.getenv("TON_WALLET", "UQB6JwfJy7S064pjFIb5fv05AyWmGWmOwCCnO49KXNg3st9q")
TONCENTER_API_KEY = os.getenv("TONCENTER_API_KEY", "")  # необязательно, но с ключом лимиты выше
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
DB_PATH = os.getenv("DB_PATH", "zakazuz.db")

TARIFF_DAYS = 30

# limit = сколько заказов может быть ОТКРЫТО одновременно
TARIFFS = {
    "free":    {"name": "Бесплатный", "limit": 3,  "price": 0.0},
    "vip":     {"name": "VIP",        "limit": 8,  "price": float(os.getenv("VIP_PRICE", "1"))},
    "premium": {"name": "Premium",    "limit": 15, "price": float(os.getenv("PREMIUM_PRICE", "3"))},
}

PROFESSIONS = [
    "Программист", "Менеджер", "Дизайнер", "Копирайтер",
    "Маркетолог", "Видеомонтажёр", "Переводчик", "Другое",
]
