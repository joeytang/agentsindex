#!/usr/bin/env python3
"""Review moderation (KV namespace SUBS, records `rev:<agent slug>:<google sub>`).

  python3 scripts/reviews.py                       # pending reviews, oldest first
  python3 scripts/reviews.py all                   # every review in KV
  python3 scripts/reviews.py approve <key>         # publish it: copied to reviews.json, live after the next build
  python3 scripts/reviews.py reject <key> "<reason>"
  python3 scripts/reviews.py reply <review id> "<text>"   # publisher reply, sent to us from the publisher's domain
  python3 scripts/reviews.py invite <slug>         # invite link for a publisher who claimed the listing

Approve everything that follows the rules in /terms/#reviews, negative or positive; reject only
spam, abuse, personal data, off-topic text, conflicts of interest or reviews not based on use.
The Google account id and email domain stay in KV; reviews.json gets only what the page shows.
"""
import hashlib, hmac, json, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from submissions import ROOT, wrangler  # noqa: E402

PUBLISHED = ROOT / "reviews.json"
INVITE_SECRET = Path.home() / ".config/agentsindex/invite_secret"  # same value as the worker secret INVITE_SECRET
PUBLIC_FIELDS = ("agent", "name", "rating", "title", "body", "use_case", "invited", "incentive")


def kv_reviews():
    keys = json.loads(wrangler("key", "list", "--prefix", "rev:"))
    return [{**json.loads(wrangler("key", "get", k["name"])), "key": k["name"]} for k in keys]


def get(key):
    return {**json.loads(wrangler("key", "get", key)), "key": key}


def put(rec):
    wrangler("key", "put", rec["key"], json.dumps({k: v for k, v in rec.items() if k != "key"}))


def public_id(key):
    """Stable id for the page that does not reveal the Google account id."""
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def load_published():
    return json.loads(PUBLISHED.read_text())


def save_published(rows):
    PUBLISHED.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")


def show(r):
    flags = " ".join(f for f, on in (("INVITED", r.get("invited")), ("INCENTIVE", r.get("incentive"))) if on)
    return (f'{r["key"]}\n  {r["status"]:<9} {r["created"][:16]}  {r["rating"]}★  {r["name"]} ({r["email_domain"]}) {flags}\n'
            f'  {r.get("title", "")}\n  {r["body"][:400]}\n  use: {r.get("use_case", "")}')


def approve(key):
    rec = get(key)
    rid = public_id(key)
    row = {"id": rid, **{k: rec.get(k) for k in PUBLIC_FIELDS}, "date": rec["created"][:10]}
    kept = [x for x in load_published() if x["id"] != rid]  # an updated review replaces the old one
    old = next((x for x in load_published() if x["id"] == rid), None)
    if old and old.get("reply"):
        row["reply"] = old["reply"]
    save_published(kept + [row])
    put({**rec, "status": "approved", "reviewed_at": datetime.now(timezone.utc).isoformat()})
    print(f"Published review {rid} of {rec['agent']}; live after the next build.")


def reject(key, reason):
    rec = get(key)
    put({**rec, "status": "rejected", "reason": reason, "reviewed_at": datetime.now(timezone.utc).isoformat()})
    rid = public_id(key)
    save_published([x for x in load_published() if x["id"] != rid])
    print(f"Rejected: {reason}")


def reply(rid, text):
    rows = load_published()
    if not any(x["id"] == rid for x in rows):
        sys.exit(f"No published review {rid}")
    today = datetime.now(timezone.utc).date().isoformat()
    save_published([{**x, "reply": {"text": text.strip()[:1500], "date": today}} if x["id"] == rid else x for x in rows])
    print(f"Reply added to {rid}; live after the next build.")


def invite(slug):
    code = hmac.new(INVITE_SECRET.read_text().strip().encode(), f"invite:{slug}".encode(), hashlib.sha256).hexdigest()[:16]
    print(f"https://agentsindex.org/review/?agent={slug}&invite={code}")


def main(argv):
    cmd = argv[0] if argv else "list"
    if cmd in ("list", "all"):
        rows = sorted((r for r in kv_reviews() if cmd == "all" or r["status"] == "pending"), key=lambda r: r["created"])
        print("\n\n".join(show(r) for r in rows) or "No pending reviews.")
    elif cmd == "approve" and len(argv) == 2:
        approve(argv[1])
    elif cmd == "reject" and len(argv) == 3:
        reject(argv[1], argv[2])
    elif cmd == "reply" and len(argv) == 3:
        reply(argv[1], argv[2])
    elif cmd == "invite" and len(argv) == 2:
        invite(argv[1])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
