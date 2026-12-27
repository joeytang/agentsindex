"""Growth pages: badge lists, per-client lists, guides, the State of MCP report, advertise and checkout return."""
import json, re
from collections import Counter
from pathlib import Path
from datetime import date, timedelta
from statistics import median

from categories import BY_SLUG
from render import SITE, breadcrumbs, card, e, page

GUIDES_DIR = Path(__file__).resolve().parent.parent / "content" / "guides"
LIVE = ("online", "auth")


# ---------- badge lists ----------

LISTS = {
    "new": ("New AI agents and MCP servers", "Agents that first appeared in the official MCP Registry in the last 30 days and answer our probe, newest first.",
            lambda r: "new" in r["badges"] and r["status"] in LIVE, lambda r: (r["first_seen"], r["score"])),
    "popular": ("Popular AI agents and MCP servers", "Agents with 500+ GitHub stars or from publishers whose domain is in the Tranco top 10,000.",
                lambda r: "popular" in r["badges"], lambda r: (max(r["stars"], 0) + (200_000 - min(r["domain_rank"] or 200_000, 200_000)) // 40, r["score"])),
    "official": ("Official MCP servers from companies", "Endpoints hosted on the publisher's own registry-verified domain, ordered by how widely used that domain is.",
                 lambda r: "official" in r["badges"], lambda r: (-(r["domain_rank"] or 10**9), r["score"])),
}


def badge_list(cfg, key, agents, limit=150):
    title, lede, keep, order = LISTS[key]
    items = sorted((r for r in agents if keep(r)), key=order, reverse=True)
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), (title, "")])
    list_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": title, "numberOfItems": min(len(items), limit),
               "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{cfg['site_url']}/agents/{r['slug']}/", "name": r["title"]}
                                   for i, r in enumerate(items[:50])]}
    extra = ""
    if key == "new":
        extra = '<p class="muted">Updated daily. Want yours here? <a href="/guides/publish-mcp-server-to-official-registry/">Publish to the registry</a> or <a href="/submit/">submit it</a>.</p>'
    body = f"""{crumb_html}<h1>{e(title)}</h1><p class="lede">{e(lede)} {len(items):,} in total.</p>{extra}
<ul class="cards">{''.join(card(r) for r in items[:limit])}</ul>"""
    year = cfg["built_at"][:4]
    return page(cfg, f"/{key}/", f"{title} ({year}) | {SITE}", f"{lede} {len(items):,} listed.", body, ld=(list_ld, crumb_ld))


# ---------- per-client pages ----------

CLIENTS = {
    "claude-code": ("Claude Code", True, "add-mcp-server-to-claude-code",
                    "claude mcp add --transport http <name> <url>"),
    "cursor": ("Cursor", True, "add-mcp-server-to-cursor",
               '{\n  "mcpServers": {\n    "<name>": { "url": "<url>" }\n  }\n}'),
    "vscode": ("VS Code", True, "add-mcp-server-to-vs-code",
               '{\n  "servers": {\n    "<name>": { "type": "http", "url": "<url>" }\n  }\n}'),
    "claude": ("Claude (claude.ai)", False, "add-custom-connector-to-claude",
               "Connectors → Add custom connector → paste the server URL"),
    "chatgpt": ("ChatGPT", False, "use-mcp-in-chatgpt",
                "Add a custom MCP server (developer mode) → paste the server URL"),
}


def client_page(cfg, key, agents, limit=120):
    name, local_ok, guide, snippet = CLIENTS[key]
    ok = ("online", "auth", "local") if local_ok else LIVE
    items = [r for r in agents if r["status"] in ok]
    items.sort(key=lambda r: (-r["score"], r["domain_rank"] or 10**7))
    by_cat = Counter(r["category"] for r in items)
    cats = " · ".join(f'<a href="/category/{c}/">{e(BY_SLUG[c][1])}</a> ({n})' for c, n in by_cat.most_common(10) if c in BY_SLUG)
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), (f"MCP servers for {name}", "")])
    scope = "remote endpoints and local packages" if local_ok else "remote endpoints only (this client cannot run local servers)"
    body = f"""{crumb_html}<h1>Best MCP servers for {e(name)}</h1>
<p class="lede">{len(items):,} MCP servers that work with {e(name)}: {scope}. Ranked by our <a href="/methodology/#score">evidence score</a>; every page has the exact setup for {e(name)}.</p>
<h2>How to add one</h2><pre><code>{e(snippet)}</code></pre>
<p>Full walkthrough: <a href="/guides/{guide}/">{e(name)} MCP setup guide</a>.</p>
<p class="muted">Top categories: {cats}</p>
<h2>Top {min(limit, len(items))}</h2><ul class="cards">{''.join(card(r) for r in items[:limit])}</ul>"""
    year = cfg["built_at"][:4]
    return page(cfg, f"/clients/{key}/", f"Best MCP servers for {name} ({year}): setup and top picks",
                f"{len(items):,} MCP servers that work with {name}, ranked by live status and tools, with copy-paste setup.", body, ld=(crumb_ld,))


# ---------- guides ----------

def load_guides():
    guides = []
    for f in sorted(GUIDES_DIR.glob("*.html")):
        text = f.read_text()
        m = re.match(r"<!--\s*(\{.*?\})\s*-->\s*", text, re.S)
        if not m:
            continue
        meta = json.loads(m.group(1))
        guides.append({**meta, "body": text[m.end():]})
    return guides


def guide_page(cfg, g, others):
    path = f"/guides/{g['slug']}/"
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), ("Guides", "/guides/"), (g["title"], "")])
    article = {"@context": "https://schema.org", "@type": "TechArticle", "headline": g["title"], "description": g["description"],
               "dateModified": g["updated"], "author": {"@type": "Organization", "name": SITE, "url": cfg["site_url"] + "/"},
               "publisher": {"@type": "Organization", "name": SITE}, "mainEntityOfPage": cfg["site_url"] + path}
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in g.get("faq", [])]}
    faq = "".join(f"<h3>{e(q['q'])}</h3><p>{e(q['a'])}</p>" for q in g.get("faq", []))
    more = "".join(f'<li><a href="/guides/{e(o["slug"])}/">{e(o["title"])}</a></li>' for o in others if o["slug"] != g["slug"])
    body = f"""{crumb_html}<article class="prose"><h1>{e(g['title'])}</h1><p class="muted">Updated {e(g['updated'])}</p>
{g['body']}
{f'<h2>FAQ</h2>{faq}' if faq else ''}</article>
<section><h2>More guides</h2><ul class="links">{more}</ul></section>"""
    return page(cfg, path, g["title"], g["description"], body, ld=(article, faq_ld, crumb_ld))


def guides_index(cfg, guides):
    items = "".join(f'<li><a href="/guides/{e(g["slug"])}/"><strong>{e(g["title"])}</strong></a><p>{e(g["description"])}</p></li>' for g in guides)
    body = f'<h1>Guides</h1><p class="lede">Practical guides to MCP servers and AI agents: setup in each client, publishing, discovery and security.</p><ul class="cats wide">{items}</ul><p>Data reports: <a href="/reports/100k-mcp-registry-census/">100,000+ MCP registry census (Dec 2026)</a>, <a href="/reports/mcp-uptime/">two weeks of MCP endpoint uptime</a> and the <a href="/reports/state-of-mcp/">State of MCP servers</a>.</p>'
    return page(cfg, "/guides/", f"MCP and AI agent guides | {SITE}", "How to set up, publish and secure MCP servers and AI agents.", body)


# ---------- State of MCP report ----------

FAILURE_REASONS = (
    (lambda c: c is None, "No HTTP response (timeout, DNS or TLS failure)"),
    (lambda c: c in (404, 410), "Endpoint gone (404 / 410)"),
    (lambda c: c == 429, "Rate limited (429)"),
    (lambda c: 500 <= c < 600, "Server error (5xx)"),
    (lambda c: c == 402, "Payment required (402)"),
    (lambda c: 300 <= c < 400, "Redirect instead of an answer (3xx)"),
    (lambda c: c == 200, "HTTP 200, but not an MCP response"),
    (lambda c: 400 <= c < 500, "Rejected the MCP request (other 4xx)"),
)


def failure_reason(code):
    return next((label for test, label in FAILURE_REASONS if test(code)), "Other")


def stability(probes, hist, days=7):
    """Endpoints with at least `days` daily checks: reachable every time, never, or in between."""
    runs = [[s in LIVE for _, s in hist[n][-days:]] for n in probes if len(hist.get(n) or []) >= days]
    up, down = sum(all(r) for r in runs), sum(not any(r) for r in runs)
    return {"days": days, "tracked": len(runs), "always_up": up, "always_down": down, "changed": len(runs) - up - down}


def weekly_new(first_seen, weeks=6):
    """New registry names per week (Monday start); the last week may be partial."""
    mondays = Counter((date.fromisoformat(d) - timedelta(days=date.fromisoformat(d).weekday())).isoformat() for d in first_seen.values() if d)
    return sorted(mondays.items())[-weeks:]


def report_stats(registry, probes, hist=None, first_seen=None):
    remote = [s for s in registry if s.get("remotes")]
    status = Counter(p.get("status") for p in probes.values())
    ms = [p["ms"] for p in probes.values() if p.get("status") == "online" and p.get("ms")]
    tools = [len(p.get("tools") or []) for p in probes.values() if p.get("status") == "online"]
    pkg = Counter(k.get("registryType") or k.get("registry_type") or "other" for s in registry for k in (s.get("packages") or []))
    transports = Counter(r.get("type") for s in remote for r in s["remotes"])
    pubs = Counter(s["name"].split("/")[0] for s in registry)
    months = Counter((s.get("_registry", {}).get("publishedAt") or "")[:7] for s in registry)
    return {
        "total": len(registry), "remote": len(remote), "local_only": sum(1 for s in registry if s.get("packages") and not s.get("remotes")),
        "online": status.get("online", 0), "auth": status.get("auth", 0), "down": status.get("down", 0),
        "median_ms": int(median(ms)) if ms else 0, "median_tools": int(median(tools)) if tools else 0,
        "tools_total": sum(tools), "max_tools": max(tools) if tools else 0,
        "packages": pkg.most_common(5), "transports": transports.most_common(4),
        "top_publishers": pubs.most_common(10), "publishers": len(pubs),
        "months": sorted((m, n) for m, n in months.items() if m)[-8:],
        "failures": Counter(failure_reason(p.get("http")) for p in probes.values() if p.get("status") == "down").most_common(),
        "stability": stability(probes, hist or {}), "weekly": weekly_new(first_seen or {}),
    }


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "–"


def state_report(cfg, st, by_cat_counts):
    probed = st["online"] + st["auth"] + st["down"]
    date = cfg["built_at"][:10]
    rows = lambda pairs: "".join(f"<tr><td>{e(k)}</td><td>{n:,}</td></tr>" for k, n in pairs)
    cats = sorted(by_cat_counts.items(), key=lambda kv: -kv[1])[:12]
    sb = st["stability"]
    dataset = {"@context": "https://schema.org", "@type": "Dataset", "name": "State of MCP servers",
               "description": "Daily census of the official MCP Registry with live probe results.", "creator": {"@type": "Organization", "name": SITE},
               "license": "https://creativecommons.org/licenses/by/4.0/", "dateModified": date, "url": cfg["site_url"] + "/reports/state-of-mcp/",
               "distribution": {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": cfg["site_url"] + "/api/agents"}}
    body = f"""<article class="prose"><h1>State of MCP servers</h1>
<p class="muted">Census of the official MCP Registry, refreshed daily. Last refresh {e(date)}.</p>
<p class="lede">The official MCP Registry lists <strong>{st['total']:,}</strong> servers. <strong>{st['remote']:,}</strong> ({pct(st['remote'], st['total'])}) expose a remote endpoint. When we connected to every one of them, <strong>{st['online']:,}</strong> completed the MCP handshake without sign-in, <strong>{st['auth']:,}</strong> answered but required OAuth or an API key, and <strong>{st['down']:,}</strong> ({pct(st['down'], probed)}) did not answer at all.</p>
<h2>Key numbers</h2><table><tbody>
<tr><td>Servers in the registry (latest versions)</td><td>{st['total']:,}</td></tr>
<tr><td>Distinct publisher namespaces</td><td>{st['publishers']:,}</td></tr>
<tr><td>With a remote endpoint</td><td>{st['remote']:,}</td></tr>
<tr><td>Local packages only</td><td>{st['local_only']:,}</td></tr>
<tr><td>Remote: online, no sign-in</td><td>{st['online']:,} ({pct(st['online'], probed)})</td></tr>
<tr><td>Remote: online, sign-in required</td><td>{st['auth']:,} ({pct(st['auth'], probed)})</td></tr>
<tr><td>Remote: unreachable</td><td>{st['down']:,} ({pct(st['down'], probed)})</td></tr>
<tr><td>Median handshake time (online)</td><td>{st['median_ms']:,} ms</td></tr>
<tr><td>Median tools per open server</td><td>{st['median_tools']}</td></tr>
<tr><td>Tools catalogued on open servers (first 80 per server)</td><td>{st['tools_total']:,}</td></tr></tbody></table>
<h2>Why endpoints fail</h2><p>The {st['down']:,} remote endpoints that did not complete the handshake on the last check, by what they sent back:</p>
<table><tbody>{rows(st['failures'])}</tbody></table>
<p>Most 402s come from the hosting platform, not the server. When we re-checked all 192 of them on 2026-11-27, 152 were Vercel answering <code>402 DEPLOYMENT_DISABLED</code> for a paused project and 18 were Alpic's monthly request limit; only 7 were servers asking for payment per call (x402). A 429 means the server rate-limited our single request.</p>
<h2>Stability over the last {sb['days']} daily checks</h2><table><tbody>
<tr><td>Endpoints checked on each of the last {sb['days']} days</td><td>{sb['tracked']:,}</td></tr>
<tr><td>Reachable every day</td><td>{sb['always_up']:,} ({pct(sb['always_up'], sb['tracked'])})</td></tr>
<tr><td>Unreachable every day</td><td>{sb['always_down']:,} ({pct(sb['always_down'], sb['tracked'])})</td></tr>
<tr><td>Changed at least once</td><td>{sb['changed']:,} ({pct(sb['changed'], sb['tracked'])})</td></tr></tbody></table>
<p>"Reachable" counts both open servers and servers that answered but asked for sign-in.</p>
<h2>New servers per week</h2><p>Server names that first appeared in the registry, by week (Monday start; the latest week is still running):</p>
<table><tbody>{rows((f"Week of {w}", n) for w, n in st['weekly'])}</tbody></table>
<h2>Transports</h2><table><tbody>{rows(st['transports'])}</tbody></table>
<h2>Package registries</h2><table><tbody>{rows(st['packages'])}</tbody></table>
<h2>What listed servers do</h2><table><tbody>{rows((BY_SLUG[c][1] if c in BY_SLUG else c, n) for c, n in cats)}</tbody></table>
<h2>Bulk publishing</h2><p>A handful of namespaces publish thousands of near-identical servers. The ten largest:</p><table><tbody>{rows(st['top_publishers'])}</tbody></table>
<p>This is why <a href="/methodology/">our index</a> shows at most 20 servers per publisher.</p>
<h2>Latest-version publish month</h2><table><tbody>{rows(st['months'])}</tbody></table>
<p>Deep dives: <a href="/reports/100k-mcp-registry-census/">100,000+ MCP registry census (Dec 2026)</a> and <a href="/reports/mcp-uptime/">two weeks of MCP endpoint uptime</a>.</p>
<h2>Method</h2><p>We read every active latest version from <a href="https://registry.modelcontextprotocol.io">registry.modelcontextprotocol.io</a>, then send each remote endpoint an MCP <code>initialize</code> and <code>tools/list</code> request with a 12-second timeout. We never call tools. Details in the <a href="/methodology/">methodology</a>.</p>
<h2>Cite this</h2><pre><code>Agents Index, "State of MCP servers", {e(date)}. {e(cfg['site_url'])}/reports/state-of-mcp/</code></pre>
<p>Data is CC BY 4.0. Raw records: <a href="/api/agents">/api/agents</a>.</p></article>"""
    return page(cfg, "/reports/state-of-mcp/", f"State of MCP servers: {st['total']:,} registered, {pct(st['online'] + st['auth'], probed)} reachable",
                f"Daily census of the official MCP Registry: {st['total']:,} servers, {st['remote']:,} remote, {st['online'] + st['auth']:,} answered our probe.",
                body, ld=(dataset,))


# ---------- advertise and checkout return ----------

def advertise(cfg, offers, form_html):
    ft, sp = offers["fast_track"], offers["sponsor"]
    body = f"""<h1>Advertise and fast-track</h1>
<p class="lede">{SITE} is read by developers choosing an agent and by AI assistants answering "which agent can do X". The ranking stays evidence-only, so it keeps meaning something. Here is what you can buy, and what you can't.</p>
<ul class="plans">
<li><h3>Free listing</h3><div class="price">$0</div><p>Publish to the MCP Registry or <a href="/submit/">submit</a>. Reviewed in the order received. We do not promise a date: the queue moves only as fast as we can check each one by hand. The queue is long right now: an approved free listing can take up to a month to go live.</p></li>
<li><h3>{e(ft['name'])}</h3><div class="price">${ft['usd']}</div><p>{e(ft['summary'])} Declined submissions are refunded. Links on a fast-tracked page are marked <code>rel="sponsored"</code>.</p><p><a class="btn" href="#order">Order</a></p></li>
<li><h3>{e(sp['name'])}</h3><div class="price">${sp['usd']}<small> one-time: {e(sp['term'])}</small></div><p>{e(sp['summary'])} Labeled "Sponsored", link marked <code>rel="sponsored"</code>.</p><p><a class="btn" href="#sponsor">Order</a></p></li>
<li><h3>Partner</h3><div class="price">Free</div><p>Claim your listing from your own domain or repository and you get the Partner badge on your page and in every list. We ask partners to link to their page, for example with our README badge, but the badge is not required.</p><p><a href="/submit/#claim">Claim</a></p></li>
</ul>
<h2>What money can't buy</h2><p>Rank, evidence score, the Official, Popular and New badges, or the text of your page. Sponsored slots sit above the ranking, never inside it. See <a href="/methodology/#neutrality">methodology</a>.</p>
<h2 id="order">Order a fast-track review</h2>{form_html}
<h2 id="sponsor">Order a sponsored slot</h2>
<form id="sponsor-form" class="form" novalidate>
<label>Your agent's page on {SITE} or its registry name<input name="agent" required maxlength="300" placeholder="{e(cfg['site_url'])}/agents/com-notion-mcp/"></label>
<label>Category to sponsor<select name="category">{''.join(f'<option value="{k}">{e(v[1])}</option>' for k, v in BY_SLUG.items())}</select></label>
<label>Your email<input name="email" type="email" required maxlength="200"></label>
<input class="hp" name="website2" tabindex="-1" autocomplete="off" aria-hidden="true">
<input type="hidden" name="plan" value="sponsor">
<button class="btn" type="submit">Continue to checkout (${sp['usd']})</button>
<p id="sponsor-status" class="notice" hidden></p></form>
<p class="muted">Slots per category are limited to two. If yours is full we tell you before charging, or refund. Questions: <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a>.</p>"""
    return page(cfg, "/advertise/", f"Advertise on {SITE}: fast-track review and sponsored slots",
                "Free listing, fast-track review and labeled sponsored placement for AI agents and MCP servers.", body)


def checkout_done(cfg):
    body = """<h1>Thanks</h1><p id="done-status" class="notice">Confirming your payment…</p>
<p>Questions about an order? Reply to our email or open an issue on GitHub with your reference.</p>"""
    return page(cfg, "/submit/done/", f"Order status | {SITE}", "Order status.", body, noindex=True)
