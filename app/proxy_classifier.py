#!/usr/bin/env python3
import sqlite3
import os
from dotenv import load_dotenv
load_dotenv()

DB_PATH = "data/reputation_cache.db"

def classify_proxies():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(proxies)")
    columns = [col[1] for col in cursor.fetchall()]
    if "classification" not in columns:
        cursor.execute("ALTER TABLE proxies ADD COLUMN classification TEXT")
    cursor.execute("SELECT proxy, org FROM proxies WHERE status='success'")
    rows = cursor.fetchall()
    classified = 0
    for proxy, org in rows:
        label = "unknown"
        if org:
            org_lower = org.lower()
            if "mobile" in org_lower or "lte" in org_lower:
                label = "mobile"
            elif "broadband" in org_lower or "isp" in org_lower:
                label = "residential"
            elif "datacenter" in org_lower or "cloud" in org_lower or "hosting" in org_lower:
                label = "datacenter"
            elif "business" in org_lower:
                label = "business"
        cursor.execute("UPDATE proxies SET classification=? WHERE proxy=?", (label, proxy))
        classified += 1
    conn.commit()
    conn.close()
    print(f"✅ Proxy classification complete: {classified} proxies labeled")

if __name__ == "__main__":
    classify_proxies()
