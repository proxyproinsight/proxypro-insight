#!/usr/bin/env python3
import aiohttp
import asyncio
import sqlite3
import time
import csv
from datetime import datetime
import logging
from urllib.parse import urlparse
import sys
import os

# Fix import path for local execution
sys.path.append(os.path.dirname(__file__))
from telegram import send_proxy_result, send_batch_summary
from smart_enricher import enrich_smartdb  # Local import from app/

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class RobustValidator:
    def __init__(self):
        self.test_urls = [
            "http://api.ipify.org",
            "http://icanhazip.com",
            "http://checkip.amazonaws.com",
            "http://ident.me",
            "http://myexternalip.com/raw"
        ]
        self.timeout = 6
        self.max_concurrent = 50

    async def test_proxy(self, session, proxy_url):
        for test_url in self.test_urls:
            try:
                start_time = time.time()
                async with session.get(
                    test_url,
                    proxy=proxy_url,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                    ssl=False
                ) as response:
                    if response.status == 200:
                        text = (await response.text()).strip()
                        response_time = time.time() - start_time
                        if text and any(c.isdigit() for c in text) and '.' in text:
                            return {
                                "proxy": proxy_url,
                                "status": "success",
                                "response_time": round(response_time, 3),
                                "test_url": test_url,
                                "response_text": text,
                                "timestamp": datetime.now().isoformat()
                            }
            except Exception as e:
                logger.debug(f"Error testing {proxy_url} on {test_url}: {e}")
                continue
        return {
            "proxy": proxy_url,
            "status": "failed",
            "reason": "All test URLs failed or returned invalid response",
            "timestamp": datetime.now().isoformat()
        }

    async def validate_batch(self, proxies):
        connector = aiohttp.TCPConnector(limit=self.max_concurrent, ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            tasks = [self.test_proxy(session, proxy) for proxy in proxies]
            results = await asyncio.gather(*tasks)
            return results

def init_database():
    conn = sqlite3.connect('data/reputation_cache.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS proxies (
            proxy TEXT PRIMARY KEY,
            status TEXT,
            reason TEXT,
            response_time REAL,
            test_url TEXT,
            response_text TEXT,
            timestamp TEXT
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Database initialized")

def save_results(results):
    conn = sqlite3.connect('data/reputation_cache.db')
    cursor = conn.cursor()
    successful = 0
    for result in results:
        cursor.execute('''
            INSERT OR REPLACE INTO proxies 
            (proxy, status, reason, response_time, test_url, response_text, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            result['proxy'],
            result['status'],
            result.get('reason', ''),
            result.get('response_time'),
            result.get('test_url', ''),
            result.get('response_text', ''),
            result['timestamp']
        ))
        if result['status'] == 'success':
            successful += 1
    conn.commit()
    conn.close()
    return successful

def load_proxies():
    with open("data/proxies.txt", "r") as f:
        return [line.strip() for line in f if line.strip()]

def detect_dns_leak(proxy_ip):
    suspicious_ranges = ["8.8.", "1.1.", "9.9.", "208.67."]
    for prefix in suspicious_ranges:
        if proxy_ip.startswith(prefix):
            return "leak"
    return "clean"

def export_fastest_proxies(proxies):
    os.makedirs("data", exist_ok=True)
    with open("data/fastest_proxies.csv", "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=["ip", "port", "latency_ms", "dns_leak"])
        writer.writeheader()
        for p in proxies:
            writer.writerow(p)
    print("📦 Exported fastest proxies to data/fastest_proxies.csv")

async def test_direct_connection():
    print("🔍 Testing direct connection...")
    connector = aiohttp.TCPConnector(ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        for test_url in [
            "http://api.ipify.org",
            "http://icanhazip.com",
            "http://checkip.amazonaws.com"
        ]:
            try:
                async with session.get(test_url, timeout=10) as response:
                    text = (await response.text()).strip()
                    print(f"✅ {test_url}: {text}")
            except Exception as e:
                print(f"❌ {test_url}: {e}")

async def main():
    print("🚀 Starting Robust Proxy Validator")
    print("=" * 50)
    await test_direct_connection()
    print("-" * 50)
    init_database()

    validator = RobustValidator()
    test_proxies = load_proxies()

    print(f"🔍 Testing {len(test_proxies)} proxies...")
    print(f"📡 Using test URLs: {validator.test_urls[:3]}...")
    print(f"⏱️ Timeout: {validator.timeout}s")
    print("-" * 50)

    results = await validator.validate_batch(test_proxies)
    successful_count = save_results(results)

    enrich_smartdb()  # ✅ SmartDB enrichment

    print(f"\n📊 Validation Complete!")
    print(f"✅ Successful: {successful_count}/{len(test_proxies)}")

    top_proxies = []

    if successful_count > 0:
        print(f"\n🚀 Working Proxies:")
        conn = sqlite3.connect('data/reputation_cache.db')
        cursor = conn.cursor()
        cursor.execute("SELECT proxy, response_time, test_url FROM proxies WHERE status='success'")
        rows = cursor.fetchall()
        for proxy, response_time, test_url in rows:
            print(f"   {proxy} - {response_time}s via {test_url}")
            parsed = urlparse(proxy)
            ip_port = parsed.netloc.split('@')[-1] if parsed.netloc else proxy
            ip, port = ip_port.split(":") if ":" in ip_port else ("unknown", "unknown")
            dns_leak_status = detect_dns_leak(ip)
            proxy_data = {
                "ip": ip,
                "port": port,
                "latency_ms": int(float(response_time) * 1000),
                "speed_bps": 0,
                "dns_leak": dns_leak_status
            }
            send_proxy_result(proxy_data)
            top_proxies.append(proxy_data)
        conn.close()
        send_batch_summary(top_proxies)
        export_fastest_proxies(top_proxies)
    else:
        print("\n🔍 All proxies failed. Try with a larger list.")

def run_validation():
    return asyncio.run(main())

if __name__ == "__main__":
    run_validation()
