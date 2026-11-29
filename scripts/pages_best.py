"""Best X lists: hand-picked official servers per job, kept in content/best/*.json, with live status from the build."""
import json
from pathlib import Path

from categories import BY_SLUG
from model import slugify
from pages_site import sponsor_slot
from render import SITE, badge, breadcrumbs, e, page

BEST_DIR = Path(__file__).resolve().parent.parent / "content" / "best"


def load_best():
    return [json.loads(f.read_text()) for f in sorted(BEST_DIR.glob("*.json"))]


def picked_slugs(lists):
    """Hand-picked agents count as reviewed: always listed and indexable, like submissions."""
    return {slugify(p["id"]) for b in lists for p in b["picks"]}


def connect_kind(r):
    hosted, local = bool(r.get("remotes")), bool(r.get("packages"))
    return "Hosted + local package" if hosted and local else "Hosted endpoint" if hosted else "Local package" if local else "–"


def resolve(b, by_slug):
    out = []
    for p in b["picks"]:
        r = by_slug.get(slugify(p["id"]))
        if r is None:
            print(f"best list {b['slug']}: {p['id']} is not listed, skipped")
            continue
        out.append((p, {**r, "title": p.get("name", r["title"])}))
    return out


def best_page(cfg, b, by_slug, lists):
    path = f"/best/{b['slug']}/"
    picks = resolve(b, by_slug)
    year = cfg["built_at"][:4]
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), ("Best lists", "/best/"), (b["title"], "")])
    list_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": b["title"], "numberOfItems": len(picks),
               "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{cfg['site_url']}/agents/{r['slug']}/", "name": r["title"]}
                                   for i, (_, r) in enumerate(picks)]}
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in b.get("faq", [])]}
    rows = "".join(f'<tr><td>{i + 1}</td><td><a href="#{e(r["slug"])}">{e(r["title"])}</a></td><td>{e(p["for"])}</td>'
                   f'<td>{connect_kind(r)}</td><td><span class="st st-{e(r["status"])}"></span>{e(r["status"])}</td></tr>'
                   for i, (p, r) in enumerate(picks))
    items = "".join(f"""<section class="pick" id="{e(r['slug'])}"><h3>{i + 1}. <a href="/agents/{e(r['slug'])}/">{e(r['title'])}</a> {badge(r['status'])}</h3>
<p><strong>Best for:</strong> {e(p['for'])}</p><p>{e(p['why'])}</p>
<p class="muted">{e(r['publisher']['label'])} · {connect_kind(r)}{f" · {len(r['tools'])} tools" if r['tools'] else ''} · Score {r['score']} · <a href="/agents/{e(r['slug'])}/">Setup and details →</a></p></section>"""
                    for i, (p, r) in enumerate(picks))
    cat = BY_SLUG.get(b["category"])
    # Same paid slot as the category page, above the list and outside it.
    sponsors = [r for r in by_slug.values() if b["category"] in (r.get("sponsor") or {}).get("categories", [])]
    more = f'<p>Want the full ranking, community servers included? See <a href="/category/{e(cat[0])}/">all {e(cat[1])} servers</a>.</p>' if cat else ""
    faq = "".join(f"<h3>{e(q['q'])}</h3><p>{e(q['a'])}</p>" for q in b.get("faq", []))
    others = "".join(f'<li><a href="/best/{e(o["slug"])}/">{e(o["title"])}</a></li>' for o in lists if o["slug"] != b["slug"])
    body = f"""{crumb_html}<article class="prose"><h1>{e(b['title'])} ({year})</h1>
<p class="muted">Reviewed by hand {e(b['updated'])} · status refreshed {e(cfg['built_at'])}</p>
<p class="lede">{e(b['intro'])}</p>
{sponsor_slot(sponsors, "on this list")}
<div class="table-wrap"><table class="rank"><thead><tr><th>#</th><th>Server</th><th>Best for</th><th>How to connect</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table></div>
{items}
<h2>How we picked</h2><p>{e(b['how'])} No one paid to be on this list; sponsors appear only in the labeled slot above it. Scores follow our <a href="/methodology/#score">methodology</a>.</p>
{more}
{f'<h2>FAQ</h2>{faq}' if faq else ''}</article>
<section><h2>More best lists</h2><ul class="links">{others}</ul></section>"""
    return page(cfg, path, f"{b['title']} ({year}): {len(picks)} official picks", b["description"], body, ld=(list_ld, faq_ld, crumb_ld))


def best_index(cfg, lists):
    items = "".join(f'<li><a href="/best/{e(b["slug"])}/"><strong>{e(b["title"])}</strong></a><p>{e(b["description"])}</p></li>' for b in lists)
    body = f'<h1>Best MCP servers, hand-checked</h1><p class="lede">Short lists of official servers for common jobs, each checked by hand against the registry and our daily probe. For full rankings, browse <a href="/categories/">categories</a>.</p><ul class="cats wide">{items}</ul>'
    return page(cfg, "/best/", f"Best MCP servers by job, hand-checked | {SITE}", "Hand-checked lists of the official MCP servers for databases, browsers, web search, developer tools and project management.", body)
