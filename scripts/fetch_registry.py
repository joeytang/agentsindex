#!/usr/bin/env python3
"""Pull every server from the official MCP Registry into data/registry.json (latest active versions only)."""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path

BASE = "https://registry.modelcontextprotocol.io/v0/servers"
OUT = Path(__file__).resolve().parent.parent / "data" / "registry.json"


def page(cursor):
    q = {"limit": "100", "version": "latest"}
    if cursor:
        q["cursor"] = cursor
    req = urllib.request.Request(f"{BASE}?{urllib.parse.urlencode(q)}", headers={"User-Agent": "agentsindex-bot/0.1"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # network hiccups: back off and retry
            print(f"retry {attempt}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    raise SystemExit("registry fetch failed")


def main():
    latest, cursor, n = {}, None, 0
    while True:
        d = page(cursor)
        for item in d.get("servers", []):
            n += 1
            meta = item.get("_meta", {}).get("io.modelcontextprotocol.registry/official", {})
            if meta.get("status") != "active" or not meta.get("isLatest"):
                continue
            s = item["server"]
            latest[s["name"]] = {**s, "_registry": meta}
        cursor = d.get("metadata", {}).get("nextCursor")
        if not cursor:
            break
    OUT.write_text(json.dumps(sorted(latest.values(), key=lambda s: s["name"]), ensure_ascii=False))
    remote = sum(1 for s in latest.values() if s.get("remotes"))
    print(f"scanned {n} versions, {len(latest)} latest active servers, {remote} with remotes -> {OUT}")


if __name__ == "__main__":
    main()
