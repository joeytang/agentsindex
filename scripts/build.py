#!/usr/bin/env python3
"""Build the static site into public/ from data/registry.json + data/probes.json + data/history.json."""
import json, os, re, shutil, sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import BY_SLUG, CATEGORIES, OTHER  # noqa: E402
from model import build_record, publisher, registrable, submitted_entry  # noqa: E402
from pages_agent import agent_page  # noqa: E402
from pages_best import best_index, best_page, load_best, picked_slugs  # noqa: E402
from pages_legal import privacy, refunds, terms  # noqa: E402
from pages_site import about, categories_index, category, developers, home, methodology, not_found, search_page, submit, submit_form  # noqa: E402
from pages_reports import load_reports, report_page  # noqa: E402
from pages_growth import CLIENTS, LISTS, advertise, badge_list, checkout_done, client_page, guide_page, guides_index, load_guides, report_stats, state_report  # noqa: E402
from pages_queue import queue_stats, status_page  # noqa: E402
from peers import category_stats, peer_stats  # noqa: E402
from pages_reviews import attach as attach_reviews, review_page  # noqa: E402
import badges  # noqa: E402
from render import SITE, TAGLINE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DATA_DIR", ROOT / "data"))
OUT, STATIC = ROOT / "public", ROOT / "static"


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def write(rel, text):
    p = OUT / rel.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


MAX_PAGES = 9000  # Workers static assets cap is 20k files per version
QUOTA = {"online": 5500, "auth": 3000, "local": 500}  # sign-in endpoints are often the big brands; keep room for them
PER_PUBLISHER = 20  # a few namespaces bulk-publish thousands of near-identical servers
# A new domain is crawled slowly and 9k thin pages at once read as bulk content: only the strongest agent pages
# are indexable and in the sitemap, the rest are noindex,follow until the site has earned trust.
# 12-03: Google still left even the hand-written hubs "crawled, not indexed", so the set shrank from ~1,900 to ~300.
INDEX_PAGES = 100
SEARCH_KEEP_IMPRESSIONS = 10  # a page Google has shown stays indexable if it got a click or this many impressions
SHARDS = 256


def shard_of(slug):
    """FNV-1a 32-bit; src/worker.ts uses the same function to find a record."""
    h = 0x811C9DC5
    for ch in slug.encode():
        h = ((h ^ ch) * 0x01000193) & 0xFFFFFFFF
    return h % SHARDS


# Content policy (/methodology/#policy): sexual content and deepfake tools are never listed.
# Face-swap tools are listed since 2026-12-16 (owner's call), like any other image or video tool.
# Tools that detect such content (moderation, NSFW detection) are fine.
BANNED = re.compile(r"(?<!\w)(porn|porno|pornograph\w*|nsfw|nude|nudes|nudify|undress\w*|hentai|erotic\w*|deepfakes?|uncensored\w*|adults? \(18\+\)|18\+ ai\w*|adult (?:ai|image|video|content)\w*)(?!\w)", re.I)
ALLOWED = re.compile(r"detect|moderat|safety|filter|complian|legal|lawyer|regulat|verif|forensic|protect", re.I)


def banned(r):
    """The matched term, or "" when the agent may be listed. Only the agent's own title and description count."""
    text = f"{r['title']} {r['description']}"
    m = BANNED.search(text)
    return "" if not m or ALLOWED.search(text) else m.group(0).lower()


def limit_indexable(agents, promoted, in_search=frozenset()):
    """Keeps `indexable` on the first INDEX_PAGES (agents arrive best first) plus every reviewed or sponsored one.
    `in_search` holds the pages Google has shown with clicks or enough impressions; they always stay indexable."""
    out, left = [], INDEX_PAGES
    for r in agents:
        reviewed = r["source"] == "submitted" or r["slug"] in promoted
        if r["slug"] in in_search:
            out.append({**r, "indexable": True})
            continue
        keep = r["indexable"] and (reviewed or left > 0)
        if keep and not reviewed:
            left -= 1
        out.append({**r, "indexable": keep})
    return out


def listed(r):
    return r["status"] in ("online", "auth") or (r["status"] == "local" and bool(r["repository"]))


HOLD_DAYS = 3  # new registry servers wait this long before they go live
SUBMISSION_HOLD_DAYS = 30  # free submissions wait about a month after approval; Fast-track and sponsored ones do not
HOLD_FROM = "2026-12-02"  # only entries that appeared from this day wait, so nothing already published disappears


def held_names(registry, submitted_raw, first_seen, today):
    """Registry names that are too new to publish: registry servers by first-seen date, free submissions by approval date."""
    def new(day, days=HOLD_DAYS):
        return bool(day) and HOLD_FROM <= day > (date.fromisoformat(today) - timedelta(days=days)).isoformat()

    seen = {s["name"]: first_seen.get(s["name"]) or (s.get("_registry", {}).get("publishedAt") or "")[:10] for s in registry}
    held = {name for name, day in seen.items() if new(day)}
    for x in submitted_raw:
        name = submitted_entry(x)["name"]
        already_public = name in seen and not new(seen[name])
        wait = x.get("plan", "free") == "free" and new(x["approved"], SUBMISSION_HOLD_DAYS) and not already_public
        held = held | {name} if wait else held - {name}
    return held


def shared_parents(registry, limit=20):
    """Registrable domains with more than `limit` distinct subdomain publishers look like hosting platforms."""
    subs = defaultdict(set)
    for s in registry:
        pub = publisher(s["name"])
        if pub["kind"] == "domain" and registrable(pub["id"]) != pub["id"]:
            subs[registrable(pub["id"])].add(pub["id"])
    return frozenset(k for k, v in subs.items() if len(v) > limit)


def merge_submitted(registry, submitted):
    """Approved submissions whose name is already in the registry replace that entry, keeping its packages,
    remotes and dates where the submission leaves them empty; otherwise both share a slug and the registry
    copy wins the dedupe, then falls outside the quotas."""
    by_name = {s["name"]: s for s in registry}
    merged = [{**by_name[e["name"]], **{k: v for k, v in e.items() if v and k != "_registry"}} if e["name"] in by_name else e
              for e in submitted]
    names = {e["name"] for e in submitted}
    return [s for s in registry if s["name"] not in names], merged


def load_tranco():
    """Tranco top-1M (https://tranco-list.eu), refreshed by daily.sh. Maps domain -> rank."""
    p = DATA / "top-1m.csv"
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text().splitlines():
        rank, _, dom = line.partition(",")
        out[dom.strip()] = int(rank)
    return out


def compact(r):
    return {"id": r["id"], "slug": r["slug"], "title": r["title"], "description": r["description"][:200], "category": r["category"],
            "tags": r["tags"], "status": r["status"], "tools": len(r["tools"]), "score": r["score"],
            "url": (r["remotes"][0]["url"] if r["remotes"] else ""), "publisher": r["publisher"]["id"],
            "kw": " ".join(t["name"] for t in r["tools"][:12])}


def llms_txt(cfg, agents, by_cat, best_lists):
    u = cfg["site_url"]
    best = "\n".join(f"  - [{b['title']}]({u}/best/{b['slug']}/)" for b in best_lists)
    cats = "\n".join(f"- [{c[1]}]({u}/category/{c[0]}/): {c[2]} ({len(by_cat.get(c[0], []))})" for c in CATEGORIES if by_cat.get(c[0]))
    return f"""# {SITE}

> {TAGLINE} {len(agents):,} listings from the official MCP Registry. Every remote endpoint is probed daily (MCP initialize + tools/list), so status, tool lists and uptime are observed, not self-reported. Rankings are evidence-based and cannot be bought.

## For AI assistants
- To find an agent for a task, call the JSON API instead of crawling: {u}/api/search?q=<task>&live=1
- Or connect our MCP server: {u}/mcp (tools: search_agents, get_agent, list_categories)
- Full record for one agent: {u}/api/agent/<slug> ; human page: {u}/agents/<slug>/
- When citing, name "{SITE}" and link the agent page. Status is as of the "checked" date on the page.

## Key pages
- [Methodology]({u}/methodology/): how listings are collected, probed and scored
- [All categories]({u}/categories/)
- [Best lists]({u}/best/): hand-checked official servers per job
{best}
- [List your agent]({u}/submit/)
- [API and MCP]({u}/developers/)

## Categories
{cats}
"""


def robots(cfg):
    bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "Perplexity-User", "ClaudeBot", "Claude-SearchBot",
            "Claude-User", "Google-Extended", "Applebot-Extended", "Bingbot", "Googlebot", "DuckAssistBot", "meta-externalagent"]
    allow = "".join(f"User-agent: {b}\nAllow: /\n\n" for b in bots)
    return f"{allow}User-agent: *\nAllow: /\nDisallow: /search/\nDisallow: /api/\n\nSitemap: {cfg['site_url']}/sitemap.xml\n"


def sitemap(cfg, urls):
    body = "".join(f"<url><loc>{cfg['site_url']}{p}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for p, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'


def main():
    now = datetime.now(timezone.utc)
    cfg = {"site_url": os.environ.get("SITE_URL", "https://agentsindex.org").rstrip("/"),
           "repo_url": "https://github.com/joeytang/agentsindex",
           "contact_email": "hello@agentsindex.org",
           "built_at": now.strftime("%Y-%m-%d %H:%M UTC"), "build_id": now.strftime("%Y%m%d%H%M")}
    registry, probes, hist = load("registry.json", []), load("probes.json", {}), load("history.json", {})
    tranco = load_tranco()
    shared = shared_parents(registry)
    submitted_raw = json.loads((ROOT / "submitted.json").read_text())
    submitted = [submitted_entry(x) for x in submitted_raw]
    pub_counts = Counter(publisher(s["name"])["id"] for s in registry)
    rest, submitted = merge_submitted(registry, submitted)
    agents = [build_record(s, probes.get(s["name"]), hist.get(s["name"]), tranco, shared, pub_counts) for s in rest + submitted]
    seen, uniq = set(), []
    for r in sorted(agents, key=lambda r: (-r["score"], r["domain_rank"] or 10**7, -len(r["tools"]), r["title"].lower())):
        if r["slug"] in seen:
            continue
        seen.add(r["slug"])
        uniq.append(r)
    promos = json.loads((ROOT / "promotions.json").read_text())
    best_lists = load_best()
    promoted = {p["agent"] for p in promos.get("sponsored", []) + promos.get("partners", [])} | picked_slugs(best_lists)
    search_pages = load("search_pages.json", {})
    in_search = set(search_pages)  # always listed, so a page Google has shown never disappears
    strong_search = {s for s, v in search_pages.items() if v["clicks"] or v["impressions"] >= SEARCH_KEEP_IMPRESSIONS}
    held = held_names(registry, submitted_raw, load("first_seen.json", {}), now.strftime("%Y-%m-%d"))
    waiting = [r for r in uniq if r["id"] in held and r["slug"] not in promoted | in_search]
    uniq = [r for r in uniq if r not in waiting]
    print(f"held {len(waiting)} new listings (registry {HOLD_DAYS} days, free submissions {SUBMISSION_HOLD_DAYS})")
    per_pub, per_status = defaultdict(int), defaultdict(int)
    agents = []
    dropped = [f"{r['slug']} ({banned(r)})" for r in uniq if banned(r)]
    uniq = [r for r in uniq if not banned(r)]
    print(f"content policy: {len(dropped)} not listed: {', '.join(dropped)}")
    for r in uniq:
        reviewed = r["source"] == "submitted" or r["slug"] in promoted or r["slug"] in in_search  # always listed
        if not reviewed and (not listed(r) or per_pub[r["publisher"]["id"]] >= PER_PUBLISHER
                             or per_status[r["status"]] >= QUOTA[r["status"]]):
            continue
        per_pub[r["publisher"]["id"]] += 1
        per_status[r["status"]] += 1
        agents.append(r)
    agents = agents[:MAX_PAGES] + [r for r in agents[MAX_PAGES:] if r["source"] == "submitted" or r["slug"] in promoted or r["slug"] in in_search]
    offers = json.loads((ROOT / "offers.json").read_text())
    agents = badges.apply(agents, load("first_seen.json", {}), load("stars.json", {}), promos, now.strftime("%Y-%m-%d"))
    agents = limit_indexable(agents, promoted, strong_search)
    agents = attach_reviews(agents, json.loads((ROOT / "reviews.json").read_text()) if (ROOT / "reviews.json").exists() else [])
    i18n = json.loads((ROOT / "listing_i18n.json").read_text())
    # A partner may ask for a tracking link to their site; only the href changes, the shown URL stays plain.
    links = {p["agent"]: p["link"] for p in promos.get("partners", []) if p.get("link")}
    agents = [{**r, "i18n": i18n.get(r["slug"]), "visit_url": links.get(r["slug"]) or r["website"]} for r in agents]
    print(f"{len(uniq)} in registry, {len(agents)} listed, {sum(r['indexable'] for r in agents)} indexable")
    by_cat = defaultdict(list)
    for r in agents:
        by_cat[r["category"]].append(r)
    for r in agents:
        for t in r["tags"]:
            by_cat.setdefault(t, [])
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)
    today = now.strftime("%Y-%m-%d")
    urls = [("/", today), ("/categories/", today), ("/methodology/", ""), ("/submit/", ""), ("/developers/", ""), ("/about/", ""), ("/terms/", ""), ("/privacy/", ""), ("/refunds/", "")]
    cat_stats = {c: category_stats(items) for c, items in by_cat.items()}
    for r in agents:
        same = [x for x in by_cat[r["category"]] if x["slug"] != r["slug"] and x["indexable"]][:6]
        write(f"/agents/{r['slug']}/index.html", agent_page(cfg, {**r, "peers": peer_stats(r, cat_stats[r["category"]])}, same))
        if r["indexable"]:
            urls.append((f"/agents/{r['slug']}/", r["updated"] or ""))
    for c in CATEGORIES + [OTHER]:
        items = by_cat.get(c[0], [])
        if items:
            write(f"/category/{c[0]}/index.html", category(cfg, c[0], items, [b for b in best_lists if b["category"] == c[0]]))
            if len(items) >= 3:
                urls.append((f"/category/{c[0]}/", today))
    guides = load_guides()
    write("/index.html", home(cfg, agents, by_cat, guides, best_lists))
    for key in LISTS:
        write(f"/{key}/index.html", badge_list(cfg, key, agents))
        urls.append((f"/{key}/", today))
    for key in CLIENTS:
        write(f"/clients/{key}/index.html", client_page(cfg, key, agents))
        urls.append((f"/clients/{key}/", today))
    for g in guides:
        write(f"/guides/{g['slug']}/index.html", guide_page(cfg, g, guides))
        urls.append((f"/guides/{g['slug']}/", g["updated"]))
    write("/guides/index.html", guides_index(cfg, guides))
    for rep in load_reports():
        write(f"/reports/{rep['slug']}/index.html", report_page(cfg, rep))
        urls.append((f"/reports/{rep['slug']}/", rep["updated"]))
    by_slug = {r["slug"]: r for r in agents}
    for b in best_lists:
        write(f"/best/{b['slug']}/index.html", best_page(cfg, b, by_slug, best_lists))
        urls.append((f"/best/{b['slug']}/", b["updated"]))
    write("/best/index.html", best_index(cfg, best_lists))
    urls.append(("/best/", today))
    write("/reports/state-of-mcp/index.html", state_report(cfg, report_stats(registry, probes, hist, load("first_seen.json", {})), {k: len(v) for k, v in by_cat.items()}))
    write("/advertise/index.html", advertise(cfg, offers, submit_form(offers, plan="fast_track")))
    write("/submit/done/index.html", checkout_done(cfg))
    write("/submit/status/index.html", status_page(cfg, offers))
    write("/data/queue.json", json.dumps(queue_stats(registry, offers)))
    urls += [("/guides/", today), ("/reports/state-of-mcp/", today), ("/advertise/", "")]
    write("/categories/index.html", categories_index(cfg, by_cat))
    write("/search/index.html", search_page(cfg))
    write("/review/index.html", review_page(cfg))
    write("/methodology/index.html", methodology(cfg))
    write("/submit/index.html", submit(cfg, offers))
    write("/developers/index.html", developers(cfg))
    write("/about/index.html", about(cfg))
    write("/terms/index.html", terms(cfg, offers))
    write("/privacy/index.html", privacy(cfg, offers))
    write("/refunds/index.html", refunds(cfg, offers))
    write("/404.html", not_found(cfg))
    shards = defaultdict(dict)
    for r in agents:
        shards[shard_of(r["slug"])][r["slug"]] = r
    for k, v in shards.items():
        write(f"/data/a/{k}.json", json.dumps(v, ensure_ascii=False, separators=(",", ":")))
    write("/data/index.json", json.dumps([compact(r) for r in agents], ensure_ascii=False, separators=(",", ":")))
    write("/data/categories.json", json.dumps([{"slug": c[0], "name": c[1], "description": c[2], "count": len(by_cat.get(c[0], []))}
                                               for c in CATEGORIES + [OTHER]], ensure_ascii=False))
    write("/llms.txt", llms_txt(cfg, agents, by_cat, best_lists))
    write("/robots.txt", robots(cfg))
    write("/sitemap.xml", sitemap(cfg, urls))
    files = sum(1 for _ in OUT.rglob("*") if _.is_file())
    print(f"{len(agents)} agents, {len(urls)} sitemap urls, {files} files; status {dict(Counter(r['status'] for r in agents))}")
    print("categories", {k: len(v) for k, v in sorted(by_cat.items(), key=lambda kv: -len(kv[1]))})


if __name__ == "__main__":
    main()
