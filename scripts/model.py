"""Turn raw registry entries + probe results into normalized agent records."""
import math, re
from datetime import datetime, timezone

from categories import classify

GITHUB_NS = ("io.github.", "com.github.")


def slugify(name):
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", name.lower())).strip("-")[:120]


def publisher(name):
    """Registry names are '<namespace>/<server>'. Namespace is reverse-DNS or io.github.<user>."""
    ns = name.split("/", 1)[0]
    for p in GITHUB_NS:
        if ns.startswith(p):
            user = ns[len(p):]
            return {"kind": "github", "id": user, "label": f"@{user} on GitHub", "url": f"https://github.com/{user}"}
    domain = ".".join(reversed(ns.split(".")))
    return {"kind": "domain", "id": domain, "label": domain, "url": f"https://{domain}"}


def nice_title(s):
    if s.get("title"):
        return s["title"].strip()
    base = s["name"].split("/")[-1]
    base = re.sub(r"[-_]?(mcp|server|mcp-server)$", "", base, flags=re.I) or base
    return " ".join(w.capitalize() for w in re.split(r"[-_.]+", base) if w) or s["name"]


def _date(ts):
    return (ts or "")[:10]


def _uptime(hist):
    if not hist:
        return None
    ok = sum(1 for _, st in hist if st in ("online", "auth"))
    return round(100 * ok / len(hist))


def install_kind(s):
    if s.get("remotes"):
        return "remote"
    if s.get("packages"):
        return "local"
    return "none"


def build_record(s, probe, hist):
    tools = (probe or {}).get("tools") or []
    primary, tags = classify(s["name"], s.get("title", ""), s.get("description", ""), [t["name"] for t in tools])
    reg = s.get("_registry", {})
    repo = (s.get("repository") or {}).get("url") or ""
    status = (probe or {}).get("status") or ("local" if s.get("packages") else "unknown")
    rec = {
        "id": s["name"],
        "slug": slugify(s["name"]),
        "title": nice_title(s),
        "description": (s.get("description") or "").strip(),
        "version": s.get("version", ""),
        "publisher": publisher(s["name"]),
        "website": s.get("websiteUrl") or "",
        "repository": repo,
        "remotes": [r for r in (s.get("remotes") or []) if r.get("url")],
        "packages": s.get("packages") or [],
        "published": _date(reg.get("publishedAt")),
        "updated": _date(reg.get("updatedAt")),
        "status": status,
        "auth": (probe or {}).get("auth") or ("required" if status == "auth" else ""),
        "latency_ms": (probe or {}).get("ms"),
        "checked": _date((probe or {}).get("checked_at")),
        "uptime": _uptime(hist),
        "checks": len(hist or []),
        "tools": tools,
        "server_info": (probe or {}).get("server_info") or {},
        "category": primary,
        "tags": tags,
        "kind": install_kind(s),
    }
    rec["score"] = score(rec)
    rec["indexable"] = rec["status"] in ("online", "auth", "local") or bool(rec["repository"] or rec["website"])
    return rec


def score(r):
    """Evidence score 0-100. Published in /methodology; nobody can pay to change it."""
    pts = {"online": 40, "auth": 30, "local": 18, "unknown": 5, "down": 0}.get(r["status"], 0)
    pts += min(20, 6 * math.log2(1 + len(r["tools"])))
    if r["uptime"] is not None and r["checks"] >= 3:
        pts += 10 * r["uptime"] / 100
    elif r["status"] in ("online", "auth"):
        pts += 5
    pts += 8 if r["repository"] else 0
    pts += 6 if r["website"] else 0
    pts += 6 if r["publisher"]["kind"] == "domain" else 3
    if r["updated"]:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["updated"] + "T00:00:00+00:00")).days
        pts += 10 if age < 60 else 6 if age < 180 else 2
    if len(r["description"]) >= 40:
        pts += 4
    return round(min(100, pts))
