# ZAKAZUZ — бот для заказов

Запуск (Termux):
    pip install -r requirements.txt
    export BOT_TOKEN="токен"
    python bot.py

Railway: загрузите папку, в Variables добавьте BOT_TOKEN (и при желании ADMIN_ID, VIP_PRICE, PREMIUM_PRICE).
Для сохранения базы на Railway подключите Volume и задайте DB_PATH=/data/zakazuz.db

Мини-сервер кода: кладёшь .py в папку scripts/.
- В боте (только ADMIN_ID): /run hello.py
- По HTTP: POST /run {"token":"RUN_TOKEN","file":"hello.py"}; GET / — список скриптов
