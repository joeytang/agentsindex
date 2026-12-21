"""Listing badges. Evidence badges (Official, Popular, New) come from public data;
Sponsored and Partner come from promotions.json and never change the evidence score."""
from datetime import date, timedelta

from signals import github_repo

NEW_DAYS = 30
POPULAR_STARS = 500
POPULAR_RANK = 10_000  # publisher domain in the Tranco top 10k

LABEL = {"sponsored": "Sponsored", "partner": "Partner", "official": "Official", "popular": "Popular", "new": "New"}
HINT = {"sponsored": "Paid placement, shown in labeled slots only. Does not change the evidence score.",
        "partner": "Publisher has claimed this listing and works with us.",
        "official": "Endpoint is hosted on the publisher's own verified domain, and that domain is in the Tranco top 1M.",
        "popular": f"{POPULAR_STARS}+ GitHub stars, or the publisher's domain is in the Tranco top {POPULAR_RANK:,}.",
        "new": f"First appeared in the official MCP Registry in the last {NEW_DAYS} days."}


def active_promotions(promos, today):
    sponsored = {}
    for p in promos.get("sponsored", []):
        if p.get("until", "") >= today:
            # The homepage run can be shorter than the category run (home_until).
            home = p.get("home", False) and p.get("home_until", p.get("until", "")) >= today
            sponsored[p["agent"]] = {**p, "home": home}
    partners = {p["agent"] for p in promos.get("partners", [])}
    return sponsored, partners


def apply(agents, first_seen, stars, promos, today=None):
    """Return new records with first_seen, stars and badges filled in."""
    today = today or date.today().isoformat()
    new_since = (date.fromisoformat(today) - timedelta(days=NEW_DAYS)).isoformat()
    sponsored, partners = active_promotions(promos, today)
    out = []
    for r in agents:
        reg_seen = first_seen.get(r["id"])
        seen = reg_seen or (r["published"] if r["source"] == "submitted" else None)
        star = stars.get(github_repo(r["repository"]) or "", 0)
        badges = [b for b, on in (
            ("sponsored", r["slug"] in sponsored),
            ("partner", r["slug"] in partners),
            ("official", r["first_party"] and r["domain_rank"] is not None),
            ("popular", star >= POPULAR_STARS or (r["domain_rank"] or 10**9) <= POPULAR_RANK),
            ("new", bool(reg_seen) and reg_seen >= new_since),
        ) if on]
        out.append({**r, "first_seen": seen, "stars": star, "badges": badges,
                    "sponsor": sponsored.get(r["slug"])})
    return out
