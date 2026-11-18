#!/usr/bin/env python3
"""Extra public signals for badges: when a server first appeared, and GitHub stars.

data/first_seen.json  {registry name: YYYY-MM-DD}   kept across runs, never overwritten
data/stars.json       {github owner/repo: stars}    refreshed every run

GitHub needs a token (GITHUB_TOKEN); without one stars are skipped and the old file kept.
"""
import json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers/{}/versions"
UA = "AgentsIndexBot/0.1 (+https://agentsindex.org/methodology)"
RECENT_DAYS = 45  # only look up version history for servers whose latest version is this recent
GH_REPO = re.compile(r"github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/|$)")


def get_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def earliest_publish(name):
    try:
        body = get_json(REGISTRY.format(urllib.parse.quote(name, safe="")))
    except Exception:
        return None
    dates = [s["_meta"]["io.modelcontextprotocol.registry/official"]["publishedAt"][:10]
             for s in body.get("servers", []) if s.get("_meta", {}).get("io.modelcontextprotocol.registry/official")]
    return min(dates) if dates else None


def update_first_seen(registry):
    path = DATA / "first_seen.json"
    seen = json.loads(path.read_text()) if path.exists() else {}
    cutoff = (date.today() - timedelta(days=RECENT_DAYS)).isoformat()
    todo = []
    for s in registry:
        if s["name"] in seen:
            continue
        published = (s.get("_registry", {}).get("publishedAt") or "")[:10]
        if published and published < cutoff:
            seen[s["name"]] = published  # latest version is already old, so the first one is older still
        else:
            todo.append(s["name"])
    with ThreadPoolExecutor(max_workers=16) as pool:
        for name, first in zip(todo, pool.map(earliest_publish, todo)):
            seen[name] = first or date.today().isoformat()
    path.write_text(json.dumps(seen, separators=(",", ":"), sort_keys=True))
    print(f"first_seen: {len(seen)} known, {len(todo)} looked up", file=sys.stderr)


def github_repo(url):
    m = GH_REPO.search(url or "")
    return f"{m.group(1)}/{m.group(2)}".lower() if m else None


def update_stars(registry, token):
    repos = sorted({r for r in (github_repo((s.get("repository") or {}).get("url")) for s in registry) if r})
    stars = {}
    for i in range(0, len(repos), 80):
        chunk = repos[i:i + 80]
        fields = " ".join(f'r{j}: repository(owner: {json.dumps(o)}, name: {json.dumps(n)}) {{ stargazerCount }}'
                          for j, (o, n) in enumerate(r.split("/", 1) for r in chunk))
        try:
            body = get_json("https://api.github.com/graphql", json.dumps({"query": f"{{ {fields} }}"}).encode(),
                            {"Authorization": f"bearer {token}", "Content-Type": "application/json"})
        except Exception as ex:
            print(f"stars chunk {i}: {ex}", file=sys.stderr)
            continue
        for j, repo in enumerate(chunk):
            node = (body.get("data") or {}).get(f"r{j}")
            if node:
                stars[repo] = node["stargazerCount"]
    (DATA / "stars.json").write_text(json.dumps(stars, separators=(",", ":"), sort_keys=True))
    print(f"stars: {len(stars)} of {len(repos)} repos", file=sys.stderr)


def main():
    registry = json.loads((DATA / "registry.json").read_text())
    update_first_seen(registry)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        update_stars(registry, token)
    else:
        print("stars: no GITHUB_TOKEN, keeping old data", file=sys.stderr)


if __name__ == "__main__":
    main()
