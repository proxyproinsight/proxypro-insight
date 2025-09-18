from dotenv import load_dotenv
load_dotenv()

import os
import telebot

# Load environment variables
TOKEN = os.getenv("TELEGRAM_TOKEN")
USER_ID = int(os.getenv("USER_ID", "0"))
NEON_MODE = os.getenv("NEON_MODE") == "true"

bot = telebot.TeleBot(TOKEN)

def send_proxy_result(proxy: dict):
    neon = "🌐" if NEON_MODE else ""
    msg = (
        f"{neon} <b>{proxy['ip']}:{proxy['port']}</b>\n"
        f"⚡ Latency: <code>{proxy['latency_ms']}ms</code>\n"
        f"📶 Speed: <code>{proxy['speed_bps']}bps</code>\n"
        f"🕵️‍♂️ DNS Leak: <code>{proxy['dns_leak']}</code>"
    )
    bot.send_message(USER_ID, msg, parse_mode="HTML")

def send_batch_summary(proxies: list):
    if not TOKEN or not USER_ID:
        print("❌ Telegram credentials missing")
        return

    neon = "🌐" if NEON_MODE else ""
    header = f"{neon} <b>ProxyPro Insight: Top Performers</b>\n\n"
    lines = []

    for p in proxies:
        line = (
            f"🟢 <b>{p['ip']}:{p['port']}</b> — "
            f"<code>{p['latency_ms']}ms</code> | "
            f"DNS: <code>{p['dns_leak']}</code>"
        )
        lines.append(line)

    message = header + "\n".join(lines)
    bot.send_message(USER_ID, message, parse_mode="HTML")
    print("📣 NEON batch summary sent")
