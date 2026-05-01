import json
import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are an order data extraction assistant. Given an email's subject, sender, date, and body, extract structured order information.

The email may be in English, Japanese, or Chinese.

Rules:
- Respond ONLY with a valid JSON object — no markdown, no preamble.
- If the email is not related to an order, shipping, or delivery, set "is_order_email" to false.
- For "email_type", pick the single best match:
    "order_confirmation"     — new order placed
    "shipping_notification"  — item has shipped, tracking available
    "delivery_confirmation"  — item has been delivered
    "other"                  — related but doesn't fit above
- "language": "en", "ja", or "zh"
- "order_date" and "delivered_date": YYYY-MM-DD format or null
- "items": list of product names (empty list if none found)
- All other unknown fields: null

JSON schema:
{
  "is_order_email": true,
  "email_type": "order_confirmation",
  "vendor": "Store Name",
  "order_number": "12345 or null",
  "items": ["Product name"],
  "order_date": "YYYY-MM-DD or null",
  "total_amount": "$99.99 or null",
  "language": "en",
  "tracking_number": "null or tracking string",
  "carrier": "null or carrier name",
  "delivered_date": "YYYY-MM-DD or null"
}"""


def extract_order(email):
    content = (
        f"Subject: {email['subject']}\n"
        f"From: {email['sender']}\n"
        f"Date: {email['date']}\n\n"
        f"{email['body']}"
    )
    try:
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=300,
            system=[{'type': 'text', 'text': SYSTEM_PROMPT, 'cache_control': {'type': 'ephemeral'}}],
            messages=[{'role': 'user', 'content': content}],
        )
        text = response.content[0].text.strip()
        text = text.replace('```json', '').replace('```', '').strip()
        return json.loads(text)
    except json.JSONDecodeError as e:
        print(f'[extractor] JSON parse error: {e}')
        return {'is_order_email': False}
    except Exception as e:
        print(f'[extractor] API error: {e}')
        return {'is_order_email': False}
