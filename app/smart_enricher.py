#!/usr/bin/env python3
import sqlite3
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Known suspicious orgs and ASNs
SUSPICIOUS_ORGS = ["DigitalOcean", "OVH", "Hetzner", "M247", "Contabo", "Amazon AWS", "Linode", "Leaseweb"]
BAD_ASNS = [13335, 16276, 12876, 9009, 16509, 40021, 24940]

def enrich_smartdb():
    conn = sqlite3.connect("data/reputation_cache.db")
    cursor = conn.cursor()

    # Add columns if missing
    try:
        cursor.execute("ALTER TABLE proxies ADD COLUMN asn INTEGER")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE proxies ADD COLUMN threat_score INTEGER")
    except sqlite3.OperationalError:
        pass

    cursor.execute("SELECT proxy, org FROM proxies WHERE status='success'")
    rows = cursor.fetchall()

    enriched = 0
    for proxy, org in rows:
        asn = guess_asn_from_org(org)
        score = score_threat(asn, org)
        cursor.execute("UPDATE proxies SET asn=?, threat_score=? WHERE proxy=?", (asn, score, proxy))
        enriched += 1

    conn.commit()
    conn.close()
    logger.info(f"✅ SmartDB enrichment complete: {enriched} proxies updated")

def guess_asn_from_org(org):
    if not org:
        return 0
    org = org.lower()
    if "cloudflare" in org:
        return 13335
    if "ovh" in org:
        return 16276
    if "hetzner" in org:
        return 24940
    if "amazon" in org or "aws" in org:
        return 16509
    if "contabo" in org:
        return 40021
    if "m247" in org:
        return 9009
    if "linode" in org:
        return 63949
    if "leaseweb" in org:
        return 60781
    return 0

def score_threat(asn, org):
    score = 0
    if asn in BAD_ASNS:
        score += 50
    if org and any(susp in org for susp in SUSPICIOUS_ORGS):
        score += 50
    return score

if __name__ == "__main__":
    enrich_smartdb()
