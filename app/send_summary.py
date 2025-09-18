#!/usr/bin/env python3
import sqlite3
import os
from app.telegram import bot, USER_ID
from dotenv import load_dotenv
load_dotenv()

DB_PATH = "data/reputation_cache.db"

def send_neon_summary():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM proxies WHERE status='success'")
    total = cursor.fetchone()[0]
    cursor.execute("SELECT proxy, response_time, country, org FROM proxies WHERE status='success' ORDER BY response_time ASC LIMIT 5")
    top = cursor.fetchall()
    msg = f"🌐 <b>ProxyPro Insight Summary</b>\n"
    msg += f"✅ Working Proxies: <code>{total}</code>\n"
    msg += f"🚀 Top Performers:\n"
    for proxy, latency, country, org in top:
        msg += f"• <code>{proxy}</code> - {latency}s - {country or 'Unknown'} - {org or 'Unknown'}\n"
    bot.send_message(USER_ID, msg, parse_mode="HTML")
    conn.close()
    print("📣 Telegram summary sent")

if __name__ == "__main__":
    send_neon_summary()
