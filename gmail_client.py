import os
import base64
import re
import secrets
import hashlib
from datetime import datetime, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
REDIRECT_URI = 'http://localhost:5000/auth/callback'

# Hololive-related shops and keywords
HOLOLIVE_FILTER = (
    'hololive OR geekjack OR "holo shop" OR "hololive shop" OR '
    'booth.pm OR "cover corp" OR holostars OR nijisanji OR '
    'ohmonah OR "anime gear guru" OR "ghost x ghost" OR '
    'ホロライブ OR ホロショップ'
)

# Search queries scoped to Hololive-related order/shipping/delivery emails
SEARCH_QUERIES = [
    # English
    f'({HOLOLIVE_FILTER}) subject:("order confirmation" OR "order placed" OR "thank you for your order")',
    f'({HOLOLIVE_FILTER}) subject:(shipped OR "tracking number" OR "on its way" OR "out for delivery")',
    f'({HOLOLIVE_FILTER}) subject:(delivered OR "delivery complete" OR "package arrived" OR "has been delivered")',
    # Japanese
    f'({HOLOLIVE_FILTER}) subject:(ご注文 OR 注文確認 OR ご購入 OR 発送 OR 出荷 OR お届け OR 配達完了 OR 配送通知)',
    # Sender-based fallback for known Hololive shops
    'from:(geekjack.net OR shop.hololivepro.com OR hololive.booth.pm OR en.hololive.booth.pm OR cover-corp.com OR ohmonah.com OR animegearguru.com OR ghostxghost.com)',
]


def get_auth_url(account_id, client_secrets_file):
    flow = Flow.from_client_secrets_file(
        client_secrets_file,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b'=').decode()
    _save_code_verifier(verifier, account_id)
    auth_url, _ = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent',
        state=account_id,
        code_challenge=challenge,
        code_challenge_method='S256',
    )
    return auth_url


def handle_callback(code, account_id, client_secrets_file):
    flow = Flow.from_client_secrets_file(
        client_secrets_file,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
        state=account_id,
    )
    verifier = _load_code_verifier(account_id)
    flow.fetch_token(code=code, code_verifier=verifier)
    creds = flow.credentials
    _save_token(creds, account_id)
    return creds


def get_service(account_id, client_secrets_file):
    token_path = _token_path(account_id)
    if not os.path.exists(token_path):
        return None
    creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _save_token(creds, account_id)
        else:
            return None
    return build('gmail', 'v1', credentials=creds)


def get_account_email(service):
    try:
        profile = service.users().getProfile(userId='me').execute()
        return profile.get('emailAddress', 'Unknown')
    except Exception:
        return 'Unknown'


def search_emails(service, days=365):
    after = (datetime.now() - timedelta(days=days)).strftime('%Y/%m/%d')
    seen = {}
    for query in SEARCH_QUERIES:
        full_query = f'{query} after:{after}'
        try:
            resp = service.users().messages().list(
                userId='me',
                q=full_query,
                maxResults=50,
            ).execute()
            for msg in resp.get('messages', []):
                seen[msg['id']] = True
        except Exception as e:
            print(f'[gmail] query error: {e}')
    return list(seen.keys())


def get_email_content(service, msg_id):
    msg = service.users().messages().get(
        userId='me',
        id=msg_id,
        format='full',
    ).execute()
    headers = {h['name']: h['value'] for h in msg['payload'].get('headers', [])}
    body = _extract_body(msg['payload'])
    return {
        'id':      msg_id,
        'subject': headers.get('Subject', ''),
        'sender':  headers.get('From', ''),
        'date':    headers.get('Date', ''),
        'body':    body[:1500],
    }


# ── private helpers ──────────────────────────────────────────────────────────

def _token_path(account_id):
    return f'token_{account_id}.json'


def _save_token(creds, account_id):
    with open(_token_path(account_id), 'w') as f:
        f.write(creds.to_json())


def _code_verifier_path(account_id):
    return f'code_verifier_{account_id}.txt'


def _save_code_verifier(verifier, account_id):
    with open(_code_verifier_path(account_id), 'w') as f:
        f.write(verifier)


def _load_code_verifier(account_id):
    path = _code_verifier_path(account_id)
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    return None


def _extract_body(payload):
    body = ''
    if 'parts' in payload:
        for part in payload['parts']:
            if part['mimeType'] == 'text/plain':
                data = part['body'].get('data', '')
                if data:
                    body += base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
            elif part['mimeType'] == 'text/html' and not body:
                data = part['body'].get('data', '')
                if data:
                    html = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    body += re.sub(r'<[^<]+?>', ' ', html)
            elif 'parts' in part:
                body += _extract_body(part)
    else:
        data = payload.get('body', {}).get('data', '')
        if data:
            body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
    return body
