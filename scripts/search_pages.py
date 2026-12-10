#!/usr/bin/env python3
"""Agent pages Google has already shown in search, from Search Console (last 90 days).

Writes data/search_pages.json: {slug: {"impressions": n, "clicks": n, "first_seen": "YYYY-MM-DD"}}.
Pages only ever get added, so a page that ranked once stays listed and indexable even if its
score later drops (on 11-21 we noindexed all 696 pages Google had shown; 12-10 inspection showed most were last crawled 11-20, so Google had dropped them on its own).
Run with: uv run -q --with google-auth --with requests python3 scripts/search_pages.py
"""
import json, os
from datetime import date, timedelta
from pathlib import Path

import requests
from google.auth.transport.requests import Request
from google.oauth2 import service_account

KEY = os.path.expanduser("~/.config/gsc-automation/freellm-service-account.json")
SITE = "https://agentsindex.org/"
OUT = Path(__file__).resolve().parent.parent / "data" / "search_pages.json"
DAYS = 90


def main():
    creds = service_account.Credentials.from_service_account_file(KEY, scopes=["https://www.googleapis.com/auth/webmasters.readonly"])
    creds.refresh(Request())
    today = date.today()
    body = {"startDate": str(today - timedelta(days=DAYS)), "endDate": str(today), "dimensions": ["page"], "rowLimit": 25000}
    res = requests.post(f"https://www.googleapis.com/webmasters/v3/sites/{requests.utils.quote(SITE, safe='')}/searchAnalytics/query",
                        headers={"Authorization": f"Bearer {creds.token}"}, json=body, timeout=60)
    res.raise_for_status()
    pages = json.loads(OUT.read_text()) if OUT.exists() else {}
    for row in res.json().get("rows", []):
        path = row["keys"][0].removeprefix(SITE.rstrip("/"))
        if not path.startswith("/agents/"):
            continue
        slug = path.strip("/").split("/")[-1]
        old = pages.get(slug, {})
        pages[slug] = {"impressions": max(old.get("impressions", 0), int(row["impressions"])),
                       "clicks": max(old.get("clicks", 0), int(row["clicks"])),
                       "first_seen": old.get("first_seen", str(today))}
    OUT.write_text(json.dumps(pages, indent=0, sort_keys=True) + "\n")
    print(f"search pages: {len(pages)} agent pages seen in Google ({sum(p['clicks'] for p in pages.values())} clicks)")


if __name__ == "__main__":
    main()
