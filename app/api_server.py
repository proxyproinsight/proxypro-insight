#!/usr/bin/env python3
from flask import Flask, jsonify, request, send_from_directory
import sqlite3
import os

app = Flask(__name__)
DB_PATH = "data/reputation_cache.db"
DASHBOARD_PATH = os.path.join(os.path.dirname(__file__), "dashboard")

def query_db(sql, params=()):
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.route("/")
def dashboard():
    return send_from_directory(DASHBOARD_PATH, "dashboard.html")

@app.route("/proxies", methods=["GET"])
def get_all_proxies():
    return jsonify(query_db("SELECT * FROM proxies WHERE status='success'"))

@app.route("/fastest", methods=["GET"])
def get_fastest():
    limit = int(request.args.get("limit", 10))
    return jsonify(query_db(
        "SELECT proxy, response_time, dns_leak FROM proxies WHERE status='success' ORDER BY response_time ASC LIMIT ?",
        (limit,)
    ))

@app.route("/threats", methods=["GET"])
def get_threats():
    threshold = int(request.args.get("score", 50))
    return jsonify(query_db(
        "SELECT proxy, org, asn, threat_score FROM proxies WHERE threat_score >= ?",
        (threshold,)
    ))

@app.route("/summary", methods=["GET"])
def get_summary():
    rows = query_db("SELECT response_time, dns_leak, threat_score FROM proxies WHERE status='success'")
    total = len(rows)
    avg_latency = round(sum(r["response_time"] for r in rows) / total * 1000, 2) if total else 0
    leaks = sum(1 for r in rows if r["dns_leak"] == "leak")
    threats = sum(1 for r in rows if r["threat_score"] >= 50)
    return jsonify({
        "total": total,
        "average_latency_ms": avg_latency,
        "dns_leaks": leaks,
        "high_threat_proxies": threats
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
