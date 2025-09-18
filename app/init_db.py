import sqlite3
import os
from pathlib import Path

def init_database():
    # Create data directory if it doesn't exist
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    
    # Connect to SQLite database (will create if doesn't exist)
    db_path = data_dir / "reputation_cache.db"
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    # Create the proxies table with all enrichment fields
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS proxies (
        proxy TEXT PRIMARY KEY,
        status TEXT,
        reason TEXT,
        code INTEGER,
        response_time REAL,
        timestamp TEXT,
        country TEXT,
        city TEXT,
        org TEXT,
        classification TEXT,
        asn TEXT,
        last_checked TEXT,
        success_rate REAL DEFAULT 0,
        total_checks INTEGER DEFAULT 0,
        successful_checks INTEGER DEFAULT 0
    )
    ''')
    
    # Create index for faster queries
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_status ON proxies(status)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_country ON proxies(country)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_classification ON proxies(classification)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_last_checked ON proxies(last_checked)')
    
    conn.commit()
    conn.close()
    print(f"✅ Database initialized at {db_path}")
    print("✅ Schema created with enrichment fields ready for GeoIP and classification")

if __name__ == "__main__":
    init_database()
