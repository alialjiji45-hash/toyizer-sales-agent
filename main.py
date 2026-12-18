
import os
import time
import sqlite3
import threading
import logging
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify

# =========================
# TOYIZER SALES AGENT
# =========================

DOMAIN = "Toyizer.com"
MIN_PRICE = 350
SEARCH_INTERVAL = 6 * 60 * 60

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")

DB_PATH = os.getenv("DB_PATH", "toyizer.db")

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

lock = threading.Lock()
last_search = None
last_error = None

QUERIES = [
    "startups seeking brandable domain names",
    "companies launching new brands and businesses",
    "businesses looking for short memorable domain names",
    "startup founders discussing domain name purchases",
    "companies seeking a new company name"
]


def initialize_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                url TEXT UNIQUE,
                description TEXT,
                query TEXT,
                discovered_at TEXT,
                sales_message TEXT
            )
        """)
        conn.commit()


def make_sales_message(title, description):
    return f"""
Subject: Premium Domain Opportunity - {DOMAIN}

Hello,

I noticed your business and thought
{DOMAIN} could be a valuable brand asset
for your company.

Toyizer.com is a memorable domain name
available for acquisition.

Asking price: ${MIN_PRICE} USD.

If you are interested, please reply
to discuss the opportunity.

Best regards,
Toyizer Domain Sales
""".strip()


def search_buyers():
    global last_search, last_error

    if not TAVILY_API_KEY:
        last_error = "Missing TAVILY_API_KEY"
        logging.error(last_error)
        return

    if not lock.acquire(blocking=False):
        return

    try:
        logging.info("Starting Toyizer buyer research")

        for query in QUERIES:
            response = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": TAVILY_API_KEY,
                    "query": query,
                    "search_depth": "basic",
                    "topic": "general",
                    "max_results": 5
                },
                timeout=30
            )

            response.raise_for_status()
            results = response.json().get("results", [])

            for result in results:
                title = result.get("title", "")
                url = result.get("url", "")
                description = result.get("content", "")

                if not url:
                    continue

                message = make_sales_message(
                    title, description
                )

                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute("""
                        INSERT OR IGNORE INTO leads
                        (title, url, description, query,
                         discovered_at, sales_message)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        title,
                        url,
                        description,
                        query,
                        datetime.now(timezone.utc).isoformat(),
                        message
                    ))
                    conn.commit()

            logging.info(
                "Completed search: %s | Results: %s",
                query, len(results)
            )

        last_search = datetime.now(
            timezone.utc
        ).isoformat()

        last_error = None
        logging.info("Buyer research completed")

    except Exception as error:
        last_error = str(error)
        logging.exception("Search failed")

    finally:
        lock.release()


def background_worker():
    while True:
        search_buyers()
        logging.info("Next search in 6 hours")
        time.sleep(SEARCH_INTERVAL)


@app.route("/")
def home():
    return jsonify({
        "agent": "Toyizer Sales Agent",
        "domain": DOMAIN,
        "minimum_price_usd": MIN_PRICE,
        "status": "running",
        "last_search": last_search,
        "last_error": last_error
    })


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "agent": "Toyizer Sales Agent"
    })


@app.route("/leads")
def leads():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT * FROM leads
            ORDER BY id DESC LIMIT 100
        """).fetchall()

    return jsonify([dict(row) for row in rows])


@app.route("/run-now")
def run_now():
    if not ADMIN_TOKEN:
        return jsonify({"error": "Admin token not configured"}), 503

    from flask import request

    if request.headers.get("X-Admin-Token") != ADMIN_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401

    threading.Thread(
        target=search_buyers,
        daemon=True
    ).start()

    return jsonify({"message": "Search started"}), 202


initialize_database()

threading.Thread(
    target=background_worker,
    daemon=True
).start()
