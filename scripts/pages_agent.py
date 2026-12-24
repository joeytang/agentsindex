"""Agent detail page: what it does, how to connect, live status, FAQ built from real data."""
import json
import re

from model import slugify

from categories import BY_SLUG
from peers import peer_sentence
from render import badges, STATUS_LABEL, badge, breadcrumbs, card, e, page

MAX_TOOLS_SHOWN = 40
TOOLS_DESCRIBED = 15  # past this only names: long copies of the publisher's own tool text made the page mostly duplicate
from pages_reviews import rating_ld, review_badge_snippet, reviews_block


def required_secret_headers(remote):
    """Declared headers that require a private credential (placeholders only in examples)."""
    return [h for h in (remote.get("headers") or []) if h.get("name") and h.get("isRequired") and h.get("isSecret")]


_PLACEHOLDER_PART = r"(?:\$\{[A-Za-z0-9_.-]{1,64}\}|\{[A-Za-z0-9_.:$-]{1,64}\}|<[A-Za-z0-9_ .:-]{1,64}>)"
_SAFE_HEADER_RE = re.compile(
    rf"^(?:[A-Za-z][A-Za-z0-9-]{{0,31}}\s+)?{_PLACEHOLDER_PART}(?::{_PLACEHOLDER_PART})?$"
)
_SAFE_SCHEMES = {"bearer", "basic", "token", "simple", "app", "apikey", "api-key", "api-token"}


def _header_placeholder(h):
    """Return a safe placeholder for a secret header, never emitting literal credentials."""
    val = (h.get("value") or "").strip()
    if _SAFE_HEADER_RE.match(val):
        return val
    scheme, sep, _ = val.partition(" ")
    if sep and scheme.lower() in _SAFE_SCHEMES:
        return f"{scheme} <your token>"
    return "<your token>" if h["name"].lower() == "authorization" else f"<your {h['name'].lower()}>"


def connect_snippets(r):
    """Copy-paste setup for common clients. Returns list of (label, code)."""
    key = slugify(r["title"])[:40] or r["slug"][:40]
    out = []
    remote = next((x for x in r["remotes"] if x.get("type") == "streamable-http"), None) or (r["remotes"] or [None])[0]
    if remote:
        url, sse = remote["url"], remote.get("type") == "sse"
        req_secret = required_secret_headers(remote)
        if req_secret:
            guide = r.get("visit_url") or r.get("website") or r.get("repository")
            hdr_names = ", ".join(h["name"] for h in req_secret)
            hdr_flags = " ".join(f'--header "{h["name"]}: {_header_placeholder(h)}"' for h in req_secret)
            headers_obj = {h["name"]: _header_placeholder(h) for h in req_secret}
            out.append(("Claude Code", f"claude mcp add --transport {'sse' if sse else 'http'} {hdr_flags} {key} {url}"))
            if guide:
                out.append(("Claude.ai / ChatGPT", f"This endpoint requires a private {hdr_names} header.\nFollow the publisher's setup guide: {guide}"))
            else:
                out.append(("Claude.ai / ChatGPT", f"This endpoint requires a private {hdr_names} header.\nURL: {url} (check the publisher's docs for client setup)"))
            out.append(("Cursor (~/.cursor/mcp.json)", json.dumps({"mcpServers": {key: {"url": url, "headers": headers_obj}}}, indent=2)))
            out.append(("VS Code (.vscode/mcp.json)", json.dumps({"servers": {key: {"type": "sse" if sse else "http", "url": url, "headers": headers_obj}}}, indent=2)))
            return out
        out.append(("Claude Code", f"claude mcp add --transport {'sse' if sse else 'http'} {key} {url}"))
        out.append(("Claude.ai / ChatGPT", f"Settings → Connectors → Add custom connector\nURL: {url}"))
        out.append(("Cursor (~/.cursor/mcp.json)", json.dumps({"mcpServers": {key: {"url": url}}}, indent=2)))
        out.append(("VS Code (.vscode/mcp.json)", json.dumps({"servers": {key: {"type": "sse" if sse else "http", "url": url}}}, indent=2)))
        return out
    for p in r["packages"][:1]:
        ident, reg = p.get("identifier", ""), p.get("registryType") or p.get("registry_type") or ""
        cmd = {"npm": ["npx", "-y", ident], "pypi": ["uvx", ident], "oci": ["docker", "run", "-i", "--rm", ident]}.get(reg)
        if not cmd:
            continue
        env = {v["name"]: "<your value>" for v in (p.get("environmentVariables") or []) if v.get("name")}
        conf = {"command": cmd[0], "args": cmd[1:], **({"env": env} if env else {})}
        out.append(("Claude Code", f"claude mcp add {key} -- {' '.join(cmd)}"))
        out.append(("Claude Desktop / Cursor (mcpServers)", json.dumps({"mcpServers": {key: conf}}, indent=2)))
    return out


def auth_text(r):
    if r["status"] == "auth":
        return ("Yes. The endpoint answered our probe but asked for credentials"
                + (" via OAuth, so your client will open a sign-in page." if r["auth"] == "oauth" else ", usually an API key from the publisher."))
    if r["status"] == "online":
        return "No sign-in was needed to list its tools. Individual tools may still need an account or API key."
    if r["kind"] == "local":
        envs = [v["name"] for p in r["packages"] for v in (p.get("environmentVariables") or []) if v.get("name")]
        return ("It runs on your machine and reads these settings: " + ", ".join(envs[:8]) + ".") if envs else "It runs on your machine; no credentials are declared."
    if r["kind"] == "none":
        return "We have not probed an endpoint because no remote MCP endpoint is declared. Check the publisher's website or repository for account or setup requirements."
    if not r["checks"]:
        return "Not checked yet: we have not probed this endpoint yet."
    return "Unknown: the endpoint did not answer our last check."


def faq(r):
    t = r["title"]
    n = len(r["tools"])
    qa = [(f"What does {t} do?", r["description"] + (f" It exposes {n} tools to AI assistants." if n else ""))]
    if n:
        names = ", ".join(x["name"] for x in r["tools"][:12])
        qa.append((f"What tools does {t} provide?", f"{n} tools, including {names}{'…' if n > 12 else ''}."))
    if r["remotes"]:
        rem = next((x for x in r["remotes"] if x.get("type") == "streamable-http"), None) or r["remotes"][0]
        req_secret = required_secret_headers(rem)
        if req_secret:
            hdr_names = ", ".join(h["name"] for h in req_secret)
            guide = r.get("visit_url") or r.get("website") or r.get("repository")
            where = f" Follow the publisher's setup guide at {guide}." if guide else ""
            qa.append((f"How do I connect {t} to Claude, ChatGPT or Cursor?",
                       f"Add the remote MCP endpoint {rem['url']} with your private {hdr_names} header (do not paste tokens into URLs or chats).{where} Copy-paste setup is on this page."))
        else:
            qa.append((f"How do I connect {t} to Claude, ChatGPT or Cursor?",
                       f"Add the remote MCP endpoint {rem['url']} as a custom connector or MCP server. Copy-paste setup is on this page."))
    elif r["kind"] == "local":
        qa.append((f"How do I install {t}?", "It is a local MCP server. Use the command on this page in Claude Code, Claude Desktop, Cursor or any MCP client."))
    qa.append((f"Does {t} require an account or API key?", auth_text(r)))
    if r.get("peers") and peer_sentence(r, r["peers"], BY_SLUG[r["category"]][1]):
        qa.append((f"How does {t} compare with other {BY_SLUG[r['category']][1]} servers?", peer_sentence(r, r["peers"], BY_SLUG[r["category"]][1])))
    if r["checked"]:
        up = f" It answered {r['uptime']}% of our last {r['checks']} checks." if r["checks"] >= 2 else ""
        qa.append((f"Is {t} online?", f"As of {r['checked']} our probe found it {STATUS_LABEL[r['status']].lower()}.{up}"))
    if r["source"] == "submitted":
        qa.append((f"Who publishes {t}?", f"{r['publisher']['label']}. The publisher submitted it to Agents Index directly "
                   f"and we reviewed it on {r['submitted']['approved']}."))
    else:
        qa.append((f"Who publishes {t}?", f"{r['publisher']['label']}. The official MCP Registry verified that the publisher controls this "
                   + ("domain" if r["publisher"]["kind"] == "domain" else "GitHub account") + " before accepting the listing."))
    return qa


def tools_block(r):
    if not r["tools"]:
        return ""
    en = (r.get("i18n") or {}).get("tools", {})
    rows = "".join(f'<li><div><code>{e(x["name"])}</code>{" <span class=ro>read-only</span>" if x.get("read_only") else ""}</div>'
                   f'<span>{e(clip(x["description"], 140)) if i < TOOLS_DESCRIBED else ""}{tool_translation(en.get(x["name"])) if i < TOOLS_DESCRIBED else ""}</span></li>'
                   for i, x in enumerate(r["tools"][:MAX_TOOLS_SHOWN]))
    more = f'<p class="muted">…and {len(r["tools"]) - MAX_TOOLS_SHOWN} more.</p>' if len(r["tools"]) > MAX_TOOLS_SHOWN else ""
    note = '<p class="muted">The server describes its tools in another language; the English lines are our translation.</p>' if en else ""
    return f'<section><h2>What it can do: {len(r["tools"])} tools</h2>{note}<ul class="tools">{rows}</ul>{more}</section>'


LIVE = ("online", "auth")


def history_block(r):
    """Our own daily probe record: the part of the page nobody else has."""
    h = r.get("history") or []
    if len(h) < 3:
        return ""
    ok = [d for d, st in h if st in LIVE]
    missed = [d for d, st in h if st not in LIVE]
    cells = "".join(f'<span class="hc {"up" if st in LIVE else "dn"}" title="{e(d)}: {e(STATUS_LABEL.get(st, st))}"></span>' for d, st in h)
    if not missed:
        verdict = f"It answered every one of our {len(h)} daily checks from {h[0][0]} to {h[-1][0]}."
    elif not ok:
        verdict = f"It did not answer any of our {len(h)} daily checks from {h[0][0]} to {h[-1][0]}."
    else:
        days = ", ".join(missed[-5:]) + (f" and {len(missed) - 5} more" if len(missed) > 5 else "")
        verdict = (f"It answered {len(ok)} of our {len(h)} daily checks from {h[0][0]} to {h[-1][0]}; "
                   f"it did not answer on {days}. Last answer: {ok[-1]}.")
    speed = f" Its latest response took {r['latency_ms']} ms." if r.get("latency_ms") and r["status"] in LIVE else ""
    return (f'<section><h2>Uptime record</h2><p>We send {e(r["title"])} an MCP <code>initialize</code> and <code>tools/list</code> request every day '
            f'and record whether it answers. {e(verdict)}{speed}</p><div class="hist" aria-hidden="true">{cells}</div>'
            f'<p class="muted">Each square is one daily check, oldest first. <a href="/methodology/#probe">How we check</a>.</p></section>')


def tool_translation(text):
    return f'<span class="tr" lang="en">{e(text[:260])}</span>' if text else ""


def second_lede(r):
    d = (r.get("i18n") or {}).get("description")
    return f'<p class="lede alt" lang="{e(d["lang"])}">{e(d["text"])}</p>' if d else ""


def outbound_rel(r):
    """Google treats a followed link that was paid for as a link scheme: paid listings say so, the rest are nofollow."""
    paid = "sponsored" in r.get("badges", []) or r["submitted"].get("plan") in ("fast_track", "sponsor")
    return "sponsored noopener" if paid else "nofollow noopener"


def facts(r):
    rel = outbound_rel(r)
    rows = [("Status", badge(r["status"]) + (f' <span class="muted">checked {e(r["checked"])}</span>' if r["checked"] else "")),
            ("Uptime", f'{r["uptime"]}% of last {r["checks"]} checks' if r["checks"] >= 2 else ""),
            ("Response time", f'{r["latency_ms"]} ms' if r["latency_ms"] and r["status"] in ("online", "auth") else ""),
            ("Against its category", e(peer_sentence(r, r["peers"], BY_SLUG[r["category"]][1])) if r.get("peers") else ""),
            ("Publisher", f'<a href="{e(r["publisher"]["url"])}" rel="{rel}">{e(r["publisher"]["label"])}</a> '
             + ('<span class="muted">submitted directly, reviewed by Agents Index</span>' if r["source"] == "submitted"
                else '<span class="ok">verified by MCP Registry</span>')
             + (' · <span class="ok">endpoint on publisher\'s own domain</span>' if r["first_party"] else "")),
            ("GitHub stars", f'{r["stars"]:,}' if r.get("stars") else ""),
            ("First listed", r.get("first_seen") or ""),
            ("Publisher reach", f'#{r["domain_rank"]:,} on the <a href="https://tranco-list.eu" rel="nofollow noopener">Tranco top sites list</a>' if r.get("domain_rank") else ""),
            ("Category", f'<a href="/category/{e(r["category"])}/">{e(BY_SLUG[r["category"]][1])}</a>'
             + "".join(f' · <a href="/category/{e(t)}/">{e(BY_SLUG[t][1])}</a>' for t in r["tags"])),
            ("Connection", "Remote endpoint" if r["kind"] == "remote" else "Local package" if r["kind"] == "local" else ""),
            ("Version", e(r["version"])),
            ("Last updated", e(r["updated"])),
            ("Website", f'<a href="{e(r.get("visit_url") or r["website"])}" rel="{rel}">{e(r["website"])}</a>' if r["website"] else ""),
            ("Source", f'<a href="{e(r["repository"])}" rel="{rel}">{e(r["repository"])}</a>' if r["repository"] else ""),
            ("A2A agent card", f'<a href="{e(r["submitted"]["a2a_url"])}" rel="{rel}">{e(r["submitted"]["a2a_url"])}</a>'
             if r["submitted"].get("a2a_url") else ""),
            ("Registry ID", f'<code>{e(r["id"])}</code>' if r["source"] == "registry" else ""),
            ("Evidence score", f'{r["score"]}/100 <a href="/methodology/#score">how</a>')]
    return '<dl class="facts">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v) + "</dl>"


def embed_block(cfg, r, reviews_md):
    u = cfg["site_url"]
    md = f"[![Listed on Agents Index]({u}/badge/{r['slug']}.svg)]({u}/agents/{r['slug']}/)"
    return (f'<div class="embed"><h3>Add the badge to your README</h3><img src="/badge/{e(r["slug"])}.svg" alt="Agents Index badge" height="20" loading="lazy">'
            f'<div class="snip"><button class="copy" type="button">Copy</button><pre><code>{e(md)}</code></pre></div>'
            f'<p class="muted">Shows live status. Publishers who claim the listing get the Partner badge; we ask them to add this badge.</p>'
            f'<h3>Or ask your users for reviews</h3><img src="/badge/{e(r["slug"])}.svg?style=reviews" alt="Agents Index reviews badge" height="20" loading="lazy">'
            f'<div class="snip"><button class="copy" type="button">Copy</button><pre><code>{e(reviews_md)}</code></pre></div></div>')



def connect_fallback(r):
    a2a = r["submitted"].get("a2a_url")
    rel = outbound_rel(r)
    if a2a:
        return f'<p class="muted">This listing publishes an A2A agent card: <a href="{e(a2a)}" rel="{rel}">{e(a2a)}</a>.</p>'
    if r["kind"] == "none":
        target = r.get("visit_url") or r["website"] or r["repository"]
        where = f' See <a href="{e(target)}" rel="{rel}">{e(target)}</a> for setup instructions.' if target else ""
        return f'<p class="muted">No remote MCP endpoint or package registry install is declared.{where}</p>'
    return '<p class="muted">The publisher has not declared an endpoint or package yet.</p>'


def clip(text, limit):
    """Shorten to a full sentence (or whole words) so meta descriptions never stop mid-word."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = cut.rfind(". ")
    return cut[:end + 1] if end >= limit // 2 else cut[:cut.rfind(" ")].rstrip(",;:") + "…"

def agent_page(cfg, r, related):
    cat = BY_SLUG[r["category"]]
    path = f"/agents/{r['slug']}/"
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), (cat[1], f"/category/{cat[0]}/"), (r["title"], "")])
    snippets = "".join(f'<div class="snip"><div class="snip-h">{e(lbl)}<button class="copy" type="button">Copy</button></div><pre><code>{e(code)}</code></pre></div>'
                       for lbl, code in connect_snippets(r))
    qa = faq(r)
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in qa)
    rel = "".join(card(x) for x in related)
    n = len(r["tools"])
    title = f"{r['title']} MCP server: {n} tools, setup and status" if n else f"{r['title']} MCP server: setup and status"
    desc = f"{clip(r['description'], 180)} {STATUS_LABEL[r['status']]}{f', {n} tools' if n else ''}. Connect it to Claude, ChatGPT, Cursor or VS Code."
    app_ld = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": r["title"], "description": r["description"],
              "applicationCategory": "DeveloperApplication", "applicationSubCategory": cat[1], "operatingSystem": "Any (MCP client)",
              "url": cfg["site_url"] + path, "softwareVersion": r["version"], "dateModified": r["updated"] or None,
              "publisher": {"@type": "Organization", "name": r["publisher"]["label"], "url": r["publisher"]["url"]},
              "sameAs": [u for u in (r["website"], r["repository"]) if u] or None,
              "featureList": [x["name"] for x in r["tools"][:30]] or None, **rating_ld(r)}
    app_ld = {k: v for k, v in app_ld.items() if v}
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]}
    visit = r.get("visit_url") or r["website"] or r["repository"] or r["publisher"]["url"]
    body = f"""{crumb_html}
<article class="agent">
<header class="agent-h"><h1>{e(r['title'])}</h1>{badge(r['status'])}{badges(r)}
<p class="lede">{e(r['description'])}</p>{second_lede(r)}
<p class="actions">{f'<a class="btn" href="{e(visit)}" rel="{outbound_rel(r)}">Visit publisher</a>' if visit else ''}<a class="btn ghost" href="#connect">Connect</a><a class="btn ghost" href="/api/agent/{e(r['slug'])}">JSON</a></p>
</header>
<div class="cols"><div class="main">
{history_block(r)}
{tools_block(r)}
<section id="connect"><h2>Connect it</h2>{snippets or connect_fallback(r)}</section>
{reviews_block(cfg, r)}
<section><h2>Questions</h2>{faq_html}</section>
</div><aside>{facts(r)}<p class="claim">Is this yours? <a href="/submit/#claim">Claim and improve this listing</a> · <a href="/advertise/">Sponsor it</a>.</p>{embed_block(cfg, r, review_badge_snippet(cfg, r))}</aside></div>
{f'<section><h2>Similar in {e(cat[1])}</h2><ul class="cards">{rel}</ul></section>' if rel else ''}
</article>"""
    return page(cfg, path, title, desc, body, ld=(app_ld, faq_ld, crumb_ld), noindex=not r["indexable"])
