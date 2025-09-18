#!/bin/bash
cd /Users/adeshrampersad/proxypro-insight || exit 1

echo "🚀 Starting ProxyPro Insight Full Pipeline"

# Step 1: Run validator
echo "🔍 Running proxy validator..."
python3 validator.py

# Step 2: Launch Flask API + dashboard (in background)
echo "🌐 Launching API server with dashboard..."
nohup python3 app/api_server.py > api.log 2>&1 &

# Step 3: Confirm endpoints
echo "✅ Dashboard: http://localhost:8080/"
echo "✅ API endpoints: /proxies /fastest /threats /summary"
echo "📣 Telegram alerts should be live if .env is configured"

# Step 4: Show top 5 fastest proxies
echo "📊 Top 5 fastest proxies:"
sqlite3 data/reputation_cache.db "SELECT proxy, response_time FROM proxies WHERE status='success' ORDER BY response_time ASC LIMIT 5;"

echo "✅ Pipeline Complete"

