#!/usr/bin/env python3
import aiohttp
import asyncio
import sqlite3
import time
from datetime import datetime
from tqdm import tqdm
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class HTTPValidator:
    def __init__(self):
        # Use HTTP test sites instead of HTTPS
        self.test_urls = [
            "http://httpbin.org/ip",           # Best for proxy testing
            "http://api.ipify.org",            # Simple IP response
            "http://icanhazip.com"             # Another good one
        ]
        self.timeout = 8
        self.max_concurrent = 100
        
    async def test_proxy(self, session, proxy_url):
        """Test a proxy with multiple HTTP endpoints"""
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
                        text = await response.text()
                        response_time = time.time() - start_time
                        
                        # Verify we got an IP address back
                        if any(char.isdigit() for char in text) and '.' in text:
                            return {
                                "proxy": proxy_url,
                                "status": "success", 
                                "response_time": round(response_time, 3),
                                "test_url": test_url,
                                "timestamp": datetime.now().isoformat(),
                                "response_text": text.strip()
                            }
            except aiohttp.ClientConnectorError as e:
                logger.debug(f"Connection error for {proxy_url}: {e}")
                continue  # Try next URL
            except aiohttp.ServerTimeoutError:
                logger.debug(f"Timeout for {proxy_url} on {test_url}")
                continue  # Try next URL
            except Exception as e:
                logger.debug(f"Other error for {proxy_url}: {e}")
                continue  # Try next URL
                
        return {
            "proxy": proxy_url,
            "status": "failed",
            "reason": "All test URLs failed",
            "timestamp": datetime.now().isoformat()
        }
    
    async def validate_batch(self, proxies):
        """Validate a batch of proxies"""
        connector = aiohttp.TCPConnector(
            limit=self.max_concurrent,
            ssl=False,
            force_close=False
        )
        
        async with aiohttp.ClientSession(connector=connector) as session:
            tasks = [self.test_proxy(session, proxy) for proxy in proxies]
            results = await asyncio.gather(*tasks)
            return results

def init_database():
    """Initialize the SQLite database"""
    conn = sqlite3.connect('data/reputation_cache.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS proxies (
            proxy TEXT PRIMARY KEY,
            status TEXT,
            reason TEXT,
            response_time REAL,
            test_url TEXT,
            timestamp TEXT,
            response_text TEXT
        )
    ''')
    
    conn.commit()
    conn.close()

def save_results(results):
    """Save results to database"""
    conn = sqlite3.connect('data/reputation_cache.db')
    cursor = conn.cursor()
    
    for result in results:
        cursor.execute('''
            INSERT OR REPLACE INTO proxies 
            (proxy, status, reason, response_time, test_url, timestamp, response_text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            result['proxy'],
            result['status'],
            result.get('reason', ''),
            result.get('response_time'),
            result.get('test_url', ''),
            result['timestamp'],
            result.get('response_text', '')
        ))
    
    conn.commit()
    conn.close()

async def main():
    """Main validation function"""
    print("🚀 Starting HTTP Proxy Validator")
    print("=" * 50)
    
    # Initialize database
    init_database()
    
    # Create validator
    validator = HTTPValidator()
    
    # Test proxies - using the ones from your logs
    test_proxies = [
        "http://172.67.79.154:80",
        "http://199.34.229.49:80",
        "http://172.67.176.35:80", 
        "http://104.16.242.118:80",
        "http://45.159.217.16:80",
        "http://5.10.245.47:80",
        "http://181.214.1.165:80",
        # Add some potentially working proxies
        "http://138.199.48.1:8443",
        "http://209.159.153.22:80",
        "http://8.219.97.248:80"
    ]
    
    print(f"🔍 Testing {len(test_proxies)} proxies...")
    print(f"📡 Test URLs: {validator.test_urls}")
    print(f"⏱️ Timeout: {validator.timeout}s")
    print(f"🔗 Concurrent: {validator.max_concurrent}")
    print("-" * 50)
    
    # Validate proxies
    results = await validator.validate_batch(test_proxies)
    
    # Save results
    save_results(results)
    
    # Print summary
    successful = [r for r in results if r['status'] == 'success']
    failed = [r for r in results if r['status'] == 'failed']
    
    print(f"\n📊 Validation Complete!")
    print(f"✅ Successful: {len(successful)}")
    print(f"❌ Failed: {len(failed)}")
    
    if successful:
        print(f"\n🚀 Working Proxies:")
        for result in successful:
            print(f"   {result['proxy']} - {result['response_time']}s - {result['response_text']}")
    else:
        print(f"\n🔍 All proxies failed. This could be due to:")
        print(f"   • Proxies are dead/offline")
        print(f"   • Network firewall blocking proxies")
        print(f"   • Proxies require authentication")
        print(f"   • Test sites are blocked in your region")
    
    # Show some failure reasons
    if failed:
        print(f"\n🔍 Common failure reasons:")
        reasons = {}
        for result in failed:
            reason = result.get('reason', 'Unknown')
            reasons[reason] = reasons.get(reason, 0) + 1
        
        for reason, count in reasons.items():
            print(f"   {reason}: {count} proxies")

if __name__ == "__main__":
    asyncio.run(main())
