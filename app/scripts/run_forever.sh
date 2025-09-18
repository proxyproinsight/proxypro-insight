#!/bin/bash
echo "🔁 Starting hourly proxy validation loop..."

while true; do
  echo "⏰ $(date) — Running full pipeline"
  ./scripts/fetch_proxies.sh
  python3 proxy_validator.py
  python3 geo_enrich.py
  sleep 3600
done

