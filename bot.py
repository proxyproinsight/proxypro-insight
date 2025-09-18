# bot.py — ProxyPro Insight NEON Edition

import os
import logging
import asyncio
from typing import List, Dict, Optional
from datetime import datetime

import telebot
import pandas as pd
import aiosqlite

from app.scraper import fetch_proxies, test_proxy
from app.db.smart_db import SmartDB

# NEON Logging
logging.basicConfig(level=logging.INFO, format="🟢 %(asctime)s | %(levelname)-8s | %(message)s")
logger = logging.getLogger("ProxyProInsight")

# Environment Variables
try:
    TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
    USER_ID = int(os.getenv("USER_ID"))
    if not TELEGRAM_TOKEN:
        raise ValueError("Missing TELEGRAM_TOKEN")
except Exception as e:
    logger.error(f"❌ Environment error: {e}")
    exit(1)

# Telegram Bot
bot = telebot.TeleBot(TELEGRAM_TOKEN)

# Global State
proxy_data: List[Dict] = []
last_scan_timestamp: Optional[datetime] = None
db = SmartDB()

# Proxy Scanner
async def test_and_update_proxies():
    global proxy_data, last_scan_timestamp
    await db.init()

    logger.info("🚀 Starting proxy scan...")
    raw_proxies = await fetch_proxies()
    logger.info(f"📥 Fetched {len(raw_proxies)} raw proxies.")

    tasks = [test_proxy(p) for p in raw_proxies]
    results = await asyncio.gather(*tasks)

    tested = []
    for result in results:
        if result:
            tested.append(result)
            await db.upsert_proxy(result)

    proxy_data = tested
    last_scan_timestamp = datetime.utcnow()
    logger.info(f"✅ Scan complete. {len(proxy_data)} working proxies.")
    return len(proxy_data)

# /start
@bot.message_handler(commands=['start'])
def handle_start(message):
    if message.chat.id != USER_ID:
        return
    bot.send_message(message.chat.id, """
🟢 *ProxyPro Insight is glowing!*

Your personal proxy intelligence bot is online.

Commands:
/scan — Scan and test fresh proxies.
/stats — View current proxy stats.
/download — Export working proxies as CSV.
/filter key=value — Filter proxies (e.g. `/filter country=US`)
""", parse_mode='Markdown')

# /scan
@bot.message_handler(commands=['scan'])
def handle_scan(message):
    if message.chat.id != USER_ID:
        return
    bot.send_message(message.chat.id, "⏳ Scanning proxies... This may take a minute.")
    count = asyncio.run(test_and_update_proxies())
    bot.send_message(message.chat.id, f"✅ Scan complete! Found *{count}* working proxies.", parse_mode='Markdown')

# /stats
@bot.message_handler(commands=['stats'])
def handle_stats(message):
    if message.chat.id != USER_ID:
        return
    if not proxy_data:
        bot.send_message(message.chat.id, "📊 No proxy data yet. Run `/scan` first.")
        return
    last_scan = last_scan_timestamp.strftime("%Y-%m-%d %H:%M:%S UTC") if last_scan_timestamp else "N/A"
    bot.send_message(message.chat.id, f"""
📊 *Proxy Stats*
- Alive Proxies: *{len(proxy_data)}*
- Last Scan: *{last_scan}*
""", parse_mode='Markdown')

# /download
@bot.message_handler(commands=['download'])
def handle_download(message):
    if message.chat.id != USER_ID:
        return
    if not proxy_data:
        bot.send_message(message.chat.id, "📁 No proxy data available. Run `/scan` first.")
        return
    try:
        filename = "proxies.csv"
        df = pd.DataFrame(proxy_data)
        df.to_csv(filename, index=False)
        with open(filename, "rb") as f:
            bot.send_document(message.chat.id, f, caption="✅ Your proxies are ready!")
        os.remove(filename)
    except Exception as e:
        logger.error(f"CSV error: {e}")
        bot.send_message(message.chat.id, "❌ Error generating CSV.")

# /filter
@bot.message_handler(commands=['filter'])
def handle_filter(message):
    if message.chat.id != USER_ID:
        return
    try:
        args = message.text.split(maxsplit=1)
        if len(args) < 2 or "=" not in args[1]:
            bot.send_message(message.chat.id, "❌ Format: `/filter key=value`", parse_mode='Markdown')
            return
        key, value = args[1].split("=", 1)
        filtered = [p for p in proxy_data if p.get(key) and str(p.get(key)).lower() == value.lower()]
        if not filtered:
            bot.send_message(message.chat.id, f"🔍 No proxies matched `{key}={value}`.")
            return
        filename = f"filtered_{key}_{value}.csv"
        df = pd.DataFrame(filtered)
        df.to_csv(filename, index=False)
        with open(filename, "rb") as f:
            bot.send_document(message.chat.id, f, caption=f"✅ Filtered Proxies: {len(filtered)} results")
        os.remove(filename)
    except Exception as e:
        logger.error(f"Filter error: {e}")
        bot.send_message(message.chat.id, "❌ Error during filtering.")

# Launch Bot
if __name__ == '__main__':
    logger.info("🟢 ProxyPro Insight bot is live.")
    bot.polling()
