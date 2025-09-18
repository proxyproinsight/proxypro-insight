# scraper.py — ProxyPro Insight NEON Edition

import os
import re
import time
import json
import asyncio
import requests
import geoip2.database
from datetime import datetime
from typing import List, Dict, Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from app.db.smart_db import SmartDB

db = SmartDB()

# 🌍 GeoIP Setup
GEOIP_DB_PATH = "GeoLite2-City.mmdb"
if not os.path.exists(GEOIP_DB_PATH):
    print(f"❌ GeoIP DB missing at {GEOIP_DB_PATH}. Attempting download...")
    try:
        url = "https://github.com/P3TERX/GeoLite.mmdb/releases/latest/download/GeoLite2-City.mmdb"
        r = requests.get(url, timeout=30)
        with open(GEOIP_DB_PATH, 'wb') as f:
            f.write(r.content)
        print("✅ GeoIP DB downloaded.")
    except Exception as e:
        print(f"❌ Failed to download GeoIP DB: {e}")
        exit(1)

geo_reader = geoip2.database.Reader(GEOIP_DB_PATH)

# 🧭 Proxy Sources
proxy_sources = {
    "http": [
        "https://www.proxyscan.io/download?type=http",
        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http",
        "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
        "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-http.txt",
        "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-http.txt",
        "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt"
    ],
    "socks4": [
        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks4",
        "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt",
        "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks4.txt"
    ],
    "socks5": [
        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5",
        "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",
        "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks5.txt"
    ]
}

# 🛠 Async Proxy Fetcher
async def fetch_proxies() -> List[Dict]:
    import aiohttp
    all_proxies = []

    async with aiohttp.ClientSession() as session:
        tasks = []
        for protocol, urls in proxy_sources.items():
            for url in urls:
                tasks.append(fetch_from_source(session, url, protocol))
        results = await asyncio.gather(*tasks, return_exceptions=True)

    for result in results:
        if isinstance(result, list):
            all_proxies.extend(result)
        elif isinstance(result, Exception):
            print(f"❌ Source error: {result}")

    return all_proxies

async def fetch_from_source(session, url: str, protocol: str) -> List[Dict]:
    try:
        async with session.get(url, timeout=10) as resp:
            text = await resp.text()
            matches = re.findall(r"\d{1,3}(?:\.\d{1,3}){3}:\d+", text)
            return [{"ip": ip.split(":")[0], "port": int(ip.split(":")[1]), "protocol": protocol, "source": url} for ip in matches]
    except Exception as e:
        print(f"❌ Failed to fetch from {url}: {e}")
        return []

# 🧪 Proxy Tester
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def test_proxy(proxy: Dict) -> Optional[Dict]:
    test_url = "https://www.google.com"
    proxy_url = f"{proxy['protocol']}://{proxy['ip']}:{proxy['port']}"
    start = time.time()

    try:
        proxies = {"http": proxy_url, "https": proxy_url}
        r = requests.get(test_url, proxies=proxies, timeout=5)
        r.raise_for_status()
        latency = int((time.time() - start) * 1000)

        try:
            geo = geo_reader.city(proxy['ip'])
            proxy.update({
                "city": geo.city.name or "Unknown",
                "country": geo.country.name or "Unknown",
                "region": geo.subdivisions.most_specific.name or "Unknown"
            })
        except geoip2.errors.AddressNotFoundError:
            proxy.update({"city": "Unknown", "country": "Unknown", "region": "Unknown"})

        proxy.update({
            "status": "alive",
            "latency_ms": latency,
            "last_check": datetime.utcnow().isoformat()
        })

        await db.upsert_proxy(proxy)
        return proxy

    except Exception as e:
        print(f"❌ Proxy failed: {proxy_url} — {e}")
        proxy.update({
            "status": "dead",
            "latency_ms": -1,
            "last_check": datetime.utcnow().isoformat()
        })
        await db.upsert_proxy(proxy)
        return None

# 🔁 Batch Processor
async def process_proxies_batch(proxies: List[Dict]) -> List[Dict]:
    tasks = [test_proxy(p) for p in proxies]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return [r for r in results if r and not isinstance(r, Exception)]

# 🧪 CLI Demo
if __name__ == "__main__":
    print("🚀 ProxyPro Insight — Batch Tester")
    asyncio.run(db.init())
    proxies = asyncio.run(fetch_proxies())
    print(f"🔍 Fetched {len(proxies)} proxies")

    if not proxies:
        print("⚠️ No proxies to test.")
        exit(0)

    tested = asyncio.run(process_proxies_batch(proxies[:20]))
    print(f"✅ Tested {len(tested)} proxies")

    summary = {}
    for p in tested:
        t = p.get("protocol", "unknown")
        summary[t] = summary.get(t, 0) + 1

    print("\n📈 Protocol Summary:")
    for k, v in summary.items():
        print(f"   {k.upper():<6}: {v}")

    print("\n🌟 Top Performers:")
    top = sorted(tested, key=lambda x: x.get("latency_ms", float("inf")))[:3]
    for i, p in enumerate(top, 1):
        print(f"   {i}. {p['ip']}:{p['port']} | {p['latency_ms']}ms | {p['country']}")
