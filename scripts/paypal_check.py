#!/usr/bin/env python3
"""Can the live PayPal account take payments yet? Creates a $1 order that nobody pays (it expires on its own).

Prints OK, or the PayPal issue (e.g. PAYEE_ACCOUNT_RESTRICTED while the merchant is under review).
Credentials: ~/.config/freellm/paypal-live-agentsindex.json (never printed).
"""
import base64, json, sys, urllib.error, urllib.request, uuid
from pathlib import Path

CREDS = Path.home() / ".config/freellm/paypal-live-agentsindex.json"
API = "https://api-m.paypal.com"


def call(path, data, headers):
    req = urllib.request.Request(API + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    c = json.loads(CREDS.read_text())
    basic = base64.b64encode(f'{c["client_id"]}:{c["client_secret"]}'.encode()).decode()
    token = call("/v1/oauth2/token", b"grant_type=client_credentials",
                 {"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"})["access_token"]
    order = {"intent": "CAPTURE", "purchase_units": [{"amount": {"currency_code": "USD", "value": "1.00"}}]}
    try:
        call("/v2/checkout/orders", json.dumps(order).encode(),
             {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "PayPal-Request-Id": str(uuid.uuid4())})
    except urllib.error.HTTPError as ex:
        body = json.loads(ex.read() or b"{}")
        print("BLOCKED", ex.code, ",".join(d.get("issue", "") for d in body.get("details", [])) or body.get("name"))
        sys.exit(2)
    print("OK live orders accepted")


if __name__ == "__main__":
    main()
