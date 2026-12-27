"""Home, category, and static info pages."""
from categories import BY_SLUG, CATEGORIES, OTHER
from render import SITE, TAGLINE, badges, breadcrumbs, card, e, nofollow, page

CATEGORY_LIMIT = 300


def stats(agents):
    live = sum(1 for r in agents if r["status"] in ("online", "auth"))
    tools = sum(len(r["tools"]) for r in agents)
    return {"total": len(agents), "live": live, "tools": tools}


def home(cfg, agents, by_cat, guides=(), best=()):
    st = stats(agents)
    new_items = sorted((r for r in agents if "new" in r.get("badges", []) and r["status"] in ("online", "auth")),
                       key=lambda r: (r["first_seen"], r["score"]), reverse=True)[:6]
    best_links = "".join(f'<li><a href="/best/{e(b["slug"])}/">{e(b["title"])}</a></li>' for b in best)
    guide_links = "".join(f'<li><a href="/guides/{e(g["slug"])}/">{e(g["title"])}</a></li>' for g in guides)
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
              "logo": cfg["site_url"] + "/icon-512.png"}
    body = f"""<section class="hero">
<h1>Find an AI agent that can do the job.</h1>
<p class="lede">{st['total']:,} agents and MCP servers from the official registry. We connect to every remote one ourselves, list its real tools, and show whether it is up right now.</p>
<form class="search" action="/search/" role="search"><input name="q" type="search" placeholder="Search: send email, generate video, query Postgres…" aria-label="Search agents" autocomplete="off"><button>Search</button></form>
<ul class="kpis"><li><strong>{st['total']:,}</strong> listed</li><li><strong>{st['live']:,}</strong> answered our probe</li><li><strong>{st['tools']:,}</strong> tools catalogued</li></ul>
</section>
{sponsor_slot([r for r in agents if (r.get("sponsor") or {}).get("home")], "on the homepage")}
<section><h2>Browse by what you need</h2><ul class="cats">{cats}</ul></section>
<section><h2>Official agents from companies you know</h2><p class="muted">Endpoints published under the company's own verified domain, ordered by how widely used that domain is.</p><ul class="cards">{''.join(card(r) for r in top)}</ul></section>
<section><h2>New this month</h2><ul class="cards">{''.join(card(r) for r in new_items)}</ul><p><a href="/new/">All new agents →</a> · <a href="/popular/">Popular →</a> · <a href="/official/">Official →</a></p></section>
<section><h2>Hand-checked best lists</h2><ul class="links">{best_links}</ul></section>
<section><h2>Guides</h2><ul class="links">{guide_links}</ul></section>
<section class="pitch"><h2>Built an agent?</h2><p>Listing is free: publish to the official MCP Registry or <a href="/submit/">submit it here</a>. Need it reviewed fast or want more reach? <a href="/advertise/">Fast-track and sponsored placement</a>.</p></section>"""
    return page(cfg, "/", f"{SITE}: AI agents and MCP servers, checked and ranked", TAGLINE, body, ld=(site_ld, org_ld))


def sponsor_slot(items, where):
    """Labeled paid slot, kept outside the ranking. Empty slot advertises itself."""
    # Paying sponsors before our own house slot; at most three.
    paid = sorted((r for r in items if "sponsored" in r.get("badges", [])),
                  key=lambda r: r["sponsor"].get("order") == "house")[:3]
    if paid:
        return f'<section class="sponsor-row"><h2>Sponsored</h2><ul class="cards">{"".join(card(r) for r in paid)}</ul></section>'
    return (f'<aside class="sponsor-row"><a class="sponsor-empty" href="/advertise/">Sponsored slot available {e(where)}: '
            f'put your agent here, clearly labeled, without touching the ranking. See pricing →</a></aside>')


def category(cfg, slug, items, best=()):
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
    rows = "".join(f'<tr><td>{i + 1}</td><td><a href="/agents/{e(r["slug"])}/"{nofollow(r)}>{e(r["title"])}</a><div class="muted">{e(r["description"][:110])}</div></td>'
                   f'<td><span class="st st-{e(r["status"])}"></span>{e(r["status"])} {badges(r, skip=("sponsored",))}</td><td>{len(r["tools"]) or "–"}</td><td>{r["score"]}</td></tr>'
                   for i, r in enumerate(shown))
    body = f"""{crumb_html}
<h1>Best {e(c[1])} AI agents and MCP servers ({year})</h1>
<p class="lede">{e(c[2])} {len(items)} listed, {live} answered our latest probe. Ranked by <a href="/methodology/#score">evidence score</a>: live status, uptime, real tools and their documentation, how widely used the publisher is, and freshness. Money cannot change this order; sponsors appear only in the labeled slot above it.</p>
{sponsor_slot([r for r in items if slug in (r.get("sponsor") or {}).get("categories", [slug])], "in " + c[1])}
{"".join(f'<p>Short on time? Our hand-checked shortlist: <a href="/best/{e(b["slug"])}/">{e(b["title"])}</a>.</p>' for b in best)}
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
<p>We read the <a href="https://registry.modelcontextprotocol.io">official MCP Registry</a> every day and keep the latest active version of each server. The registry checks that a publisher controls the domain or GitHub account in the server's name before it accepts a listing, so every publisher shown here has passed that check. Deprecated or deleted entries drop out on the next refresh. New registry servers go live a few days after they first appear. Our review queue is long right now, so an approved free submission can take up to a month to go live. Fast-track and sponsored listings skip that wait. The wait never changes a score or a rank.</p>
<p>We list servers that answered our probe, plus local packages with public source code. To keep the index useful, we show at most 20 servers per publisher, choosing their highest-scoring ones.</p>
<h2 id="probe">How we check status</h2>
<p>For each remote endpoint our probe sends the standard MCP <code>initialize</code> request and then <code>tools/list</code>. It never calls a tool. Results:</p>
<ul><li><strong>Online</strong>: the endpoint completed the handshake and listed its tools.</li>
<li><strong>Online · sign-in required</strong>: the endpoint answered but asked for OAuth or an API key. That is normal for agents that act on your account.</li>
<li><strong>Unreachable</strong>: no valid MCP answer within 12 seconds.</li>
<li><strong>Runs locally</strong>: the server ships as an npm, PyPI or Docker package and has no public endpoint to check.</li></ul>
<p>Uptime is the share of our recent daily checks (up to 14) that came back online or sign-in required. Response time is how long the <code>initialize</code> call took from our probe.</p>
<h2 id="score">Evidence score</h2>
<p>Out of 100, and the parts add up to exactly 100, so a perfect score is rare: answering our probe (26; sign-in endpoints that reply 401 count as answering), uptime over our last checks (up to 10), response time (up to 4; one second or faster earns all of it), number of tools it exposes (up to 8; 24 or more earns all of it), how many of those tools have a real description (up to 4) and a title (up to 2) (endpoints that require sign-in hide their tools from anonymous checks, so they get a neutral 7 for these three), how widely used the publisher's verified domain is on the <a href="https://tranco-list.eu">Tranco top-1M list</a> (up to 20 on a log scale: about the top 200 earns all of it, the top 10k about 11, the top 1M about 1.5), first-party endpoint hosted on the publisher's own verified domain (6), linked source code (5), website (3), domain-verified publisher (4; GitHub-verified 2), freshness of the last registry update (up to 5, falling to 0 at a year), and a usable description (up to 3). A namespace that publishes more than 10 servers loses up to 8 points, because bulk-generated wrappers are hard to tell apart. Category rankings sort by this score.</p>
<h2 id="policy">What we don't list</h2>
<p>Agents for sexual or adult content, and tools sold as deepfake makers, are not listed, whatever their score. Face-swap and other image and video editing tools are listed like any other tool. Tools that detect or moderate such content are welcome.</p>
<h2 id="neutrality">Neutrality</h2>
<p>Rankings cannot be bought. We sell two things, both described on the <a href="/advertise/">advertise page</a>: a fast-track review of a submission (we look sooner and the listing spends 7 days in the Sponsored slot; it still has to pass the same checks), and sponsored slots, which sit above the ranking with a Sponsored label and a <code>rel="sponsored"</code> link. Neither changes an evidence score or a rank. User reviews are shown separately on each agent page and do not change them either.</p>
<h2 id="badges">Badges</h2>
<ul><li><strong>Official</strong>: the endpoint is on the publisher's own verified domain, that domain is not a shared hosting platform, and it appears on the <a href="https://tranco-list.eu">Tranco top-1M list</a>. A verified endpoint on a smaller domain still shows "endpoint on publisher's own domain" and earns the first-party points.</li>
<li><strong>Popular</strong>: the source repository has 500 or more GitHub stars, or the publisher's domain is in the Tranco top 10,000.</li>
<li><strong>New</strong>: first appeared in the official MCP Registry in the last 30 days (from the registry's version history).</li>
<li><strong>Partner</strong>: the publisher claimed the listing by writing to us from its own domain or repository and confirmed the page details. We ask partners to link to their page, for example with our README badge, but the badge is not required.</li>
<li><strong>Sponsored</strong>: paid placement. Always labeled.</li></ul>
<h2 id="categories">Categories</h2>
<p>Categories are assigned automatically from the description, name and tool names. Publishers can correct them by <a href="/submit/#claim">claiming their listing</a>.</p>"""
    return page(cfg, "/methodology/", f"Methodology: how agents are checked and ranked | {SITE}",
                "How Agents Index collects, probes and ranks AI agents and MCP servers.", body)


def submit_form(offers, plan="free"):
    cats = "".join(f'<option value="{c[0]}">{e(c[1])}</option>' for c in CATEGORIES)
    ft = offers["fast_track"]
    return f"""<form id="submit-form" class="form" novalidate>
<label>Agent name<input name="name" required maxlength="80" placeholder="Acme Support Agent"></label>
<label>Website or docs URL<input name="url" type="url" required maxlength="300" placeholder="https://acme.com/agent"></label>
<label>MCP endpoint (optional)<input name="mcp_url" type="url" maxlength="300" placeholder="https://mcp.acme.com/mcp"></label>
<label>A2A agent card URL (optional)<input name="a2a_url" type="url" maxlength="300" placeholder="https://acme.com/.well-known/agent-card.json"></label>
<label>Source repository (optional)<input name="repo" type="url" maxlength="300" placeholder="https://github.com/acme/agent"></label>
<label>What does it do? (one or two sentences)<textarea name="description" required maxlength="500" rows="3"></textarea></label>
<label>Category<select name="category">{cats}</select></label>
<label>Your email (we reply here; never shown)<input name="email" type="email" required maxlength="200"></label>
<input class="hp" name="website2" tabindex="-1" autocomplete="off" aria-hidden="true">
<fieldset class="form"><legend><strong>Review</strong></legend>
<label class="opt"><input type="radio" name="plan" value="free" {'checked' if plan == 'free' else ''}> <span><strong>Free</strong>: reviewed in the order received. The queue is long right now, so a free listing can take up to a month to go live.</span></label>
<label class="opt"><input type="radio" name="plan" value="fast_track" {'checked' if plan == 'fast_track' else ''}> <span><strong>Fast-track, ${ft['usd']}</strong>: {e(ft['summary'])} Same checks as free; paying does not guarantee approval (declined = refunded).</span></label>
</fieldset>
<button class="btn" type="submit">Submit</button>
<p id="submit-status" class="notice" hidden></p>
</form>"""


def submit(cfg, offers):
    body = f"""<h1>List your agent</h1>
<p class="lede">Listing is free. Your agent gets a page with its tools, live status and copy-paste setup for Claude, ChatGPT, Cursor and VS Code, written so that AI assistants and search engines can cite it.</p>
<h2>Option A: publish to the official MCP Registry (automatic)</h2>
<p>We read the <a href="https://registry.modelcontextprotocol.io">official MCP Registry</a> every day. Publish there and your page appears a few days after the server first shows up in the registry, no form needed. <a href="/submit/">Fast-track</a> puts it live on the next daily refresh. Step by step: <a href="/guides/publish-mcp-server-to-official-registry/">how to publish to the MCP Registry</a>.</p>
<h2 id="form">Option B: submit it here</h2>
<p>For MCP servers not in the registry, A2A agents, and agents with a verifiable MCP/A2A endpoint. Free submissions are reviewed in weekly Monday batches and require a working endpoint or public MCP package (pure websites without an MCP/A2A endpoint are declined from the free index). Need faster review or guaranteed visibility? Choose <strong>Fast-track ($29)</strong> below or see <a href="#promote">Sponsored placement ($99)</a>.</p>
{submit_form(offers)}
<h2 id="promote">No MCP or A2A endpoint yet? Promote your AI tool</h2>
<p>Only servers with a working MCP endpoint, A2A agent card, or public MCP package qualify for the free index. If you are promoting an AI web app or want guaranteed top-of-page reach, book a labeled <strong>Sponsored placement ($99 one-time)</strong>: 30 days in the homepage sponsor row plus 1 year at the top of one category page and its hand-checked Best list. <a href="/advertise/#sponsor">Order on the advertise page</a> or email <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a> with your site URL, one-line pitch, and category.</p>
<h2 id="claim">Claim or correct a listing</h2>
<p>Use the form above with the same name, or email <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a> from an address at the domain in your registry name (or link us to the repository that proves you own it). Tell us the category and anything wrong on the page. Publishers who claim their listing get the Partner badge; we ask them to link back, for example with our README badge.</p>
<p>Claimed publishers get a monthly report for their listing that we don't publish: Google Search impressions and clicks for the page, the search queries that found it, and the probe history of your endpoint. Free, by email.</p>
<p>Once your listing is claimed we send you a review invite link to share with your users; reviews that come through it are labeled "Invited by the publisher". You can also reply to reviews of your agent. <a href="/review/#publishers">How reviews work</a>.</p>
<h2>Tips for a strong page</h2>
<ul><li>Give a remote endpoint (Streamable HTTP) so we can list your tools. Agents with listed tools rank higher.</li>
<li>Write tool descriptions for people, not just models: they are shown on your page.</li>
<li>More in <a href="/guides/get-your-ai-agent-discovered/">how to get your AI agent discovered</a>.</li></ul>"""
    return page(cfg, "/submit/", f"Submit your AI agent or MCP server (free) | {SITE}",
                "List your AI agent, MCP server or A2A agent on Agents Index for free. Optional fast-track review.", body)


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
<p>We are not affiliated with Anthropic, OpenAI or the MCP project. Contact: <a href="mailto:{e(cfg['contact_email'])}">{e(cfg['contact_email'])}</a>.</p>"""
    return page(cfg, "/about/", f"About {SITE}", "About Agents Index, an independent index of AI agents.", body)


def not_found(cfg):
    body = '<h1>Not found</h1><p>That agent may have been removed from the registry. Try <a href="/search/">search</a> or <a href="/categories/">categories</a>.</p>'
    return page(cfg, "/404.html", f"Not found | {SITE}", "Page not found.", body, noindex=True)
