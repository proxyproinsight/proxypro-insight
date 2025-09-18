#!/usr/bin/env python3
import sqlite3
import os
from dotenv import load_dotenv
load_dotenv()

DB_PATH = "data/reputation_cache.db"
BAD_ORGS = {"DigitalOcean", "M247", "Contabo", "OVH", "Hetzner"}

def enrich_reputation():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(proxies)")
    columns = [col[1] for col in cursor.fetchall()]
    if "reputation" not in columns:
        cursor.execute("ALTER TABLE proxies ADD COLUMN reputation TEXT")
    cursor.execute("SELECT proxy, org FROM proxies WHERE status='success'")
    rows = cursor.fetchall()
    enriched = 0
    for proxy, org in rows:
        reputation = "bad" if org and any(bad in org for bad in BAD_ORGS) else "good"
        cursor.execute("UPDATE proxies SET reputation=? WHERE proxy=?", (reputation, proxy))
        enriched += 1
    conn.commit()
    conn.close()
    print(f"✅ Reputation enrichment complete: {enriched} proxies tagged")

if __name__ == "__main__":
    enrich_reputation()
