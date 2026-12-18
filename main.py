import os
import time
import threading
from flask import Flask, jsonify

DOMAIN = "Toyizer.com"
MIN_PRICE = 350

app = Flask(__name__)

status = {
    "agent": "Toyizer Sales Agent",
    "running": True,
    "domain": DOMAIN,
    "minimum_price": MIN_PRICE,
    "last_search": "Not started"
}

def search_buyers():
    print("Searching for potential buyers...")

    queries = [
        "companies looking for brandable domains",
        "startups looking for business names",
        "businesses looking for domain names"
    ]

    for query in queries:
        print("Searching:", query)

    status["last_search"] = time.strftime("%Y-%m-%d %H:%M:%S")
    print("Search cycle completed.")

def worker():
    while True:
        try:
            search_buyers()
        except Exception as e:
            print("Agent error:", e)

        time.sleep(21600)

@app.route("/")
def home():
    return jsonify(status)

@app.route("/health")
def health():
    return jsonify({"status": "online"})

if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
