"""Terms, privacy and refund pages. Prices come from offers.json so the pages never disagree with checkout."""
from render import SITE, e, page

UPDATED = "2026-12-17"
PAYPAL_TERMS = "Payments are handled by our payment provider (currently PayPal); we never see your card details. Taxes may be added where required."
DODO_TERMS = ("Orders are processed by Dodo Payments, our reseller and merchant of record, which charges your card, adds any sales tax or VAT "
              "and issues the invoice; its buyer terms also apply. We never see your card details.")
PAYPAL_PRIVACY = "Payments are processed by PayPal under its own privacy policy."
DODO_PRIVACY = "Payments are processed by Dodo Payments, our merchant of record, under its own privacy policy; it shares the order status and your email with us."


def dodo_live(offers):
    """True once checkout runs through Dodo Payments (live product ids are in offers.json)."""
    return all(offers[p].get("dodo", {}).get("live") for p in ("fast_track", "sponsor"))


def contact_link(cfg):
    return f'<a href="mailto:{e(cfg["contact_email"])}">{e(cfg["contact_email"])}</a>'


def terms(cfg, offers):
    ft, sp = offers["fast_track"], offers["sponsor"]
    body = f"""<h1>Terms of service</h1>
<p class="muted">Last updated {UPDATED}.</p>
<p>{SITE} (agentsindex.org) is an independent directory of AI agents and MCP servers, run by an independent developer. By using the site, the API or the MCP endpoint, or by buying a paid service, you agree to these terms.</p>
<h2>The directory</h2>
<ul><li>Listings come from the official MCP Registry and from submissions. We probe public endpoints and publish what we observe. Data can be out of date or wrong; check an agent yourself before you rely on it.</li>
<li>We are not affiliated with the agents we list, and listing an agent is not an endorsement. You use third-party agents at your own risk and under their own terms.</li>
<li>We may edit, re-categorize or remove any listing, for example if it is broken, misleading, unsafe or unlawful.</li>
<li>You may read and cite the site and the JSON API, with a link back. Do not overload the site or the API.</li></ul>
<h2 id="reviews">Reviews</h2>
<ul><li>Write a review only of an agent you have used, about your own experience, signed in with your own Google account. One review per account per agent.</li>
<li>Publishers, their staff and anyone paid by them may not review their own agent or a competitor's. Publishers may reply to reviews of their agent.</li>
<li>Say so in the form if you received anything for your review; it is then labeled. Publishers may ask users for reviews but may not offer anything in return for a positive one, or ask only happy users.</li>
<li>We check every review before it appears. We remove only what breaks these rules: spam, abuse, personal data, off-topic text, conflicts of interest, or reviews that are not about the reviewer's own experience. We publish negative reviews as well as positive ones, and we do not edit what you wrote except to remove personal data.</li>
<li>Reviews never change an evidence score or a rank, and no one can pay to remove a review. To report a review, email {contact_link(cfg)} with the page link.</li></ul>
<h2>Paid services</h2>
<ul><li><strong>{e(ft['name'])}, ${ft['usd']} (one-time):</strong> {e(ft['summary'])} It buys review speed and the 7-day Sponsored slot, not approval, ranking or score. A declined submission is refunded in full. Outbound links on a paid listing carry rel="sponsored", as search engines require.</li>
<li><strong>{e(sp['name'])}, ${sp['usd']}, {e(sp['term'])} (one-time, does not renew):</strong> {e(sp['summary'])} It does not change any score or ranking. We may decline a sponsor whose agent breaks these terms, in which case we refund.</li>
<li>Prices are in US dollars. {DODO_TERMS if dodo_live(offers) else PAYPAL_TERMS}{' Sponsored placements arranged by email (via our /api/pay/ link) are processed by PayPal instead, so Dodo does not collect tax or issue an invoice for them.' if dodo_live(offers) else ''}</li>
<li>Refunds follow our <a href="/refunds/">refund policy</a>.</li></ul>
<h2>Submissions</h2>
<p>When you submit or claim an agent, you confirm that you may do so and that the information is accurate. You let us publish the name, URLs, description and tool list on the site and in the API. Your email stays private.</p>
<h2>No warranty</h2>
<p>The site is provided as is, without warranties of any kind. To the extent the law allows, our total liability for any claim is limited to the amount you paid us in the 12 months before the claim.</p>
<h2>Changes and contact</h2>
<p>We may update these terms; the date above changes when we do. Questions: {contact_link(cfg)}.</p>"""
    return page(cfg, "/terms/", f"Terms of service | {SITE}", f"Terms for using {SITE} and its paid listing services.", body)


def privacy(cfg, offers):
    body = f"""<h1>Privacy policy</h1>
<p class="muted">Last updated {UPDATED}.</p>
<h2>What we collect</h2>
<ul><li><strong>Submissions and orders:</strong> what you enter in our forms (agent name, URLs, description, category) and your email. For paid orders, the order and payment status and IDs our payment provider returns. We do not receive card or bank details.</li>
<li><strong>Reviews:</strong> when you sign in with Google to write a review, Google sends us your name, email address and Google account ID. We keep the account ID (one review per account per agent), the domain of your email (to catch publishers reviewing themselves) and your first name and last initial, which we publish with your review. We do not keep or publish your email address.</li>
<li><strong>Technical data:</strong> our host, Cloudflare, processes IP addresses and request logs to serve and protect the site. We use the IP address briefly to rate-limit the forms.</li>
<li>We do not use advertising or analytics cookies, and we do not sell personal data.</li></ul>
<h2>How we use it</h2>
<p>To review submissions, deliver paid services, answer you and keep the site secure. Public listing fields are published; your email is not.</p>
<h2>Where it is stored</h2>
<p>Submission records are stored with Cloudflare. {DODO_PRIVACY if dodo_live(offers) else PAYPAL_PRIVACY}{' Sponsored placements arranged by email are processed by PayPal under its own privacy policy.' if dodo_live(offers) else ''}</p>
<h2>Your choices</h2>
<p>Email {contact_link(cfg)} to see, correct or delete your data, or to remove a listing you own. We keep order records as long as tax and accounting rules require.</p>
<h2>Agents we list</h2>
<p>We probe publicly listed endpoints with standard MCP requests (initialize and tools/list) and publish the results. Publishers can ask us to stop probing an endpoint.</p>"""
    return page(cfg, "/privacy/", f"Privacy policy | {SITE}", f"What {SITE} collects, why, and how to have it deleted.", body)


def refunds(cfg, offers):
    ft, sp = offers["fast_track"], offers["sponsor"]
    body = f"""<h1>Refund policy</h1>
<p class="muted">Last updated {UPDATED}.</p>
<ul><li><strong>{e(ft['name'])} (${ft['usd']}):</strong> full refund if we decline the submission, or if we do not review it within 2 business days. Once a submission is reviewed and listed, the service has been delivered.</li>
<li><strong>{e(sp['name'])} (${sp['usd']}):</strong> full refund if the slot you chose is not available, or if you cancel before the slot goes live. After it goes live, we refund the unused days pro rata if you ask within its run ({e(sp['term'])}).</li>
<li>Refunds go back to the original payment method, usually within 5 to 10 business days, depending on the payment provider.</li></ul>
<p>To ask for a refund, email {contact_link(cfg)} with the reference shown after you ordered.</p>"""
    return page(cfg, "/refunds/", f"Refund policy | {SITE}", f"When and how {SITE} refunds paid listing services.", body)
