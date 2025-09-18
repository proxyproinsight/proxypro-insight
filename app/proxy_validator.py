#!/usr/bin/env python3
import sqlite3
import requests
from datetime import datetime
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import threading
from telegram import send_proxy_result, send_batch_summary

PROXY_SOURCES = {
    "socks4": "https://proxifly.dev/api/proxylist/socks4.csv",
    "socks5": "https://proxifly.dev/api/proxylist/socks5.csv",
    "fyvri_socks4": "https://raw.githubusercontent.com/fyvri/fresh-proxy-list/main/socks4.csv",
    "fyvri_socks5": "https://raw.githubusercontent.com/fyvri/fresh-proxy-list/main/socks5.csv"
}

class SmartDB:
    def __init__(self, db_path="data/reputation_cache.db"):
        self.db_path = db_path
        self._create_table()
        self.local = threading.local()

    def _get_connection(self):
        if not hasattr(self.local, 'conn'):
            self.local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.local.conn.execute('PRAGMA journal_mode=WAL')
            self.local.conn.execute('PRAGMA synchronous=OFF')
        return self.local.conn

    def _create_table(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.executescript('''
            DROP TABLE IF EXISTS proxies;
            CREATE TABLE proxies (
                proxy TEXT PRIMARY KEY,
                status TEXT,
                reason TEXT,
                code INTEGER,
                response_time REAL,
                timestamp TEXT,
                last_checked TEXT,
                total_checks INTEGER,
                successful_checks INTEGER,
                success_rate REAL
            );
            CREATE INDEX IF NOT EXISTS idx_proxy ON proxies(proxy);
        ''')
        conn.commit()
        conn.close()

    def save_proxy_result(self, proxy_data):
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT total_checks, successful_checks FROM proxies WHERE proxy = ?", 
                          (proxy_data['proxy'],))
            existing = cursor.fetchone()
            total_checks = existing[0] + 1 if existing else 1
            successful_checks = existing[1] + (proxy_data['status'] == 'success') if existing else (proxy_data['status'] == 'success')
            success_rate = (successful_checks / total_checks) * 100
            cursor.execute('''
                INSERT OR REPLACE INTO proxies 
                (proxy, status, reason, code, response_time, timestamp, 
                 last_checked, total_checks, successful_checks, success_rate)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                proxy_data['proxy'],
                proxy_data['status'],
                proxy_data.get('reason', ''),
                proxy_data.get('code'),
                proxy_data.get('response_time'),
                proxy_data.get('timestamp', datetime.utcnow().isoformat()),
                datetime.utcnow().isoformat(),
                total_checks,
                successful_checks,
                success_rate
            ))
            conn.commit()
            print(f"✅ Saved: {proxy_data['proxy']} - {proxy_data['status']}")
            return True
        except Exception as e:
            print(f"❌ Error saving to DB: {e}")
            return False
        finally:
            cursor.close()

    def __del__(self):
        if hasattr(self.local, 'conn'):
            self.local.conn.close()

def extract_ip_port(proxy_url):
    parsed = urlparse(proxy_url)
    if parsed.netloc:
        netloc = parsed.netloc.split('@')[-1]
        if ':' in netloc:
            return netloc
    return proxy_url

def fetch_proxies():
    proxies = set()
    for name, url in PROXY_SOURCES.items():
        try:
            res = requests.get(url, timeout=10)
            for line in res.text.strip().splitlines()[1:]:
                ip, port = line.split(",")[:2]
                proxies.add(f"http://{ip}:{port}")
        except Exception as e:
            print(f"❌ Failed to fetch {name}: {e}")
    return sorted(proxies)

def validate_proxy(proxy_url, test_urls=None, timeout=5):
    test_urls = test_urls or [
        "http://httpbin.org/ip",
        "http://api.ipify.org",
        "http://icanhazip.com"
    ]
    proxies = {"http": proxy_url, "https": proxy_url}
    session = requests.Session()
    ip_pattern = re.compile(r'\d+\.\d+\.\d+\.\d+', re.ASCII)
    for test_url in test_urls:
        try:
            start_time = datetime.now().timestamp()
            response = session.get(test_url, proxies=proxies, timeout=timeout)
            if response.status_code == 200 and ip_pattern.search(response.text):
                return {
                    "proxy": proxy_url,
                    "status": "success",
                    "code": response.status_code,
                    "response_time": round(datetime.now().timestamp() - start_time, 3),
                    "timestamp": datetime.utcnow().isoformat(),
                    "test_url": test_url
                }
        except requests.exceptions.RequestException as e:
            return {
                "proxy": proxy_url,
                "status": "failed",
                "reason": str(e).split(':')[0],
                "timestamp": datetime.utcnow().isoformat()
            }
    return {
        "proxy": proxy_url,
        "status": "failed",
        "reason": "All test URLs failed",
        "timestamp": datetime.utcnow().isoformat()
    }

def validate_and_save(db, proxy):
    clean_proxy = extract_ip_port(proxy)
    print(f"🔍 Testing: {clean_proxy}")
    result = validate_proxy(proxy)
    db.save_proxy_result(result)
    print(f"   {'✅' if result['status'] == 'success' else '❌'} "
          f"{'Response time: ' + str(result['response_time']) + 's' if result['status'] == 'success' else 'Reason: ' + result.get('reason', 'Unknown error')}")
    return result

def run_validation():
    db = SmartDB()
    test_proxies = fetch_proxies()
    print(f"🚀 Starting validation of {len(test_proxies)} proxies...")
    print("=" * 50)
    successful_results = []
    with ThreadPoolExecutor(max_workers=100) as executor:
        futures = [executor.submit(validate_and_save, db, proxy) for proxy in test_proxies]
        for future in futures:
            result = future.result()
            if result["status"] == "success":
                successful_results.append(result)
    print(f"✅ Mass Validation Complete: {len(successful_results)} working proxies")
    return successful_results

if __name__ == "__main__":
    proxies = run_validation()
    top = sorted(proxies, key=lambda x: x["response_time"])[:10]
    for proxy in top:
        ip, port = extract_ip_port(proxy["proxy"]).split(":")
        send_proxy_result({
            "ip": ip,
            "port": port,
            "latency_ms": int(proxy["response_time"] * 1000),
            "speed_bps": 0,
            "dns_leak": "unknown"
        })
    send_batch_summary([
        {
            "ip": extract_ip_port(p["proxy"]).split(":")[0],
            "port": extract_ip_port(p["proxy"]).split(":")[1],
            "latency_ms": int(p["response_time"] * 1000),
            "dns_leak": "unknown"
        } for p in top
    ])
