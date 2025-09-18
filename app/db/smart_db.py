import aiosqlite
import time
import os

DB_PATH = "data/reputation_cache.db"

class SmartDB:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    async def init(self):
        print(f"🛠️ Initializing SmartDB at: {self.db_path}")
        if not os.path.exists(os.path.dirname(self.db_path)):
            print(f"📁 Creating missing directory: {os.path.dirname(self.db_path)}")
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS proxies (
                    ip TEXT,
                    port INTEGER,
                    latency_ms INTEGER,
                    speed_bps INTEGER,
                    threat_score INTEGER,
                    country TEXT,
                    state TEXT,
                    org TEXT,
                    status TEXT,
                    dns_leak TEXT,
                    fraud_score INTEGER,
                    ip_type TEXT,
                    timestamp INTEGER,
                    PRIMARY KEY (ip, port)
                )
            ''')
            await db.commit()
            print("✅ SmartDB initialized and extended schema ensured")

    async def save_proxy(self, proxy_info: dict):
        print(f"📦 Saving proxy to DB at: {self.db_path}")
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute('''
                    INSERT OR REPLACE INTO proxies (
                        ip, port, latency_ms, speed_bps, threat_score,
                        country, state, org, status,
                        dns_leak, fraud_score, ip_type, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    proxy_info['ip'],
                    proxy_info['port'],
                    proxy_info.get('latency_ms', 0),
                    proxy_info.get('speed_bps', 0),
                    proxy_info.get('threat_score', 0),
                    proxy_info.get('country', 'Unknown'),
                    proxy_info.get('state', 'Unknown'),
                    proxy_info.get('org', 'Unknown'),
                    proxy_info.get('status', 'active'),
                    proxy_info.get('dns_leak', 'unknown'),
                    proxy_info.get('fraud_score', 0),
                    proxy_info.get('ip_type', 'unknown'),
                    int(time.time())
                ))
                await db.commit()
                print(f"✅ Proxy {proxy_info['ip']}:{proxy_info['port']} saved")
        except Exception as e:
            print(f"❌ Failed to save proxy: {e}")

    # Alias for compatibility with scraper.py and bot.py
    async def upsert_proxy(self, proxy_info: dict):
        await self.save_proxy(proxy_info)


