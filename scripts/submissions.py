#!/usr/bin/env python3
"""Review queue for /submit and /advertise orders (KV namespace SUBS, records `sub:<id>`).

  python3 scripts/submissions.py                 # open items: paid first, then free, oldest first
  python3 scripts/submissions.py all             # every record
  python3 scripts/submissions.py show <id>
  python3 scripts/submissions.py approve <id> [--category <slug>] [--verified] [--paid-manually] [--registry-name <name>]
  python3 scripts/submissions.py decline <id> "<reason>"
  python3 scripts/submissions.py listed <id> <slug> "<note>"
  python3 scripts/submissions.py adorder <email> "<site name>" <https://site> ["<ad line>"] [--category <slug>]

adorder: an ad sold by email (site not listed, so /advertise/ can't take it). Prints a lasting PayPal pay link
         (https://agentsindex.org/api/pay/<id>); payment-watch reports it like any other order.

listed: the server already has a page (e.g. from the registry) and the request was applied to it or needed nothing;
        the status page shows "Already listed" with a link instead of "declined".

approve: a listing goes into submitted.json (built on the next daily run);
         a sponsorship goes into promotions.json for offers.json's number of days.
         --paid-manually: a payment_unavailable order that was paid through a PayPal invoice or link.
         --registry-name: the server is already in data/registry.json under this name; the listing merges into it.
decline: a paid order still has to be refunded in its provider's dashboard (Dodo, Creem or PayPal); the payment id is printed.
Emails stay in KV and are never written to the repo.
"""
import re
import json, os, subprocess, sys, tempfile, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import BY_SLUG  # noqa: E402
from model import slugify, submitted_entry  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "eb3e6923ddd7466185fbd7d4660e0654"
PUBLIC_FIELDS = ("name", "url", "mcp_url", "a2a_url", "repo", "description")
NOTE_TO_REVIEWER = re.compile(r"\bplease\b|ownership claim|place (?:this|it) in|\bkindly\b|send (?:me|us) ", re.I)
OPEN = ("pending", "paid", "payment_unavailable")


def wrangler(*args, stdin=None, attempts=4):
    # One `key get` per record: a single flaky fetch used to abort the whole listing (12-04).
    for attempt in range(1, attempts + 1):
        r = subprocess.run(["npx", "wrangler", "kv", *args, "--namespace-id", NAMESPACE, "--remote"],
                           cwd=ROOT, input=stdin, text=True, capture_output=True)
        if not r.returncode:
            return r.stdout
        if attempt < attempts:
            time.sleep(3 * attempt)
    sys.exit(f"wrangler kv {args[0]} {args[1]} failed after {attempts} attempts: {r.stderr.strip()[-400:]}")


def records():
    # `kv bulk get` reads 100 records per call; one `key get` per record took 40+ minutes
    # once the store passed a few hundred submissions (12-09).
    names = [k["name"] for k in json.loads(wrangler("key", "list", "--prefix", "sub:"))]
    out = []
    for i in range(0, len(names), 100):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(names[i:i + 100], f)
        try:
            got = json.loads(wrangler("bulk", "get", f.name))
        finally:
            os.unlink(f.name)
        missing = [n for n in names[i:i + 100] if got.get(n) is None]
        if missing:
            sys.exit(f"kv bulk get returned no value for {missing[:5]}")
        out += [json.loads(got[n]) for n in names[i:i + 100]]
    return out


def get(sub_id):
    return json.loads(wrangler("key", "get", f"sub:{sub_id}"))


def put(rec):
    wrangler("key", "put", f"sub:{rec['id']}", json.dumps(rec))


def summary(r):
    f = r["fields"]
    what = f.get("agent") or f"{f.get('name', '')} {f.get('url', '')}"
    return f'{r["id"]}  {r["plan"]:<10} {r["status"]:<19} {r.get("review", "open"):<9} {r["created"][:16]}  {what[:70]}'


def is_open(r):
    return r["status"] in OPEN and "review" not in r


def list_cmd(show_all):
    rows = [r for r in records() if show_all or is_open(r)]
    rows.sort(key=lambda r: (r["status"] != "paid", r["plan"] == "free", r["created"]))
    print("\n".join(summary(r) for r in rows) or "Nothing waiting.")


def load_json(name):
    return json.loads((ROOT / name).read_text())


def save_json(name, data):
    (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def agent_slug(value):
    """Sponsors may paste a page URL (https://agentsindex.org/agents/<slug>/) or the slug itself."""
    parts = [p for p in value.strip().split("/") if p]
    return parts[parts.index("agents") + 1] if "agents" in parts[:-1] else parts[-1]


def feature(sub_id, listing, days):
    entry = {"agent": slugify(submitted_entry(listing)["name"]), "until": (date.today() + timedelta(days=days)).isoformat(),
             "categories": [listing["category"]] if listing.get("category") else [], "home": True, "plan": "fast_track", "order": sub_id}
    promos = load_json("promotions.json")
    kept = [p for p in promos["sponsored"] if p.get("order") != sub_id]
    save_json("promotions.json", {**promos, "sponsored": kept + [entry]})
    print(f"Sponsored slot for {entry['agent']} until {entry['until']}")


def approve(sub_id, category, verified, paid_manually=False, registry_name=None):
    if registry_name and registry_name not in {s["name"] for s in load_json("data/registry.json")}:
        sys.exit(f"{registry_name} is not in data/registry.json")
    rec = get(sub_id)
    if paid_manually and rec["status"] == "payment_unavailable":
        rec = {**rec, "status": "paid", "paid_at": datetime.now(timezone.utc).isoformat(), "capture_id": "manual"}
    if rec["plan"] != "free" and rec["status"] != "paid":
        sys.exit(f"{sub_id} is {rec['status']}: collect payment before approving.")
    if category and category not in BY_SLUG:
        sys.exit(f"Unknown category {category}; pick one of: {', '.join(sorted(BY_SLUG))}")
    today = date.today().isoformat()
    f = rec["fields"]
    if rec["plan"] == "sponsor":
        promos = load_json("promotions.json")
        sp = load_json("offers.json")["sponsor"]
        days, home_days = sp["days"], sp.get("home_days", sp["days"])
        entry = {"agent": agent_slug(f["agent"]), "until": (date.today() + timedelta(days=days)).isoformat(),
                 "home_until": (date.today() + timedelta(days=home_days)).isoformat(),
                 "categories": [category or f.get("category")] if (category or f.get("category")) else [],
                 "home": True, "plan": "sponsor", "order": sub_id}
        save_json("promotions.json", {**promos, "sponsored": promos["sponsored"] + [entry]})
        print(f"Sponsored {entry['agent']} until {entry['until']} in {entry['categories'] or 'home only'}")
    else:
        listed = load_json("submitted.json")
        # Fast-track of a free submission we already approved: keep the choices made at that review.
        prior = next((x for x in listed if x["id"] == rec.get("upgrade_of")), {})
        category = category or prior.get("category")
        verified = verified or bool(prior.get("verified"))
        registry_name = registry_name or prior.get("registry_name")
        listing = {"id": sub_id, **{k: f[k] for k in PUBLIC_FIELDS if f.get(k)}, "approved": today,
                   "plan": rec["plan"], **({"category": category or f["category"]} if category or f.get("category") else {}),
                   **({"verified": True} if verified else {}),
                   **({"registry_name": registry_name} if registry_name else {})}
        current = [x for x in listed if x["id"] not in (sub_id, rec.get("upgrade_of"))]
        save_json("submitted.json", current + [listing])
        print(f"Listed {listing['name']}; live after the next build.")
        if NOTE_TO_REVIEWER.search(listing.get("description", "")):
            # 12-12: two OsmO claims went live with "Ownership claim for ... Please place this in ..." as
            # the public description, meta description and API text.
            print("CHECK the description: it reads like a note to us, and it is published as is. "
                  "Edit it in submitted.json before building.")
        if rec["plan"] == "fast_track":  # fast-track includes a short run in the Sponsored slot
            feature(sub_id, listing, load_json("offers.json")["fast_track"]["featured_days"])
    review_state, extra_kv = "approved", {}
    if rec["plan"] == "free" and registry_name:
        reg_item = next(s for s in load_json("data/registry.json") if s["name"] == registry_name)
        fs = load_json("data/first_seen.json") if (ROOT / "data/first_seen.json").exists() else {}
        seen_day = fs.get(registry_name) or ((reg_item.get("_registry") or {}).get("publishedAt") or "")[:10]
        cutoff = (date.today() - timedelta(days=3)).isoformat()
        if not (seen_day and "2026-12-02" <= seen_day > cutoff):
            review_state, extra_kv = "listed", {"listed_slug": slugify(registry_name)}
    put({**rec, "review": review_state, **extra_kv, "reviewed_at": datetime.now(timezone.utc).isoformat()})
    if rec.get("upgrade_of"):  # the free submission it fast-tracked leaves the queue
        put({**get(rec["upgrade_of"]), "review": "merged", "reviewed_at": datetime.now(timezone.utc).isoformat()})
    print(f"Tell {rec['email']} it is approved.")


def decline(sub_id, reason):
    rec = get(sub_id)
    put({**rec, "review": "declined", "reason": reason, "reviewed_at": datetime.now(timezone.utc).isoformat()})
    print(f"Declined. Email {rec['email']}: {reason}")
    if rec["status"] == "paid":
        provider = rec.get("provider", "paypal")
        mode = rec.get(f"{provider}_mode")
        print(f"REFUND ${rec['price_usd']} in {provider} ({mode}), payment/capture {rec.get('capture_id')}")


def mark_listed(sub_id, slug, note):
    rec = get(sub_id)
    put({**rec, "review": "listed", "listed_slug": slug, "reason": note, "reviewed_at": datetime.now(timezone.utc).isoformat()})
    print(f"Marked already listed at /agents/{slug}/. Email {rec['email']}: {note}")


def adorder(email, name, url, line="", category=None):
    if "@" not in email or not url.startswith("https://"):
        sys.exit("adorder: need a buyer email and an https:// site URL")
    if category and category not in BY_SLUG:
        sys.exit(f"adorder: unknown category {category}")
    sp = load_json("offers.json")["sponsor"]
    rid = "s" + format(int(time.time() * 1000), "x")[-9:] + os.urandom(3).hex()
    fields = {"email": email, "agent": name, "url": url, "line": line, "category": category or "", "external": "1"}
    rec = {"id": rid, "plan": "sponsor", "status": "awaiting_payment", "created": datetime.now(timezone.utc).isoformat(),
           "email": email, "fields": fields, "price_usd": sp["usd"], "manual": True}
    put(rec)
    print(rid, f"https://agentsindex.org/api/pay/{rid}")


def main(argv):
    cmd = argv[0] if argv else "list"
    if cmd in ("list", "all"):
        list_cmd(cmd == "all")
    elif cmd == "show" and len(argv) == 2:
        rec = get(argv[1])
        print(json.dumps(rec, ensure_ascii=False, indent=2))
    elif cmd == "approve" and len(argv) >= 2:
        category = argv[argv.index("--category") + 1] if "--category" in argv else None
        registry_name = argv[argv.index("--registry-name") + 1] if "--registry-name" in argv else None
        approve(argv[1], category, "--verified" in argv, "--paid-manually" in argv, registry_name)
    elif cmd == "decline" and len(argv) == 3:
        decline(argv[1], argv[2])
    elif cmd == "adorder" and len(argv) >= 4:
        category = argv[argv.index("--category") + 1] if "--category" in argv else None
        extra = [a for i, a in enumerate(argv[4:], 4) if a != "--category" and argv[i - 1] != "--category"]
        adorder(argv[1], argv[2], argv[3], extra[0] if extra else "", category)
    elif cmd == "listed" and len(argv) == 4:
        mark_listed(argv[1], argv[2], argv[3])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
