import aiohttp
import asyncio
import sqlite3
import re
from datetime import datetime, timedelta
from pathlib import Path
from tqdm import tqdm
import logging
import signal
import sys
import time
from typing import List, Dict, Optional
import geoip2.database

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('data/validation.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ProductionDB:
    def __init__(self, db_path: str = "data/reputation_cache.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize database with optimized settings"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA synchronous=NORMAL')
            conn.execute('PRAGMA cache_size=-50000')  # 50MB cache
            conn.execute('PRAGMA temp_store=MEMORY')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS proxies (
                    proxy TEXT PRIMARY KEY,
                    status TEXT,
                    reason TEXT,
                    code INTEGER,
                    response_time REAL,
                    test_url TEXT,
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
            conn.execute('CREATE INDEX IF NOT EXISTS idx_status_checked ON proxies(status, last_checked)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_success_rate ON proxies(success_rate DESC)')
            conn.commit()

    def batch_save_results(self, results: List[Dict]):
        """Save results in a single transaction"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            try:
                for result in results:
                    cursor.execute("SELECT total_checks, successful_checks FROM proxies WHERE proxy = ?", 
                                 (result['proxy'],))
                    existing = cursor.fetchone()
                    total_checks = existing[0] + 1 if existing else 1
                    successful_checks = existing[1] + (1 if result['status'] == 'success' else 0) if existing else (1 if result['status'] == 'success' else 0)
                    success_rate = (successful_checks / total_checks) * 100
                    cursor.execute('''
                        INSERT OR REPLACE INTO proxies 
                        (proxy, status, reason, code, response_time, test_url, timestamp, country, city, org, 
                         classification, asn, last_checked, total_checks, successful_checks, success_rate)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        result['proxy'],
                        result['status'],
                        result.get('reason', ''),
                        result.get('code'),
                        result.get('response_time'),
                        result.get('test_url', ''),
                        result.get('timestamp'),
                        result.get('country', ''),
                        result.get('city', ''),
                        result.get('org', ''),
                        result.get('classification', 'unknown'),
                        result.get('asn', ''),
                        datetime.utcnow().isoformat(),
                        total_checks,
                        successful_checks,
                        success_rate
                    ))
                conn.commit()
            except Exception as e:
                logger.error(f"Database error: {e}")
                conn.rollback()

    def load_proxies_to_revalidate(self, hours_old: int = 24) -> List[str]:
        """Load proxies for re-validation"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            try:
                threshold = (datetime.utcnow() - timedelta(hours=hours_old)).isoformat()
                cursor.execute("SELECT proxy FROM proxies WHERE success_rate > 0 OR last_checked < ?",
                             (threshold,))
                return [row[0] for row in cursor.fetchall()]
            except Exception as e:
                logger.error(f"Error loading proxies to revalidate: {e}")
                return []

class EnhancedValidator:
    def __init__(self, db: ProductionDB, timeout: int = 2, max_concurrent: int = 800):
        self.db = db
        self.timeout = timeout
        self.max_concurrent = max_concurrent
        self.test_urls = [
            "http://httpbin.org/ip",
            "http://api.ipify.org",
            "http://icanhazip.com",
            "http://checkip.amazonaws.com",
            "http://ident.me",
            "http://myexternalip.com/raw",
            "http://wtfismyip.com/text"
        ]
        self.ip_pattern = re.compile(r'\d+\.\d+\.\d+\.\d+', re.ASCII)
        self.processed_count = 0
        self.successful_count = 0
        try:
            self.geoip_city = geoip2.database.Reader('GeoLite2-City.mmdb')
            self.geoip_asn = geoip2.database.Reader('GeoLite2-ASN.mmdb')
        except FileNotFoundError:
            logger.warning("GeoIP databases not found; skipping enrichment")
            self.geoip_city = self.geoip_asn = None

    def classify_proxy(self, proxy_data: Dict) -> str:
        """Classify proxy based on GeoIP data"""
        if proxy_data['status'] != 'success':
            return 'unknown'
        org = proxy_data.get('org', '').lower()
        asn = proxy_data.get('asn', '')
        datacenter_asns = {
            '174': 'Cogent', '16276': 'OVH', '14061': 'DigitalOcean', 
            '16509': 'Amazon', '14618': 'Amazon', '15169': 'Google'
        }
        residential_isps = {'comcast', 'verizon', 'at&t', 'charter', 'bt', 'telia', 'centurylink'}
        if asn in datacenter_asns or any(kw in org for kw in ['cloud', 'hosting', 'datacenter', 'server']):
            return 'datacenter'
        elif any(isp in org for isp in residential_isps):
            return 'residential'
        return 'unknown'

    async def validate_proxy(self, session: aiohttp.ClientSession, proxy: str) -> Dict:
        """Validate a single proxy with GeoIP enrichment and multiple test URLs"""
        start_time = time.time()
        proxy_ip = proxy.split('://')[-1].split(':')[0].split('@')[-1]
        for test_url in self.test_urls:
            try:
                async with session.get(
                    test_url,
                    proxy=proxy,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                    ssl=False
                ) as response:
                    if response.status == 200:
                        text = await response.text()
                        if self.ip_pattern.search(text):
                            geo_data = {'country': '', 'city': '', 'org': '', 'asn': ''}
                            if self.geoip_city and self.geoip_asn:
                                try:
                                    city_response = self.geoip_city.city(proxy_ip)
                                    geo_data['country'] = city_response.country.name or ''
                                    geo_data['city'] = city_response.city.name or ''
                                    geo_data['org'] = city_response.traits.network or ''
                                    asn_response = self.geoip_asn.asn(proxy_ip)
                                    geo_data['asn'] = str(asn_response.autonomous_system_number) or ''
                                except Exception as e:
                                    logger.warning(f"GeoIP lookup failed for {proxy_ip}: {e}")
                            result = {
                                "proxy": proxy,
                                "status": "success",
                                "code": response.status,
                                "response_time": round(time.time() - start_time, 3),
                                "test_url": test_url,
                                "timestamp": datetime.utcnow().isoformat(),
                                "country": geo_data['country'],
                                "city": geo_data['city'],
                                "org": geo_data['org'],
                                "asn": geo_data['asn'],
                                "classification": self.classify_proxy(geo_data | {"status": "success"})
                            }
                            self.successful_count += 1
                            return result
                    return {
                        "proxy": proxy,
                        "status": "failed",
                        "reason": f"Status: {response.status}",
                        "test_url": test_url,
                        "timestamp": datetime.utcnow().isoformat()
                    }
            except (aiohttp.ClientProxyConnectionError, aiohttp.ClientConnectorError) as e:
                return {
                    "proxy": proxy,
                    "status": "failed",
                    "reason": str(e).split(':')[0][:100],
                    "test_url": test_url,
                    "timestamp": datetime.utcnow().isoformat()
                }
            except (aiohttp.ServerTimeoutError, asyncio.TimeoutError):
                continue  # Try next test URL
            except Exception as e:
                return {
                    "proxy": proxy,
                    "status": "failed",
                    "reason": f"Error: {type(e).__name__}",
                    "test_url": test_url,
                    "timestamp": datetime.utcnow().isoformat()
                }
        return {
            "proxy": proxy,
            "status": "failed",
            "reason": "All test URLs failed",
            "test_url": "",
            "timestamp": datetime.utcnow().isoformat()
        }

    async def validate_batch(self, proxies: List[str]) -> List[Dict]:
        """Validate a batch of proxies concurrently"""
        connector = aiohttp.TCPConnector(limit=self.max_concurrent, ssl=False, force_close=False)
        async with aiohttp.ClientSession(connector=connector, trust_env=True) as session:
            tasks = [self.validate_proxy(session, proxy) for proxy in proxies]
            return [r for r in await asyncio.gather(*tasks, return_exceptions=True) if not isinstance(r, Exception)]

    def process_proxies(self, proxies: List[str], batch_size: int = 4000):
        """Process proxies in batches with progress tracking"""
        total_proxies = len(proxies)
        all_results = []
        logger.info(f"Starting validation of {total_proxies:,} proxies (timeout={self.timeout}s, concurrent={self.max_concurrent})")
        start_time = time.time()
        with tqdm(total=total_proxies, desc="🚀 Validating", unit="proxy", ncols=100) as pbar:
            for i in range(0, total_proxies, batch_size):
                batch_results = asyncio.run(self.validate_batch(proxies[i:i + batch_size]))
                self.db.batch_save_results(batch_results)
                all_results.extend(batch_results)
                pbar.set_postfix({
                    'success': f"{self.successful_count}/{self.processed_count}",
                    'rate': f"{(self.successful_count/self.processed_count*100):.1f}%"
                })
                pbar.update(len(batch_results))
                time.sleep(0.002)  # Minimal pause
        total_time = time.time() - start_time
        logger.info(f"Completed in {total_time:.1f}s ({total_proxies/total_time:.1f} proxies/s)")
        return all_results

    def __del__(self):
        """Close GeoIP databases"""
        if hasattr(self, 'geoip_city') and self.geoip_city:
            self.geoip_city.close()
        if hasattr(self, 'geoip_asn') and self.geoip_asn:
            self.geoip_asn.close()

def load_proxies_in_chunks(file_path: str, chunk_size: int = 100000):
    """Generator to load proxies in chunks"""
    file_path = Path(file_path)
    if not file_path.exists():
        logger.warning(f"Proxy file not found: {file_path}; using test proxies")
        yield [
            "http://138.199.48.1:8443",
            "http://209.159.153.22:80",
            "http://8.219.97.248:80",
            "http://20.205.61.143:80",
            "http://47.88.89.37:80",
            "http://165.225.112.77:10605",
            "http://138.199.48.1:8443"
        ]
        return
    with open(file_path, 'r') as f:
        chunk = []
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                if not line.startswith(('http://', 'https://')):
                    line = f"http://{line}"
                chunk.append(line)
                if len(chunk) >= chunk_size:
                    yield chunk
                    chunk = []
        if chunk:
            yield chunk

def analyze_results(results: List[Dict]):
    """Analyze and display validation results"""
    total = len(results)
    successful = sum(1 for r in results if r['status'] == 'success')
    print(f"\n📊 Results: {total:,} total, {successful:,} successful ({successful/total*100:.2f}%)")
    if successful:
        avg_time = sum(r['response_time'] for r in results if r['status'] == 'success') / successful
        fastest = sorted([r for r in results if r['status'] == 'success'], key=lambda x: x['response_time'])[:5]
        print(f"⏱️ Avg response time: {avg_time:.2f}s")
        print("\n🚀 Top 5 fastest proxies:")
        for i, proxy in enumerate(fastest, 1):
            print(f"   {i}. {proxy['proxy']} - {proxy['response_time']}s "
                  f"(Country: {proxy['country']}, Classification: {proxy['classification']}, Test URL: {proxy['test_url']})")

def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully"""
    print("\n🛑 Interrupted! Saving progress...")
    sys.exit(0)

if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    db = ProductionDB()
    validator = EnhancedValidator(db, timeout=2, max_concurrent=800)
    try:
        total_processed = 0
        all_results = []
        for proxy_chunk in load_proxies_in_chunks("proxies_cleaned.txt", chunk_size=100000):
            results = validator.process_proxies(proxy_chunk, batch_size=4000)
            all_results.extend(results)
            total_processed += len(proxy_chunk)
            print(f"✅ Processed {total_processed:,} proxies")
            successful = [r for r in results if r['status'] == 'success']
            if successful:
                Path("data").mkdir(exist_ok=True)
                with open("data/successful_proxies.txt", "a") as f:
                    for proxy in successful:
                        f.write(f"{proxy['proxy']},{proxy['response_time']},{proxy['test_url']}\n")
        analyze_results(all_results)
        if successful := [r for r in all_results if r['status'] == 'success']:
            Path("data").mkdir(exist_ok=True)
            with open("data/ranked_proxies.txt", "w") as f:
                for i, proxy in enumerate(sorted(successful, key=lambda x: x['response_time']), 1):
                    f.write(f"{i}. {proxy['proxy']} - {proxy['response_time']}s ({proxy['test_url']})\n")
            print(f"💾 Saved {len(successful)} working proxies to data/ranked_proxies.txt")
    except Exception as e:
        logger.error(f"Validation failed: {e}")
        raise
    finally:
        print(f"✅ Validation complete!")