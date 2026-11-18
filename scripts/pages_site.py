"""Home, category, and static info pages."""
from categories import BY_SLUG, CATEGORIES, OTHER
from render import SITE, TAGLINE, breadcrumbs, card, e, page

CATEGORY_LIMIT = 300


def stats(agents):
    live = sum(1 for r in agents if r["status"] in ("online", "auth"))
    tools = sum(len(r["tools"]) for r in agents)
    return {"total": len(agents), "live": live, "tools": tools}


def home(cfg, agents, by_cat):
    st = stats(agents)
    seen, top = set(), []
    for r in sorted((r for r in agents if r["domain_rank"]), key=lambda r: r["domain_rank"]):
        root = ".".join(r["publisher"]["id"].split(".")[-2:])
        if root not in seen and r["category"] != "other":
            seen.add(root)
            top.append(r)
        if len(top) == 12:
            break
    cats = "".join(f'<li><a href="/category/{c[0]}/"><strong>{e(c[1])}</strong><span>{len(by_cat.get(c[0], []))}</span></a></li>'
                   for c in sorted(CATEGORIES, key=lambda c: -len(by_cat.get(c[0], []))) if by_cat.get(c[0]))
    site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": SITE, "url": cfg["site_url"] + "/",
               "potentialAction": {"@type": "SearchAction", "target": cfg["site_url"] + "/search/?q={query}",
                                   "query-input": "required name=query"}}
    org_ld = {"@context": "https://schema.org", "@type": "Organization", "name": SITE, "url": cfg["site_url"] + "/",
              "logo": cfg["site_url"] + "/favicon.svg"}
    body = f"""<section class="hero">
<h1>Find an AI agent that can do the job.</h1>
<p class="lede">{st['total']:,} agents and MCP servers from the official registry. We connect to every remote one ourselves, list its real tools, and show whether it is up right now.</p>
<form class="search" action="/search/" role="search"><input name="q" type="search" placeholder="Search: send email, generate video, query Postgres…" aria-label="Search agents" autocomplete="off"><button>Search</button></form>
<ul class="kpis"><li><strong>{st['total']:,}</strong> listed</li><li><strong>{st['live']:,}</strong> answered our probe</li><li><strong>{st['tools']:,}</strong> tools catalogued</li></ul>
</section>
<section><h2>Browse by what you need</h2><ul class="cats">{cats}</ul></section>
<section><h2>Official agents from companies you know</h2><p class="muted">Endpoints published under the company's own verified domain, ordered by how widely used that domain is.</p><ul class="cards">{''.join(card(r) for r in top)}</ul></section>
<section class="pitch"><h2>Built an agent?</h2><p>Publish it to the official MCP Registry and it appears here within a day, with a page AI assistants and search engines can cite. <a href="/submit/">How to list</a></p></section>"""
    return page(cfg, "/", f"{SITE}: AI agents and MCP servers, checked and ranked", TAGLINE, body, ld=(site_ld, org_ld))


def category(cfg, slug, items):
    c = BY_SLUG[slug]
    path = f"/category/{slug}/"
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), ("Categories", "/categories/"), (c[1], "")])
    shown = items[:CATEGORY_LIMIT]
    live = sum(1 for r in items if r["status"] in ("online", "auth"))
    year = cfg["built_at"][:4]
    list_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": f"Best {c[1]} AI agents and MCP servers",
               "numberOfItems": len(shown), "itemListElement": [
                   {"@type": "ListItem", "position": i + 1, "url": f"{cfg['site_url']}/agents/{r['slug']}/", "name": r["title"]}
                   for i, r in enumerate(shown[:50])]}
    rows = "".join(f'<tr><td>{i + 1}</td><td><a href="/agents/{e(r["slug"])}/">{e(r["title"])}</a><div class="muted">{e(r["description"][:110])}</div></td>'
                   f'<td><span class="st st-{e(r["status"])}"></span>{e(r["status"])}</td><td>{len(r["tools"]) or "–"}</td><td>{r["score"]}</td></tr>'
                   for i, r in enumerate(shown))
    body = f"""{crumb_html}
<h1>Best {e(c[1])} AI agents and MCP servers ({year})</h1>
<p class="lede">{e(c[2])} {len(items)} listed, {live} answered our latest probe. Ranked by <a href="/methodology/#score">evidence score</a>: live status, real tool count, uptime, documentation and freshness. No paid placement.</p>
<div class="table-wrap"><table class="rank"><thead><tr><th>#</th><th>Agent</th><th>Status</th><th>Tools</th><th>Score</th></tr></thead><tbody>{rows}</tbody></table></div>
{f'<p class="muted">Showing the top {CATEGORY_LIMIT} of {len(items)}. Use <a href="/search/">search</a> for the rest.</p>' if len(items) > CATEGORY_LIMIT else ''}"""
    title = f"Best {c[1]} MCP servers and AI agents ({year}): {len(items)} ranked"
    return page(cfg, path, title, f"{len(items)} {c[1]} agents and MCP servers ranked by live status, tools and uptime. {c[2]}",
                body, ld=(list_ld, crumb_ld), noindex=len(items) < 3)


def categories_index(cfg, by_cat):
    items = "".join(f'<li><a href="/category/{c[0]}/"><strong>{e(c[1])}</strong><span>{len(by_cat.get(c[0], []))}</span></a><p>{e(c[2])}</p></li>'
                    for c in CATEGORIES + [OTHER] if by_cat.get(c[0]))
    body = f'<h1>Categories</h1><p class="lede">Every agent gets one primary category from its description and tool list, plus up to three secondary ones.</p><ul class="cats wide">{items}</ul>'
    return page(cfg, "/categories/", f"AI agent and MCP server categories | {SITE}", "Browse AI agents and MCP servers by use case.", body)


def search_page(cfg):
    body = """<h1>Search</h1><form class="search" action="/search/" role="search"><input id="q" name="q" type="search" placeholder="What should the agent do?" aria-label="Search agents" autofocus><button>Search</button></form>
<p id="search-status" class="muted"></p><ul id="results" class="cards"></ul>
<noscript><p>Search needs JavaScript. You can also query <a href="/api/search?q=email">/api/search?q=…</a> or browse <a href="/categories/">categories</a>.</p></noscript>"""
    return page(cfg, "/search/", f"Search AI agents | {SITE}", "Search AI agents and MCP servers by task.", body, noindex=True)


def methodology(cfg):
    body = f"""<h1>Methodology</h1>
<p class="lede">{SITE} is meant to be a source you can cite. That only works if every number on a page can be traced to something we observed. This page says exactly what we observe.</p>
<h2 id="sources">Where listings come from</h2>
<p>We read the <a href="https://registry.modelcontextprotocol.io">official MCP Registry</a> every day and keep the latest active version of each server. The registry checks that a publisher controls the domain or GitHub account in the server's name before it accepts a listing, so every publisher shown here has passed that check. Deprecated or deleted entries drop out on the next refresh.</p>
<p>We list servers that answered our probe, plus local packages with public source code. To keep the index useful, we show at most 20 servers per publisher, choosing their highest-scoring ones.</p>
<h2 id="probe">How we check status</h2>
<p>For each remote endpoint our probe sends the standard MCP <code>initialize</code> request and then <code>tools/list</code>. It never calls a tool. Results:</p>
<ul><li><strong>Online</strong>: the endpoint completed the handshake and listed its tools.</li>
<li><strong>Online · sign-in required</strong>: the endpoint answered but asked for OAuth or an API key. That is normal for agents that act on your account.</li>
<li><strong>Unreachable</strong>: no valid MCP answer within 12 seconds.</li>
<li><strong>Runs locally</strong>: the server ships as an npm, PyPI or Docker package and has no public endpoint to check.</li></ul>
<p>Uptime is the share of our recent daily checks (up to 14) that came back online or sign-in required. Response time is how long the <code>initialize</code> call took from our probe.</p>
<h2 id="score">Evidence score</h2>
<p>Out of 100: live status (up to 40), number of tools it exposes (up to 20; endpoints that require sign-in get a neutral 10 because they hide tools from anonymous checks), first-party endpoint hosted on the publisher's own verified domain (8), how widely used the publisher's verified domain is on the <a href="https://tranco-list.eu">Tranco top-1M list</a> (top 10k: 20, top 100k: 14, top 1M: 6), uptime (up to 10), linked source code (8), website (6), domain-verified publisher (6; GitHub-verified 3), freshness of the last registry update (up to 10), and a usable description (4). Category rankings sort by this score.</p>
<h2 id="neutrality">Neutrality</h2>
<p>Rankings cannot be bought. If we ever sell anything to publishers, it will be analytics about their own listing, never position.</p>
<h2 id="categories">Categories</h2>
<p>Categories are assigned automatically from the description, name and tool names. Publishers can correct them by <a href="/submit/#claim">claiming their listing</a>.</p>"""
    return page(cfg, "/methodology/", f"Methodology: how agents are checked and ranked | {SITE}",
                "How Agents Index collects, probes and ranks AI agents and MCP servers.", body)


def submit(cfg):
    repo = cfg["repo_url"]
    body = f"""<h1>List your agent</h1>
<p class="lede">Listing is free and takes about ten minutes. Your agent gets a page with its tools, live status and copy-paste setup for Claude, ChatGPT, Cursor and VS Code, written so that AI assistants and search engines can cite it.</p>
<h2>1. Publish to the official MCP Registry</h2>
<p>We index the <a href="https://registry.modelcontextprotocol.io">official MCP Registry</a>, the shared directory run by the MCP project. Publishing there also gets you into the clients and directories that read it.</p>
<ol><li>Write a <code>server.json</code> with your server's name, description and remote URL or package.</li>
<li>Install <a href="https://github.com/modelcontextprotocol/registry">mcp-publisher</a>, log in with GitHub or your domain, and run <code>mcp-publisher publish</code>.</li></ol>
<p>Your page appears here after our next daily refresh.</p>
<h2>2. Make the page strong</h2>
<ul><li>Give a remote endpoint (Streamable HTTP) so we can list your tools. Agents with listed tools rank higher.</li>
<li>Write tool descriptions for people, not just models: they are shown on your page.</li>
<li>Set <code>websiteUrl</code> and <code>repository</code> in <code>server.json</code>.</li></ul>
<h2 id="claim">Claim or correct a listing</h2>
<p>Open an issue at <a href="{e(repo)}/issues/new">{e(repo)}</a> from the GitHub account or with an email at the domain in your registry name. Tell us the category, pricing and anything wrong on the page. We will add a verified-publisher badge.</p>
<h2>Not an MCP server?</h2>
<p>We plan to cover A2A agents and agent APIs next. Open an issue with your agent card or API docs and we will tell you when it can be listed.</p>"""
    return page(cfg, "/submit/", f"List your AI agent or MCP server for free | {SITE}",
                "Get your AI agent or MCP server listed on Agents Index for free.", body)


def developers(cfg):
    u = cfg["site_url"]
    body = f"""<h1>API and MCP endpoint</h1>
<p class="lede">Agents can use {SITE} to find other agents. No key, no sign-up. Please cache results; data changes once a day.</p>
<h2>MCP</h2><pre><code>claude mcp add --transport http agentsindex {u}/mcp</code></pre>
<p>Tools: <code>search_agents(query, category?, live_only?)</code>, <code>get_agent(id)</code>, <code>list_categories()</code>.</p>
<h2>JSON</h2>
<ul><li><a href="/api/search?q=email"><code>GET /api/search?q=email&amp;category=communication&amp;live=1</code></a>: top matches.</li>
<li><a href="/api/agents"><code>GET /api/agents</code></a>: every listing, compact form.</li>
<li><code>GET /api/agent/{{slug or registry id}}</code>: full record for one agent, including tools.</li>
<li><a href="/api/categories"><code>GET /api/categories</code></a>: categories with counts.</li></ul>
<p>Data is CC BY 4.0: credit "{SITE}" with a link.</p>"""
    return page(cfg, "/developers/", f"Agents Index API and MCP server", "Free JSON API and MCP endpoint for finding AI agents.", body)


def about(cfg):
    body = f"""<h1>About {SITE}</h1>
<p class="lede">An independent index of AI agents and MCP servers.</p>
<p>There are now thousands of agents that can send your email, query your database or generate a video, and they live in many separate places. {SITE} lists them in one place by what they do, checks them ourselves, and publishes the evidence so people and AI assistants can choose with confidence.</p>
<p>We are not affiliated with Anthropic, OpenAI or the MCP project. Contact: open an issue at <a href="{e(cfg['repo_url'])}">{e(cfg['repo_url'])}</a>.</p>"""
    return page(cfg, "/about/", f"About {SITE}", "About Agents Index, an independent index of AI agents.", body)


def not_found(cfg):
    body = '<h1>Not found</h1><p>That agent may have been removed from the registry. Try <a href="/search/">search</a> or <a href="/categories/">categories</a>.</p>'
    return page(cfg, "/404.html", f"Not found | {SITE}", "Page not found.", body, noindex=True)
