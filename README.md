# Hololive Order Parser

Scans your Gmail for Hololive merchandise orders (Geek Jack, Holo Shop, Booth.pm, Cover Corp, Ohmonah, Anime Gear Guru, Ghost × Ghost, and more) and displays them in a local dashboard with status tracking, item lists, and direct links back to the original emails.

Supports multiple Gmail accounts and emails in English, Japanese, and Chinese.

---

## Requirements

- Python 3.9 or newer
- A Google account (the one you use for Hololive orders)
- An [Anthropic API key](https://console.anthropic.com/) (used to parse order details from emails)

---

## Setup

### 1. Download the project

```
git clone https://github.com/YOUR_USERNAME/hololive-order-parser.git
cd hololive-order-parser
```

Or download the ZIP from GitHub and extract it.

### 2. Install dependencies

```
pip install -r requirements.txt
```

If you prefer a virtual environment:

```
python -m venv venv
venv\Scripts\activate      # Windows
source venv/bin/activate   # Mac / Linux
pip install -r requirements.txt
```

### 3. Set your Anthropic API key

Copy `.env.example` to `.env`:

```
copy .env.example .env    # Windows
cp .env.example .env      # Mac / Linux
```

Open `.env` and replace the placeholder with your real key:

```
ANTHROPIC_API_KEY=sk-ant-your-actual-key-here
```

Get a key at [console.anthropic.com](https://console.anthropic.com/). The app uses Claude Haiku, which costs roughly **$0.001 per 10 emails** scanned. Previously-seen emails are skipped automatically, so rescans are nearly free.

### 4. Set up Google OAuth (Gmail access)

You need to create a Google Cloud project and give it permission to read your Gmail. This only needs to be done once.

**a. Create a project**

1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Click the project dropdown at the top → **New Project**
3. Name it anything (e.g. "Hololive Order Parser") and click **Create**

**b. Enable the Gmail API**

1. In the left menu, go to **APIs & Services → Library**
2. Search for **Gmail API** and click **Enable**

**c. Configure the OAuth consent screen**

1. Go to **APIs & Services → OAuth consent screen**
2. Select **External** and click **Create**
3. Fill in the required fields (App name, support email — anything works)
4. On the **Scopes** page, click **Save and Continue** (no extra scopes needed here)
5. On the **Test users** page, click **Add users** and add each Gmail address you want to connect
6. Finish and save

**d. Create OAuth credentials**

1. Go to **APIs & Services → Credentials**
2. Click **Create Credentials → OAuth client ID**
3. Application type: **Web application**
4. Under **Authorized redirect URIs**, click **Add URI** and enter:
   ```
   http://localhost:5000/auth/callback
   ```
5. Click **Create**
6. On the confirmation screen, click **Download JSON**
7. Rename the downloaded file to `credentials.json` and place it in the project folder

---

## Running the app

**Windows:** double-click `launch.bat`

**Mac / Linux:**
```
python app.py
```

The app will open automatically in your browser at `http://localhost:5000`.

---

## Connecting Gmail accounts

1. On the dashboard, click **Add account**
2. Sign in with your Google account and grant read-only access
3. Repeat for any additional accounts

You can connect as many Gmail accounts as you like. Each one shows up as a filter button on the dashboard.

---

## Scanning

Click **Scan emails** to search the last 365 days of email across all connected accounts. The app only sends new (previously unseen) emails to the AI — rescans are fast and cheap.

Orders are automatically deduplicated by vendor + order number, and status escalates from **Pending → Shipped → Delivered** as matching emails arrive.

---

## Status logic

| Emails found | Status |
|---|---|
| Order confirmation only | Pending |
| Order confirmation + shipping notification | Shipped |
| Delivery confirmation | Delivered |

---

## Notes

- All data is stored locally in `orders.db` (SQLite) — nothing is sent anywhere except API calls to Google and Anthropic
- `credentials.json`, `.env`, and token files are listed in `.gitignore` and will never be committed
- To reset and rescan everything from scratch, delete `orders.db`
- To disconnect an account, delete its `token_account*.json` file and restart the app
