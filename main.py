import os
import time
import threading
import sqlite3
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote_plus

import requests
from flask import Flask, jsonify, request, render_template_string

DOMAIN = 'Toyizer.com'
MIN_PRICE = 350
SEARCH_INTERVAL = int(os.environ.get('SEARCH_INTERVAL_SECONDS', '21600'))
DB_PATH = os.environ.get('DATABASE_PATH', 'toyizer.db')
SEARCH_QUERIES = [
    '"domain wanted" startup',
    '"looking for a domain name" business',
    '"need a domain name" startup',
    '"buying domain names" brandable',
    '"domain name wanted" company',
]

app = Flask(__name__)
logging.basicConfig(level=os.environ.get('LOG_LEVEL', 'INFO'))
log = logging.getLogger('toyizer')
lock = threading.Lock()
state = {'agent': 'Toyizer Sales Agent', 'domain': DOMAIN, 'minimum_price': MIN_PRICE,
         'running': True, 'last_search': None, 'last_error': None,
         'searches_completed': 0, 'candidates_found': 0, 'next_search_seconds': SEARCH_INTERVAL}


def db():
 conn = sqlite3.connect(DB_PATH, timeout=20)
 conn.row_factory = sqlite3.Row
 conn.execute('''CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, url TEXT UNIQUE NOT NULL,
        snippet TEXT, query TEXT, discovered_at TEXT NOT NULL, score INTEGER DEFAULT 0,
        status TEXT DEFAULT 'candidate')''')
 conn.commit()
    return conn


def buyer_score(title, snippet, url):
 text = f'{title} {snippet} {url}'.lower()
 positive = ['domain wanted', 'looking for a domain', 'need a domain', 'buy a domain',
                'domain name wanted', 'seeking a domain', 'acquire a domain', 'brandable domain']
 egative = ['domain registrar', 'how to register', 'domain name generator',
                'expired domain', 'free domain', 'domain auction results']
 score = sum(2 for term in positive if term in text)
 score -= sum(2 for term in egative if term in text)
    return max(0, score)


def search_buyers():
    """Fetch public Bing RSS search results; store possible buyer-intent leads for review."""
    found = 0
    with lock:
        for query in SEARCH_QUERIES:
            try:
                response = requests.get(
                    'https://www.bing.com/search',
                    params={'q': query, 'format': 'rss'},
                    headers={'User-Agent': 'Mozilla/5.0 (compatible; ToyizerResearch/1.0)'},
                    timeout=20)
                response.raise_for_status()
                root = ET.fromstring(response.content)
                for item in root.findall('.//item'):
                    title = (item.findtext('title') or '').strip()
                    url = (item.findtext('link') or '').strip()
                    snippet = (item.findtext('description') or '').strip()
                    if not title or not url or not url.startswith(('http://', 'https://')):
                        continue
                    score = buyer_score(title, snippet, url)
                    if score < 2:
                        continue
                    conn = db()
                    cur = conn.execute(
                        'INSERT OR IGNORE INTO leads(title,url,snippet,query,discovered_at,score) VALUES(?,?,?,?,?,?)',
                        (title, url, snippet, query, datetime.now(timezone.utc).isoformat(), score))
                    found += cur.rowcount
                    conn.commit()
                    conn.close()
            except Exception as exc:
                log.warning('Search query failed (%s): %s', query, exc)
        state['last_search'] = datetime.now(timezone.utc).isoformat()
        state['last_error'] = None
        state['searches_completed'] += 1
        state['candidates_found'] += found
    log.info('Research cycle complete; %s new candidate(s)', found)
    return found


def worker():
    while True:
        try:
            search_buyers()
        except Exception as exc:
 state['last_error'] = str(exc)
 log.exception('Research worker failed')
 time.sleep(SEARCH_INTERVAL)


PAGE = '''<doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Toyizer Sales Agent</title><style>body{font:16px Arial;max-width:900px;margin:24px auto;padding:0 14px;background:#f6f7f9;color:#20242a} .card{background:white;border:1px solid #ddd;border-radius:12px;padding:16px;margin:12px 0}a{overflow-wrap:anywhere}small{color:#555}</style></head><body><h2>Toyizer.com — Buyer Research</h2><div class="card"><b>Service:</b> {{status.running}}<br><b>Minimum asking price:</b> ${{status.minimum_price}}<br><b>Last research:</b> {{status.last_search or 'Not yet'}}<br><b>Research cycles:</b> {{status.searches_completed}}<br><b>New candidates:</b> {{status.candidates_found}}<br><small>Research results are candidates only, not verified buyers. No messages are sent automatically.</small></div>{% for lead in leads %}<div class="card"><b>{{lead.title}}</b><p>{{lead.snippet}}</p><a href="{{lead.url}}" target="_blank" rel="noopener">Open source</a><br><small>Score {{lead.score}} · {{lead.discovered_at}}</small><p>Suggested next step: review the source and verify buyer intent before contacting.</p></div>{% else %}<div class="card">No candidates stored yet. The first public search runs when the service starts.</div>{% endfor %}</body></html>'''


@app.route('/')
def home():
 conn = db()
 leads = conn.execute('SELECT * FROM leads ORDER BY score DESC, discovered_at DESC LIMIT 50').fetchall()
 conn.close()
    return render_template_string(PAGE, status=state, leads=leads)


@app.route('/health')
def health():
    return jsonify({'status': 'online', 'last_search': state['last_search'],
                    'searches_completed': state['searches_completed']})


@app.route('/status')
def status_route():
 conn = db()
 count = conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0]
 conn.close()
    return jsonify({**state, 'stored_candidates': count,
                    'price_rule': 'All suggested asking prices must be >= $350; no offers are sent automatically.'})


@app.route('/api/leads')
def api_leads():
 conn = db()
 rows = conn.execute('SELECT * FROM leads ORDER BY score DESC, discovered_at DESC LIMIT 100').fetchall()
 conn.close()
    return jsonify([dict(row) for row in rows])


@app.route('/api/price-check', methods=['POST'])
def price_check():
 data = request.get_json(silent=True) or {}
    try:
 price = float(data.get('price', 0))
    except (TypeError, ValueError):
        return jsonify({'allowed': False, 'error': 'Invalid price'}), 400
    return jsonify({'allowed': price >= MIN_PRICE, 'minimum_price': MIN_PRICE,
                    'price': price, 'message': 'Price meets minimum.' if price >= MIN_PRICE else 'Rejected: below $350 minimum.'})


if __name__ == '__main__':
    db().close()
 threading.Thread(target=worker, daemon=True).start()
 app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 10000)), use_reloader=False)
