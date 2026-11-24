"""Review queue: the weekly numbers behind /submit/status/ and the status page itself.
Every number shown is real: servers that entered the pipeline from the official MCP Registry in the last 7 days."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pages_legal import dodo_live
from render import SITE, e, page

BATCH_WEEKDAY = 0   # Monday (datetime.weekday): free submissions are reviewed in one batch that day
BATCH_UTC_HOUR = 3  # the owner run starts 11:30 Beijing time
WRANGLER = Path(__file__).resolve().parent.parent / "wrangler.jsonc"


def checkout_open(offers):
    """True when a paid plan can be bought online right now: PayPal live in the deployed vars, or Dodo live."""
    paypal = re.search(r'"PAYPAL_MODE"\s*:\s*"live"', WRANGLER.read_text()) is not None
    return paypal or dodo_live(offers)


def queue_stats(registry, offers, now=None):
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=7)).date().isoformat()
    week = sum(1 for x in registry if ((x.get("_registry") or {}).get("publishedAt") or "")[:10] >= since)
    return {"week_new": week, "since": since, "updated": now.date().isoformat(),
            "batch_weekday": BATCH_WEEKDAY, "batch_utc_hour": BATCH_UTC_HOUR,
            "fast_track_open": checkout_open(offers), "fast_track_usd": offers["fast_track"]["usd"]}


def status_page(cfg, offers):
    ft = offers["fast_track"]
    body = f"""<h1>Submission status</h1>
<div id="queue-status" class="notice">Loading your submission…</div>
<div id="queue-upgrade" hidden><h2>Skip the wait</h2>
<p><strong>{e(ft['name'])}, ${ft['usd']}:</strong> {e(ft['summary'])} Same checks as free; a declined submission is refunded in full.</p>
<button class="btn" id="upgrade-btn" type="button">Fast-track this submission</button><p id="upgrade-status" class="notice" hidden></p></div>
<p class="muted">Bookmark this page to check back. Questions: <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a> with your reference.</p>"""
    return page(cfg, "/submit/status/", f"Submission status | {SITE}", "Where your submission is in the review queue.", body, noindex=True)
