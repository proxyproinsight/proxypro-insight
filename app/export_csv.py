#!/usr/bin/env python3
import sqlite3
import csv
import os

DB_PATH = "data/reputation_cache.db"
EXPORT_PATH = "data/fastest_proxies.csv"

def export_fastest():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT proxy, response_time, country, city, org, reputation, classification
        FROM proxies
        WHERE status='success'
        ORDER BY response_time ASC
        LIMIT 100
    ''')
    rows = cursor.fetchall()
    with open(EXPORT_PATH, "w", newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["Proxy", "Latency", "Country", "City", "Org", "Reputation", "Classification"])
        writer.writerows(rows)
    conn.close()
    print(f"✅ Exported {len(rows)} fastest proxies to {EXPORT_PATH}")

if __name__ == "__main__":
    export_fastest()
