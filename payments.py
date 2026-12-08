import requests
from config import TON_WALLET, TONCENTER_API_KEY


def find_payment(comment, amount_ton):
    """Ищет входящий перевод на кошелёк с нужным комментарием и суммой.
    Возвращает hash транзакции или None."""
    headers = {"X-API-Key": TONCENTER_API_KEY} if TONCENTER_API_KEY else {}
    try:
        r = requests.get(
            "https://toncenter.com/api/v2/getTransactions",
            params={"address": TON_WALLET, "limit": 50},
            headers=headers, timeout=15,
        )
        data = r.json()
    except Exception:
        return None
    if not data.get("ok"):
        return None
    need = int(round(amount_ton * 1e9))
    for tx in data.get("result", []):
        msg = tx.get("in_msg") or {}
        text = (msg.get("message") or "").strip()
        if text == comment and int(msg.get("value") or 0) >= need:
            return tx["transaction_id"]["hash"]
    return None
