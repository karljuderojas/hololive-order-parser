import sqlite3
import json
from datetime import datetime

DB_PATH = 'orders.db'


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id            TEXT PRIMARY KEY,
            account       TEXT,
            vendor        TEXT,
            order_number  TEXT,
            items         TEXT,
            order_date    TEXT,
            total_amount  TEXT,
            language      TEXT,
            status        TEXT,
            tracking_number TEXT,
            carrier       TEXT,
            delivered_date TEXT,
            email_id      TEXT,
            last_updated  TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS processed_emails (
            email_id     TEXT PRIMARY KEY,
            account      TEXT,
            processed_at TEXT
        )
    ''')
    conn.commit()
    conn.close()


def upsert_order(order, account):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT OR REPLACE INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    ''', (
        order['id'],
        account,
        order.get('vendor'),
        order.get('order_number'),
        json.dumps(order.get('items', []), ensure_ascii=False),
        order.get('order_date'),
        order.get('total_amount'),
        order.get('language'),
        order.get('status'),
        order.get('tracking_number'),
        order.get('carrier'),
        order.get('delivered_date'),
        order.get('email_id'),
        datetime.now().isoformat()
    ))
    conn.commit()
    conn.close()


def get_all_orders(account=None, status=None):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    query = 'SELECT * FROM orders WHERE 1=1'
    params = []
    if account:
        query += ' AND account = ?'
        params.append(account)
    if status:
        if isinstance(status, list):
            query += f' AND status IN ({",".join("?" * len(status))})'
            params.extend(status)
        else:
            query += ' AND status = ?'
            params.append(status)
    query += ' ORDER BY order_date DESC, last_updated DESC'
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    result = []
    for row in rows:
        d = dict(row)
        d['items'] = json.loads(d['items']) if d['items'] else []
        result.append(d)
    return result


def get_processed_email_ids(account_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT email_id FROM processed_emails WHERE account = ?', (account_id,))
    ids = {row[0] for row in c.fetchall()}
    conn.close()
    return ids


def mark_email_processed(email_id, account_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        'INSERT OR IGNORE INTO processed_emails VALUES (?,?,?)',
        (email_id, account_id, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def delete_order(order_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM orders WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()


def get_summary():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN status = "outstanding"                    THEN 1 ELSE 0 END) as pending,
            SUM(CASE WHEN status IN ("shipped", "delivered")        THEN 1 ELSE 0 END) as fulfilled
        FROM orders
    ''')
    row = c.fetchone()
    conn.close()
    return {
        'total':     row[0],
        'pending':   row[1],
        'fulfilled': row[2],
    }
