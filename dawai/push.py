"""Durable Expo deliveries with retries and provider receipt handling."""
import asyncio
import json
import logging
import os
from datetime import timedelta
from urllib.request import Request, urlopen

from . import db

LOG = logging.getLogger(__name__)
PUSH_GATEWAY = "https://exp.host/--/api/v2/push/"


def request(path, payload):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    access = os.getenv("EXPO_ACCESS_TOKEN")
    if access:
        headers["Authorization"] = "Bearer " + access
    req = Request(PUSH_GATEWAY + path, json.dumps(payload).encode(), headers)
    with urlopen(req, timeout=8) as response:
        return json.load(response)["data"]


def handle(delivery):
    if delivery["ticket"]:
        receipt = request("getReceipts", {"ids": [delivery["ticket"]]}).get(delivery["ticket"], {})
        return ("done" if receipt.get("status") == "ok" else
                receipt.get("details", {}).get("error", "retry"), delivery["ticket"])
    is_checkin = delivery["kind"] == "checkin"
    payload = {
        "to": delivery["token"], "title": "Dawai Saathi",
        "body": "A caregiver requested a check-in." if is_checkin else "Open the app to see a new caregiver alert.",
        "priority": "high" if delivery["kind"] == "urgent" else "default",
        "channelId": "dawai", "data": {"action": "checkin" if is_checkin else "alerts"},
    }
    ticket = request("send", payload)
    if ticket.get("status") == "ok" and ticket.get("id"):
        return "receipt", ticket["id"]
    return ticket.get("details", {}).get("error", "retry"), None


def process():
    with db.transaction() as conn:
        items = conn.execute(
            "SELECT * FROM deliveries WHERE state IN ('queued','receipt') AND next_at<=? ORDER BY id LIMIT 5",
            (db.stamp(),),
        ).fetchall()
    for item in items:
        try:
            state, ticket = handle(item)
        except (OSError, KeyError, ValueError):
            state, ticket = "retry", item["ticket"]
        attempts = item["attempts"] + 1
        with db.transaction(write=True) as conn:
            if state == "DeviceNotRegistered":
                conn.execute("DELETE FROM devices WHERE token=?", (item["token"],))
                continue
            if state == "receipt":
                attempts, delay = 0, 900
            elif state in ("retry", "MessageRateExceeded") and attempts < 5:
                state, delay = ("receipt" if ticket else "queued"), 30 * 2**attempts
            else:
                state, delay = ("done" if state == "done" else "failed"), 0
            conn.execute("UPDATE deliveries SET state=?,attempts=?,next_at=?,ticket=? WHERE id=?",
                         (state, attempts, (db.now() + timedelta(seconds=delay)).isoformat(), ticket, item["id"]))


async def worker():
    while True:
        try:
            await asyncio.to_thread(process)
        except Exception:
            LOG.exception("Notification queue processing failed")
        await asyncio.sleep(5)
