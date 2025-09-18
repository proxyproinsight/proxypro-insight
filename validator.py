#!/usr/bin/env python3
from dotenv import load_dotenv
load_dotenv()

import os
from app.mass_validator import run_validation as run_mass
from app.robust_validator import run_validation as run_robust
from app.geoip_enricher import enrich_geoip
from app.reputation_enricher import enrich_reputation
from app.proxy_classifier import classify_proxies
from app.export_csv import export_fastest
from app.send_summary import send_neon_summary

def main():
    print("🚀 ProxyPro Insight: Full Pipeline Initiated")
    print("=" * 60)

    # Step 1: Mass Validation
    print("\n🔍 Step 1: Mass Validation")
    mass_results = run_mass()

    # Step 2: Robust Validation
    print("\n🔍 Step 2: Robust Validation")
    robust_results = run_robust()

    # Step 3: GeoIP Enrichment
    print("\n🌍 Step 3: GeoIP Enrichment")
    enrich_geoip()

    # Step 4: Reputation Enrichment
    print("\n🧠 Step 4: Reputation Enrichment")
    enrich_reputation()

    # Step 5: Proxy Classification
    print("\n🏷️ Step 5: Proxy Classification")
    classify_proxies()

    # Step 6: Export Fastest Proxies
    print("\n📦 Step 6: Export Fastest Proxies")
    export_fastest()

    # Step 7: Telegram Summary
    print("\n📣 Step 7: Telegram Summary")
    send_neon_summary()

    print("\n✅ Full Pipeline Complete")

if __name__ == "__main__":
    main()
