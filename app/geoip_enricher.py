#!/usr/bin/env python3
import sqlite3
import geoip2.database
import os
from urllib.parse import urlparse
from dotenv import load_dotenv
load_dotenv()

GEOIP_DB_PATH = os.getenv("GEOIP_DB_PATH", "GeoLite2-City.mmdb")
DB_PATH = "data/reputation_cache.db"

def extract_ip(proxy_url):
    parsed = urlparse(proxy_url)
    netloc = parsed.netloc.split('@')[-1] if parsed.netloc else proxy_url
    ip = netloc.split(":")[0]
    return ip

def enrich_geoip():
    if not os.path.exists(GEOIP_DB_PATH):
        print(f"❌ GeoIP database not found at {GEOIP_DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(proxies)")
    columns = [col[1] for col in cursor.fetchall()]
    if "country" not in columns:
        cursor.execute("ALTER TABLE proxies ADD COLUMN country TEXT")
        cursor.execute("ALTER TABLE proxies ADD COLUMN city TEXT")
        cursor.execute("ALTER TABLE proxies ADD COLUMN org TEXT")

    reader = geoip2.database.Reader(GEOIP_DB_PATH)

    cursor.execute("SELECT proxy FROM proxies WHERE status='success'")
    rows = cursor.fetchall()
    enriched = 0

    for (proxy_url,) in rows:
        ip = extract_ip(proxy_url)
        try:
            response = reader.city(ip)
            country = response.country.name or ""
            city = response.city.name or ""
            org = response.traits.organization or ""
            cursor.execute('''
                UPDATE proxies SET country=?, city=?, org=? WHERE proxy=?
            ''', (country, city, org, proxy_url))
            enriched += 1
        except Exception:
            continue

    conn.commit()
    conn.close()
    reader.close()
    print(f"✅ GeoIP enrichment complete: {enriched} proxies updated")

if __name__ == "__main__":
    enrich_geoip()
