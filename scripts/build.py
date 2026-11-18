#!/usr/bin/env python3
"""Build the static site into public/ from data/registry.json + data/probes.json + data/history.json."""
import json, os, shutil, sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categories import BY_SLUG, CATEGORIES, OTHER  # noqa: E402
from model import build_record  # noqa: E402
from pages_agent import agent_page  # noqa: E402
from pages_site import about, categories_index, category, developers, home, methodology, not_found, search_page, submit  # noqa: E402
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
SHARDS = 256


def shard_of(slug):
    """FNV-1a 32-bit; src/worker.ts uses the same function to find a record."""
    h = 0x811C9DC5
    for ch in slug.encode():
        h = ((h ^ ch) * 0x01000193) & 0xFFFFFFFF
    return h % SHARDS


def listed(r):
    return r["status"] in ("online", "auth") or (r["status"] == "local" and bool(r["repository"]))


def compact(r):
    return {"id": r["id"], "slug": r["slug"], "title": r["title"], "description": r["description"][:240], "category": r["category"],
            "tags": r["tags"], "status": r["status"], "tools": len(r["tools"]), "score": r["score"],
            "url": (r["remotes"][0]["url"] if r["remotes"] else ""), "publisher": r["publisher"]["id"],
            "kw": " ".join(t["name"] for t in r["tools"][:30])}


def llms_txt(cfg, agents, by_cat):
    u = cfg["site_url"]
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
           "built_at": now.strftime("%Y-%m-%d %H:%M UTC"), "build_id": now.strftime("%Y%m%d%H%M")}
    registry, probes, hist = load("registry.json", []), load("probes.json", {}), load("history.json", {})
    agents = [build_record(s, probes.get(s["name"]), hist.get(s["name"])) for s in registry]
    seen, uniq = set(), []
    for r in sorted(agents, key=lambda r: (-r["score"], r["title"].lower())):
        if r["slug"] in seen:
            continue
        seen.add(r["slug"])
        uniq.append(r)
    agents = [r for r in uniq if listed(r)][:MAX_PAGES]
    print(f"{len(uniq)} in registry, {len(agents)} listed")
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
    urls = [("/", today), ("/categories/", today), ("/methodology/", ""), ("/submit/", ""), ("/developers/", ""), ("/about/", "")]
    for r in agents:
        same = [x for x in by_cat[r["category"]] if x["slug"] != r["slug"] and x["indexable"]][:6]
        write(f"/agents/{r['slug']}/index.html", agent_page(cfg, r, same))
        if r["indexable"]:
            urls.append((f"/agents/{r['slug']}/", r["updated"] or ""))
    for c in CATEGORIES + [OTHER]:
        items = by_cat.get(c[0], [])
        if items:
            write(f"/category/{c[0]}/index.html", category(cfg, c[0], items))
            if len(items) >= 3:
                urls.append((f"/category/{c[0]}/", today))
    write("/index.html", home(cfg, agents, by_cat))
    write("/categories/index.html", categories_index(cfg, by_cat))
    write("/search/index.html", search_page(cfg))
    write("/methodology/index.html", methodology(cfg))
    write("/submit/index.html", submit(cfg))
    write("/developers/index.html", developers(cfg))
    write("/about/index.html", about(cfg))
    write("/404.html", not_found(cfg))
    shards = defaultdict(dict)
    for r in agents:
        shards[shard_of(r["slug"])][r["slug"]] = r
    for k, v in shards.items():
        write(f"/data/a/{k}.json", json.dumps(v, ensure_ascii=False, separators=(",", ":")))
    write("/data/index.json", json.dumps([compact(r) for r in agents], ensure_ascii=False, separators=(",", ":")))
    write("/data/categories.json", json.dumps([{"slug": c[0], "name": c[1], "description": c[2], "count": len(by_cat.get(c[0], []))}
                                               for c in CATEGORIES + [OTHER]], ensure_ascii=False))
    write("/llms.txt", llms_txt(cfg, agents, by_cat))
    write("/robots.txt", robots(cfg))
    write("/sitemap.xml", sitemap(cfg, urls))
    files = sum(1 for _ in OUT.rglob("*") if _.is_file())
    from collections import Counter
    print(f"{len(agents)} agents, {len(urls)} sitemap urls, {files} files; status {dict(Counter(r['status'] for r in agents))}")
    print("categories", {k: len(v) for k, v in sorted(by_cat.items(), key=lambda kv: -len(kv[1]))})


if __name__ == "__main__":
    main()
