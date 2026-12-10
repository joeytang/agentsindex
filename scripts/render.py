"""HTML templates. Plain f-strings; every dynamic value goes through e()."""
import json
from html import escape

from categories import BY_SLUG

SITE = "Agents Index"
TAGLINE = "The open index of AI agents and MCP servers you can actually connect to."
STATUS_LABEL = {"online": "Online", "auth": "Online · sign-in required", "local": "Runs locally",
                "down": "Unreachable", "unknown": "Not checked"}


def e(s):
    return escape(str(s or ""), quote=True)


def jsonld(obj):
    return f'<script type="application/ld+json">{json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")}</script>'


def page(cfg, path, title, description, body, ld=(), noindex=False):
    url = cfg["site_url"] + path
    robots = '<meta name="robots" content="noindex,follow">' if noindex else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description[:300])}">
<link rel="canonical" href="{e(url)}">{robots}
<meta property="og:type" content="website"><meta property="og:site_name" content="{SITE}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(description[:300])}">
<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{cfg['site_url']}/og.png">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon-48.png" sizes="48x48" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/style.css?v={cfg['build_id']}">
<link rel="alternate" type="text/plain" title="LLM guide" href="/llms.txt">
{''.join(jsonld(x) for x in ld)}
</head><body>
<header class="top"><div class="wrap">
<a class="brand" href="/"><picture><source srcset="/mark-dark.svg" media="(prefers-color-scheme: dark)"><img class="mark" src="/favicon.svg" width="26" height="26" alt=""></picture> {SITE}</a>
<nav><a href="/categories/">Categories</a><a href="/new/">New</a><a href="/popular/">Popular</a><a href="/guides/">Guides</a><a href="/developers/">API &amp; MCP</a><a class="cta" href="/submit/">List your agent</a></nav>
</div></header>
<main class="wrap">{body}</main>
<footer class="foot"><div class="wrap">
<p><strong>{SITE}</strong> — {TAGLINE}</p>
<p>Listings come from the official MCP Registry and publisher submissions, checked by our own probes. Rankings are computed from public evidence; sponsored slots are labeled and never change a score.</p>
<p><a href="/best/">Best lists</a> · <a href="/official/">Official</a> · <a href="/new/">New</a> · <a href="/popular/">Popular</a> · <a href="/clients/claude-code/">Claude Code</a> · <a href="/clients/cursor/">Cursor</a> · <a href="/clients/chatgpt/">ChatGPT</a> · <a href="/guides/">Guides</a> · <a href="/reports/state-of-mcp/">State of MCP</a> · <a href="/advertise/">Advertise</a> · <a href="/methodology/">Methodology</a> · <a href="/about/">About</a> · <a href="/llms.txt">llms.txt</a> · <a href="/api/agents">JSON API</a></p>
<p>Partners: <a href="https://freellm.xin/">FreeLLM</a> · <a href="https://aigrowthkit.me/">AI Growth Kit</a></p>
<p><a href="/terms/">Terms</a> · <a href="/privacy/">Privacy</a> · <a href="/refunds/">Refunds</a> · Contact: <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a></p>
<p class="muted">Data refreshed {e(cfg['built_at'])}.</p>
</div></footer>
<script src="/app.js?v={cfg['build_id']}" defer></script>
</body></html>"""


def badge(status):
    return f'<span class="st st-{e(status)}">{e(STATUS_LABEL.get(status, status))}</span>'


def badges(r, skip=()):
    from badges import HINT, LABEL
    return "".join(f'<span class="bd bd-{b}" title="{e(HINT[b])}">{LABEL[b]}</span>'
                   for b in r.get("badges", []) if b not in skip)


def nofollow(r):
    """Agent pages kept out of the index are still clickable, but crawlers are not sent there: 12-10 GSC showed Google dropping
    the whole site after the first crawl of ~9k thin pages, so the crawl should spend its time on the indexable ones."""
    return "" if r.get("indexable", True) else ' rel="nofollow"'


def card(r):
    cat = BY_SLUG[r["category"]][1]
    tools = f'{len(r["tools"])} tools' if r["tools"] else ""
    return f"""<li class="card"><a href="/agents/{e(r['slug'])}/"{nofollow(r)}>
<div class="card-h"><strong>{e(r['title'])}</strong>{badge(r['status'])}</div>
{f'<div class="bds">{badges(r)}</div>' if r.get('badges') else ''}<p>{e(r['description'][:160])}</p>
<div class="meta"><span>{e(cat)}</span><span>{e(r['publisher']['label'])}</span>{f'<span>{tools}</span>' if tools else ''}<span>Score {r['score']}</span></div>
</a></li>"""


def breadcrumbs(cfg, items):
    crumbs = " › ".join(f'<a href="{e(p)}">{e(n)}</a>' if p else e(n) for n, p in items)
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, **({"item": cfg["site_url"] + p} if p else {})}
        for i, (n, p) in enumerate(items)]}
    return f'<nav class="crumbs">{crumbs}</nav>', ld
