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


GENERIC = {"mcp", "server", "mcp-server", "main", "api", "remote", "remote-mcp", "mcp-remote", "official", "default", "app"}
BRAND_ALIAS = {"googleapis": "google"}
TEST_RE = re.compile(r"\b(test|testing|demo|example|sample|playground|staging|sandbox)\b", re.I)


def brand(name):
    """Readable brand from the namespace: com.notion -> Notion, io.github.acme -> Acme."""
    pub = publisher(name)
    if pub["kind"] == "github":
        labels = [pub["id"]]
    else:  # maps.google.com -> ["google", "maps"]
        labels = [BRAND_ALIAS.get(x, x) for x in reversed(pub["id"].split(".")[:-1]) if x.lower() not in GENERIC | {"www"}] or [pub["id"]]
    return " ".join(w.capitalize() for lab in labels for w in re.split(r"[-_]+", lab) if w)


def nice_title(s, server_info=None):
    for t in (s.get("title"), (server_info or {}).get("title")):
        if t and t.strip().lower() not in GENERIC and len(t.strip()) <= 80:
            return t.strip()
    base = s["name"].split("/")[-1]
    if base.lower() in GENERIC:
        return brand(s["name"])
    base = re.sub(r"[-_]?(mcp|server|mcp-server)$", "", base, flags=re.I) or base
    return " ".join(w.capitalize() for w in re.split(r"[-_.]+", base) if w) or s["name"]


def _date(ts):
    return (ts or "")[:10]


def _uptime(hist):
    if not hist:
        return None
    ok = sum(1 for _, st in hist if st in ("online", "auth"))
    return round(100 * ok / len(hist))


def first_party(pub, remotes):
    """Endpoint is hosted on the publisher's own verified domain, e.g. mcp.notion.com for com.notion."""
    if pub["kind"] != "domain":
        return False
    for r in remotes:
        host = r["url"].split("/")[2].split(":")[0].lower() if "://" in r["url"] else ""
        if host == pub["id"] or host.endswith("." + pub["id"]):
            return True
    return False


def install_kind(s):
    if s.get("remotes"):
        return "remote"
    if s.get("packages"):
        return "local"
    return "none"


SECOND_LEVEL = {"co", "com", "net", "org", "gov", "ac", "edu", "ne", "or", "go"}
# Platforms where anyone can get a subdomain; their rank says nothing about the publisher.
HOSTING = {"workers.dev", "pages.dev", "vercel.app", "netlify.app", "chatgpt.site", "trycloudflare.com", "lhr.life",
           "alpic.live", "onrender.com", "fly.dev", "sslip.io", "nip.io", "railway.app", "surge.sh", "lovable.app",
           "duckdns.org", "pythonanywhere.com", "amazonaws.com", "herokuapp.com", "github.io", "azurewebsites.net",
           "run.app", "appspot.com", "web.app", "firebaseapp.com", "deno.dev", "replit.app", "repl.co", "glitch.me",
           "ngrok.io", "ngrok-free.app", "ngrok.app", "modal.run", "supabase.co", "cloudfunctions.net",
           "azurecontainerapps.io", "koyeb.app", "hf.space", "gitbook.io", "notion.site", "blogspot.com"}


def registrable(domain):
    p = domain.split(".")
    n = 3 if len(p) >= 3 and p[-2] in SECOND_LEVEL and len(p[-1]) == 2 else 2
    return ".".join(p[-n:])


def domain_rank(pub, tranco, shared=frozenset()):
    """Tranco rank of the publisher's registrable domain, unless that domain is a shared hosting platform."""
    if pub["kind"] != "domain" or not tranco:
        return None
    root = registrable(pub["id"])
    if root in HOSTING or (root != pub["id"] and root in shared):
        return None
    return tranco.get(root)


def submitted_entry(sub):
    """Registry-shaped entry for a submission we approved by hand (submitted.json)."""
    host = sub["url"].split("/")[2].split(":")[0].lower().removeprefix("www.")
    remotes = [{"type": "streamable-http", "url": sub["mcp_url"]}] if sub.get("mcp_url") else []
    return {
        # registry_name: set at review when the same server is already in the registry, so the two merge
        "name": sub.get("registry_name") or f'{".".join(reversed(host.split(".")))}/{slugify(sub["name"])}',
        "title": sub["name"],
        "description": sub["description"],
        "websiteUrl": sub["url"],
        "repository": {"url": sub["repo"]} if sub.get("repo") else None,
        "remotes": remotes,
        "_registry": {"publishedAt": sub["approved"], "updatedAt": sub.get("updated") or sub["approved"]},
        "_submitted": {"approved": sub["approved"], "category": sub.get("category"),
                       "a2a_url": sub.get("a2a_url", ""), "verified": bool(sub.get("verified")),
                       "merged": bool(sub.get("registry_name")),
                       **({"tags": sub["tags"]} if "tags" in sub else {})},
    }


def build_record(s, probe, hist, tranco=None, shared=frozenset(), pub_counts=None):
    tools = (probe or {}).get("tools") or []
    primary, tags = classify(s["name"], s.get("title", ""), s.get("description", ""), [t["name"] for t in tools])
    sub = s.get("_submitted")
    if sub and sub.get("category"):
        primary = sub["category"]
    if sub and "tags" in sub:  # set by hand at review, e.g. when the publisher corrects them
        tags = sub["tags"]
    tags = [t for t in tags if t != primary]
    reg = s.get("_registry", {})
    repo = (s.get("repository") or {}).get("url") or ""
    status = (probe or {}).get("status") or ("local" if s.get("packages") else "unknown")
    rec = {
        "id": s["name"],
        "slug": slugify(s["name"]),
        "title": nice_title(s, (probe or {}).get("server_info")),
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
        "history": [[t[:10], st] for t, st in (hist or [])[-30:]],
        "tools": tools,
        "server_info": (probe or {}).get("server_info") or {},
        "category": primary,
        "tags": tags,
        "kind": install_kind(s),
        "source": "submitted" if sub else "registry",
        "submitted": sub or {},
    }
    # A submitted domain is only as good as our review, so it earns first-party credit only once we verified it.
    # A submission merged into a registry entry keeps the registry's own domain verification of that namespace.
    rec["first_party"] = first_party(rec["publisher"], rec["remotes"]) and (not sub or sub["verified"] or sub.get("merged", False))
    rec["domain_rank"] = domain_rank(rec["publisher"], tranco, shared)
    rec["publisher_servers"] = (pub_counts or {}).get(rec["publisher"]["id"], 1)
    rec["score"] = score(rec)
    rec["indexable"] = rec["status"] in ("online", "auth", "local") or bool(rec["repository"] or rec["website"])
    return rec


def score(r):
    """Evidence score 0-100. Published in /methodology; nobody can pay to change it.
    Every part is capped so the parts add up to exactly 100 and a perfect score stays rare."""
    live = r["status"] in ("online", "auth")
    # A sign-in endpoint that answers 401 is as alive as an open one.
    pts = {"online": 26, "auth": 26, "local": 12, "unknown": 4, "down": 0}.get(r["status"], 0)
    if r["uptime"] is not None and r["checks"] >= 3:
        pts += 10 * r["uptime"] / 100
    elif live:
        pts += 5
    if live and r["latency_ms"]:
        pts += 4 * min(1, max(0, (3000 - float(r["latency_ms"])) / 2000))  # 1 s or faster earns all 4
    tools = r["tools"]
    # Sign-in endpoints hide their tools from anonymous probes; give them the midpoint instead.
    if r["status"] == "auth" and not tools:
        pts += 7
    elif tools:
        pts += 8 * min(1, math.log2(1 + len(tools)) / math.log2(25))  # 24 tools earn all 8
        pts += 4 * sum(len(t.get("description") or "") >= 40 for t in tools) / len(tools)
        pts += 2 * sum(bool(t.get("title")) for t in tools) / len(tools)
    rank = r.get("domain_rank")
    if rank:
        pts += 20 * min(1, max(0, (6.3 - math.log10(rank)) / 4))  # ~top 200 earns all 20, top 1M about 1.5
    pts += 6 if r["first_party"] else 0
    pts += 5 if r["repository"] else 0
    pts += 3 if r["website"] else 0
    pts += 4 if r["publisher"]["kind"] == "domain" else 2
    if r["updated"]:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["updated"] + "T00:00:00+00:00")).days
        pts += 5 * min(1, max(0, (365 - age) / 335))  # within 30 days earns all 5, a year old earns 0
    d = len(r["description"])
    pts += 3 if d >= 100 else 1.5 if d >= 40 else 0
    # Namespaces that bulk-publish hundreds of generated wrappers: we can't tell their servers apart.
    n = r.get("publisher_servers") or 1
    if n > 10:
        pts -= min(8, 2 * math.log2(n / 10))
    if TEST_RE.search(r["id"].split("/")[-1].replace("-", " ").replace("_", " ") + " " + r["title"]):
        pts -= 25
    return max(0, round(min(100, pts)))
