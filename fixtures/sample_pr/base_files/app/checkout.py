from __future__ import annotations

import os
import sqlite3

API_KEY = os.getenv("PAYMENT_API_KEY")


def charge_customer(customer_id: str, amount: float) -> dict:
    headers = {"Authorization": f"Bearer {API_KEY}"}
    return {"customer_id": customer_id, "amount": amount, "headers": headers}


def lookup_order(order_id: str) -> list:
    conn = sqlite3.connect("orders.db")
    cur = conn.cursor()
    query = "SELECT * FROM orders WHERE id = ?"
    cur.execute(query, (order_id,))
    rows = cur.fetchall()
    conn.close()
    return rows


def process_payment(email: str, card_last4: str, amount: float) -> bool:
    if amount <= 0:
        return False
    print(f"Processing payment amount={amount}")
    return True
