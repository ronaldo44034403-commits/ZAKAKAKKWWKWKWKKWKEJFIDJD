import sqlite3
import threading
import time
from config import DB_PATH, TARIFFS, TARIFF_DAYS

_lock = threading.Lock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row


def _q(sql, args=(), one=False, commit=False):
    with _lock:
        cur = _conn.execute(sql, args)
        if commit:
            _conn.commit()
        if one:
            return cur.fetchone()
        return cur.fetchall() if not commit else cur


def init():
    with _lock:
        _conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY,
            username TEXT,
            name TEXT,
            role TEXT,
            tariff TEXT DEFAULT 'free',
            tariff_until INTEGER DEFAULT 0,
            profession TEXT
        );
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            profession TEXT,
            title TEXT,
            description TEXT,
            budget TEXT,
            status TEXT DEFAULT 'open',
            created INTEGER
        );
        CREATE TABLE IF NOT EXISTS responses(
            order_id INTEGER,
            executor_id INTEGER,
            created INTEGER,
            PRIMARY KEY(order_id, executor_id)
        );
        CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            tariff TEXT,
            amount REAL,
            comment TEXT,
            status TEXT DEFAULT 'pending',
            tx_hash TEXT UNIQUE,
            created INTEGER
        );
        """)
        _conn.commit()


# ---------- users ----------
def upsert_user(u):
    _q("""INSERT INTO users(id, username, name) VALUES(?,?,?)
          ON CONFLICT(id) DO UPDATE SET username=excluded.username, name=excluded.name""",
       (u.id, u.username, u.first_name), commit=True)


def get_user(uid):
    return _q("SELECT * FROM users WHERE id=?", (uid,), one=True)


def set_role(uid, role):
    _q("UPDATE users SET role=? WHERE id=?", (role, uid), commit=True)


def set_profession(uid, prof):
    _q("UPDATE users SET profession=? WHERE id=?", (prof, uid), commit=True)


def active_tariff(uid):
    """Возвращает ключ тарифа; если 30 дней прошли — тариф обнуляется до free."""
    u = get_user(uid)
    if not u:
        return "free"
    if u["tariff"] != "free" and u["tariff_until"] <= int(time.time()):
        _q("UPDATE users SET tariff='free', tariff_until=0 WHERE id=?", (uid,), commit=True)
        return "free"
    return u["tariff"]


def grant_tariff(uid, tariff):
    now = int(time.time())
    u = get_user(uid)
    base = now
    if u and u["tariff"] == tariff and u["tariff_until"] > now:
        base = u["tariff_until"]  # продление того же тарифа
    until = base + TARIFF_DAYS * 86400
    _q("UPDATE users SET tariff=?, tariff_until=? WHERE id=?", (tariff, until, uid), commit=True)
    return until


# ---------- orders ----------
def count_open_orders(uid):
    return _q("SELECT COUNT(*) c FROM orders WHERE customer_id=? AND status='open'", (uid,), one=True)["c"]


def create_order(uid, prof, title, desc, budget):
    cur = _q("INSERT INTO orders(customer_id, profession, title, description, budget, created) VALUES(?,?,?,?,?,?)",
             (uid, prof, title, desc, budget, int(time.time())), commit=True)
    return cur.lastrowid


def get_order(oid):
    return _q("SELECT * FROM orders WHERE id=?", (oid,), one=True)


def my_orders(uid):
    return _q("SELECT * FROM orders WHERE customer_id=? AND status='open' ORDER BY id DESC", (uid,))


def close_order(oid, uid):
    _q("UPDATE orders SET status='closed' WHERE id=? AND customer_id=?", (oid, uid), commit=True)


def catalog(prof, offset, limit=5):
    if prof:
        return _q("SELECT * FROM orders WHERE status='open' AND profession=? ORDER BY id DESC LIMIT ? OFFSET ?",
                  (prof, limit, offset))
    return _q("SELECT * FROM orders WHERE status='open' ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))


def add_response(oid, uid):
    try:
        _q("INSERT INTO responses(order_id, executor_id, created) VALUES(?,?,?)",
           (oid, uid, int(time.time())), commit=True)
        return True
    except sqlite3.IntegrityError:
        return False


def count_responses(oid):
    return _q("SELECT COUNT(*) c FROM responses WHERE order_id=?", (oid,), one=True)["c"]


# ---------- payments ----------
def create_payment(uid, tariff, amount):
    cur = _q("INSERT INTO payments(user_id, tariff, amount, comment, created) VALUES(?,?,?,?,?)",
             (uid, tariff, amount, "", int(time.time())), commit=True)
    pid = cur.lastrowid
    comment = f"ZAKAZUZ-{pid}"
    _q("UPDATE payments SET comment=? WHERE id=?", (comment, pid), commit=True)
    return pid, comment


def get_payment(pid):
    return _q("SELECT * FROM payments WHERE id=?", (pid,), one=True)


def mark_paid(pid, tx_hash):
    try:
        _q("UPDATE payments SET status='paid', tx_hash=? WHERE id=? AND status='pending'",
           (tx_hash, pid), commit=True)
        return True
    except sqlite3.IntegrityError:
        return False  # этот tx уже использован
