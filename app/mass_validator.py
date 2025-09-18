#!/usr/bin/env python3
import requests
import sqlite3
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import os

DB_PATH = "data/reputation_cache.db"
PROXY_LIST_PATH = "data/proxies.txt"
TIMEOUT = 4
MAX_WORKERS = 100

def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS proxies (
            proxy TEXT PRIMARY KEY,
            status TEXT,
            reason TEXT,
            response_time REAL,
            timestamp TEXT
        )
    ''')
    conn.commit()
    conn.close()

def load_proxies():
    if not os.path.exists(PROXY_LIST_PATH):
        print(f"❌ Proxy list not found at {PROXY_LIST_PATH}")
        return []
    with open(PROXY_LIST_PATH, "r") as f:
        return [line.strip() for line in f if line.strip()]

def validate_proxy(proxy_url):
    proxies = {"http": proxy_url, "https": proxy_url}
    try:
        start = datetime.now().timestamp()
        response = requests.head("http://example.com", proxies=proxies, timeout=TIMEOUT)
        if response.status_code < 500:
            return {
                "proxy": proxy_url,
                "status": "success",
                "response_time": round(datetime.now().timestamp() - start, 3),
                "timestamp": datetime.utcnow().isoformat()
            }
    except Exception as e:
        return {
            "proxy": proxy_url,
            "status": "failed",
            "reason": str(e).split(":")[0],
            "timestamp": datetime.utcnow().isoformat()
        }
    return {
        "proxy": proxy_url,
        "status": "failed",
        "reason": "Unknown error",
        "timestamp": datetime.utcnow().isoformat()
    }

def save_result(result):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO proxies 
        (proxy, status, reason, response_time, timestamp)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        result["proxy"],
        result["status"],
        result.get("reason", ""),
        result.get("response_time"),
        result["timestamp"]
    ))
    conn.commit()
    conn.close()

def run_validation():
    print("🚀 Mass Validator Started")
    init_database()
    proxies = load_proxies()
    if not proxies:
        print("⚠️ No proxies to validate.")
        return []

    print(f"🔍 Validating {len(proxies)} proxies with {MAX_WORKERS} workers...")
    successful = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        results = list(executor.map(validate_proxy, proxies))
        for result in results:
            save_result(result)
            if result["status"] == "success":
                successful.append(result)

    print(f"✅ Mass Validation Complete: {len(successful)} working proxies")
    return successful

if __name__ == "__main__":
    run_validation()
