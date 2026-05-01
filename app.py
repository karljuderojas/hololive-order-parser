import os
import glob
import re
import hashlib
import threading
import webbrowser
from flask import Flask, render_template, jsonify, request, redirect
from dotenv import load_dotenv

from database import (
    init_db, upsert_order, get_all_orders, delete_order, get_summary,
    get_processed_email_ids, mark_email_processed,
)
from gmail_client import (
    get_auth_url, handle_callback, get_service,
    get_account_email, search_emails, get_email_content,
)
from extractor import extract_order

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET', os.urandom(24))

CLIENT_SECRETS = 'credentials.json'

ACCOUNT_RE = re.compile(r'^account\d+$')


def get_accounts():
    tokens = sorted(glob.glob('token_account*.json'))
    return [os.path.splitext(os.path.basename(t))[0].replace('token_', '') for t in tokens]


# ── pages ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    accounts = get_accounts()
    status = {}
    for acc in accounts:
        svc = get_service(acc, CLIENT_SECRETS)
        if svc:
            status[acc] = {'connected': True, 'email': get_account_email(svc)}
        else:
            status[acc] = {'connected': False, 'email': None}
    return render_template('index.html', accounts=accounts, status=status)


# ── auth ──────────────────────────────────────────────────────────────────────

@app.route('/auth/add')
def auth_add():
    if not os.path.exists(CLIENT_SECRETS):
        return 'credentials.json not found — see README.md', 500
    existing = get_accounts()
    n = len(existing) + 1
    new_id = f'account{n}'
    while os.path.exists(f'token_{new_id}.json'):
        n += 1
        new_id = f'account{n}'
    return redirect(get_auth_url(new_id, CLIENT_SECRETS))


@app.route('/auth/<account_id>')
def auth_start(account_id):
    if not ACCOUNT_RE.match(account_id):
        return 'Invalid account', 400
    if not os.path.exists(CLIENT_SECRETS):
        return 'credentials.json not found — see README.md', 500
    return redirect(get_auth_url(account_id, CLIENT_SECRETS))


@app.route('/auth/callback')
def auth_callback():
    code = request.args.get('code')
    account_id = request.args.get('state', '')
    if not code or not ACCOUNT_RE.match(account_id):
        return 'Auth failed', 400
    handle_callback(code, account_id, CLIENT_SECRETS)
    return redirect('/')


# ── API ───────────────────────────────────────────────────────────────────────

@app.route('/api/orders')
def api_orders():
    account = request.args.get('account')
    status  = request.args.get('status')
    if status == 'fulfilled':
        orders = get_all_orders(account=account, status=['shipped', 'delivered'])
    elif status == 'pending':
        orders = get_all_orders(account=account, status='outstanding')
    else:
        orders = get_all_orders(account=account, status=status)
    return jsonify(orders)


@app.route('/api/summary')
def api_summary():
    return jsonify(get_summary())


@app.route('/api/scan', methods=['POST'])
def api_scan():
    results = {'scanned': 0, 'found': 0, 'skipped': 0, 'errors': []}
    body = request.get_json(silent=True) or {}
    accounts_to_scan = body.get('accounts', get_accounts())

    for account_id in accounts_to_scan:
        if not ACCOUNT_RE.match(account_id):
            continue
        svc = get_service(account_id, CLIENT_SECRETS)
        if not svc:
            results['errors'].append(f'{account_id}: not connected')
            continue

        email_ids = search_emails(svc)
        already_done = get_processed_email_ids(account_id)
        new_ids = [eid for eid in email_ids if eid not in already_done]
        results['scanned'] += len(new_ids)

        order_pool = {}  # unique_id → order dict

        for email_id in new_ids:
            try:
                email     = get_email_content(svc, email_id)
                extracted = extract_order(email)

                if not extracted.get('is_order_email'):
                    results['skipped'] += 1
                    continue

                email_type = extracted.get('email_type', 'order_confirmation')
                vendor     = extracted.get('vendor') or 'Unknown'
                order_num  = extracted.get('order_number') or email_id

                uid = hashlib.md5(
                    f'{account_id}|{vendor}|{order_num}'.encode()
                ).hexdigest()[:14]

                if uid not in order_pool:
                    order_pool[uid] = {
                        'id':              uid,
                        'account':         account_id,
                        'vendor':          vendor,
                        'order_number':    extracted.get('order_number'),
                        'items':           extracted.get('items', []),
                        'order_date':      extracted.get('order_date'),
                        'total_amount':    extracted.get('total_amount'),
                        'language':        extracted.get('language', 'en'),
                        'status':          'outstanding',
                        'tracking_number': None,
                        'carrier':         None,
                        'delivered_date':  None,
                        'email_id':        email_id,
                    }

                order = order_pool[uid]

                # Escalate status — delivered > shipped > outstanding
                if email_type == 'delivery_confirmation':
                    order['status']         = 'delivered'
                    order['delivered_date'] = (
                        extracted.get('delivered_date') or extracted.get('order_date')
                    )
                elif email_type == 'shipping_notification' and order['status'] != 'delivered':
                    order['status']          = 'shipped'
                    order['tracking_number'] = extracted.get('tracking_number')
                    order['carrier']         = extracted.get('carrier')

                if not order['items'] and extracted.get('items'):
                    order['items'] = extracted['items']
                if not order['total_amount'] and extracted.get('total_amount'):
                    order['total_amount'] = extracted['total_amount']

            except Exception as e:
                results['errors'].append(str(e))
            finally:
                mark_email_processed(email_id, account_id)

        for order in order_pool.values():
            upsert_order(order, account_id)
            results['found'] += 1

    return jsonify(results)


@app.route('/api/orders/<order_id>', methods=['DELETE'])
def api_delete_order(order_id):
    delete_order(order_id)
    return jsonify({'deleted': order_id})


if __name__ == '__main__':
    init_db()
    threading.Timer(1.0, lambda: webbrowser.open('http://localhost:5000')).start()
    app.run(debug=False, port=5000)
