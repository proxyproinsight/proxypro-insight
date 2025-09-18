#!/bin/bash
echo "🌐 Fetching fresh proxies..."

curl -s \
  https://proxifly.dev/api/proxylist/socks4.csv \
  https://proxifly.dev/api/proxylist/socks5.csv \
  https://raw.githubusercontent.com/fyvri/fresh-proxy-list/main/socks4.csv \
  https://raw.githubusercontent.com/fyvri/fresh-proxy-list/main/socks5.csv \
| awk -F, 'NR>1{print $1":"$2}' | sort -u > data/proxies.txt

echo "✅ Saved to data/proxies.txt"

