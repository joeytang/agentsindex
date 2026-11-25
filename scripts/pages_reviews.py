"""User reviews: approved ones live in reviews.json (written by scripts/reviews.py), the form at /review/.
Reviews sit beside the evidence score and never change it or the rank."""
from urllib.parse import quote

from render import SITE, e, page

GOOGLE_CLIENT_ID = "850186126676-4bb1nru8tp8reggeet9nfa6kv0ahpf2t.apps.googleusercontent.com"  # same as src/reviews.ts
RATING_LD_MIN = 3  # star snippets only once a few independent reviews exist


def attach(agents, reviews):
    """New records with their approved reviews (newest first) and a rating summary, or None without reviews."""
    by_agent = {}
    for rv in reviews:
        by_agent.setdefault(rv["agent"], []).append(rv)
    out = []
    for r in agents:
        mine = sorted(by_agent.get(r["slug"], []), key=lambda x: x["date"], reverse=True)
        rating = {"avg": round(sum(x["rating"] for x in mine) / len(mine), 1), "count": len(mine)} if mine else None
        out.append({**r, "reviews": mine, "rating": rating})
    return out


def stars(n):
    n = int(n + 0.5)  # 4.5 shows five stars, matching the 4.5 next to it
    return f'<span class="stars" aria-label="{n} out of 5 stars">{"★" * n}{"☆" * (5 - n)}</span>'


def review_item(cfg, r, rv):
    labels = [lbl for lbl, on in (("Invited by the publisher", rv.get("invited")), ("Received an incentive", rv.get("incentive"))) if on]
    tags = "".join(f' · <span class="tag">{e(x)}</span>' for x in labels)
    use = f'<p class="muted">Uses it for: {e(rv["use_case"])}</p>' if rv.get("use_case") else ""
    reply = f'<blockquote class="reply"><strong>Publisher reply:</strong> {e(rv["reply"]["text"])}</blockquote>' if rv.get("reply") else ""
    return (f'<li class="review"><div>{stars(rv["rating"])} <strong>{e(rv.get("title") or "")}</strong></div>'
            f'<p>{e(rv["body"])}</p>{use}<p class="muted">{e(rv["name"])} · {e(rv["date"])}{tags} · <a href="{e(report_href(cfg, r, rv))}">Report</a></p>{reply}</li>')


def report_href(cfg, r, rv):
    subject = f"Report review {rv['id']} of {r['slug']}"
    body = f"Review {rv['id']} on {cfg['site_url']}/agents/{r['slug']}/#reviews\n\nWhat is wrong with it:\n"
    return f"mailto:{cfg['contact_email']}?subject={quote(subject)}&body={quote(body)}"


def reviews_block(cfg, r):
    write = f'<a class="btn ghost" href="/review/?agent={e(r["slug"])}">Write a review</a>'
    if not r.get("rating"):
        return (f'<section id="reviews"><h2>Reviews</h2><p>No reviews yet. Have you used {e(r["title"])}? '
                f'Tell other developers how it went; you sign in with Google and it takes two minutes.</p><p>{write}</p></section>')
    rt = r["rating"]
    items = "".join(review_item(cfg, r, rv) for rv in r["reviews"])
    return (f'<section id="reviews"><h2>Reviews</h2><p>{stars(rt["avg"])} <strong>{rt["avg"]}</strong> out of 5 from '
            f'{rt["count"]} review{"s" if rt["count"] != 1 else ""}. Reviews are from users signed in with Google, checked before they appear, '
            f'and kept separate from the <a href="/methodology/#score">evidence score</a>.</p><ul class="reviews">{items}</ul><p>{write}</p></section>')


def rating_ld(r):
    """Fields to merge into the SoftwareApplication JSON-LD once enough reviews exist."""
    rt = r.get("rating")
    if not rt or rt["count"] < RATING_LD_MIN:
        return {}
    return {"aggregateRating": {"@type": "AggregateRating", "ratingValue": rt["avg"], "reviewCount": rt["count"], "bestRating": 5, "worstRating": 1},
            "review": [{"@type": "Review", "author": {"@type": "Person", "name": rv["name"]}, "datePublished": rv["date"],
                        "reviewBody": rv["body"], "reviewRating": {"@type": "Rating", "ratingValue": rv["rating"], "bestRating": 5}}
                       for rv in r["reviews"][:5]]}


def review_badge_snippet(cfg, r):
    u = cfg["site_url"]
    return f"[![Reviews on Agents Index]({u}/badge/{r['slug']}.svg?style=reviews)]({u}/review/?agent={r['slug']})"


def review_page(cfg):
    radios = lambda name: "".join(  # noqa: E731
        f'<label class="opt"><input type="radio" name="{name}" value="{v}" required> <span>{lbl}</span></label>' for v, lbl in (("no", "No"), ("yes", "Yes")))
    rating = "".join(f'<label class="opt"><input type="radio" name="rating" value="{n}" required> <span>{stars(n)} {n}</span></label>' for n in range(5, 0, -1))
    body = f"""<h1>Review <a id="review-agent" href="/">this agent</a></h1>
<p class="lede">Tell other developers what it was like to use. One review per Google account per agent; you can come back and update it.</p>
<div id="g_id_onload" data-client_id="{GOOGLE_CLIENT_ID}" data-callback="onGoogleSignIn" data-auto_prompt="true" data-cancel_on_tap_outside="false" data-itp_support="true" data-use_fedcm_for_prompt="true"></div>
<p><strong>1. Sign in with Google</strong> so we know each review comes from a real person. We show your first name and last initial, never your email.</p>
<div class="g_id_signin" data-type="standard" data-text="signin_with" data-shape="pill"></div><p id="review-who" class="muted"></p>
<form id="review-form" class="form"><input type="hidden" name="agent"><input type="hidden" name="invite">
<p><strong>2. Your review</strong></p>
<fieldset class="form"><legend>Rating</legend>{rating}</fieldset>
<label>Title <input name="title" maxlength="100" placeholder="One line: what stood out"></label>
<label>Your experience <textarea name="body" rows="6" minlength="40" maxlength="3000" required placeholder="What did you use it for, what worked, what did not?"></textarea></label>
<label>What do you use it for? <input name="use_case" maxlength="200" placeholder="e.g. pulling Stripe invoices into Claude"></label>
<fieldset class="form"><legend>Do you work for or with the publisher, or for a competing product?</legend>{radios("affiliated")}</fieldset>
<fieldset class="form"><legend>Did you receive anything (money, credits, a discount, a gift) for writing this review?</legend>{radios("incentive")}</fieldset>
<button class="btn" type="submit" disabled>Submit review</button>
<p id="review-status" class="notice" hidden></p></form>
<h2>How reviews work</h2>
<ul><li>We check every review before it appears, for spam, abuse, personal data and conflicts of interest. We publish negative reviews as well as positive ones.</li>
<li>Publishers and their staff cannot review their own agent. Publishers can reply.</li>
<li>Reviews a publisher asked for are labeled "Invited by the publisher"; reviews written in exchange for anything are labeled "Received an incentive".</li>
<li>Reviews never change an agent's evidence score or rank. Full rules: <a href="/terms/#reviews">terms</a>, <a href="/privacy/">privacy</a>.</li></ul>
<h2 id="publishers">Publishers: ask your users</h2>
<p>Send your users to <code>{e(cfg['site_url'])}/review/?agent=&lt;your-slug&gt;</code>, or add the reviews badge to your README; the snippet is on your agent's page. Claimed listings get an invite link, so reviews you asked for are labeled honestly. Do not offer anything in return for a positive review.</p>"""
    return page(cfg, "/review/", f"Write a review | {SITE}", "Review an AI agent or MCP server you have used.", body, noindex=True)
