// Copy buttons on agent pages, and client-side search over /data/index.json.
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest(".copy");
  if (!btn) return;
  const code = btn.closest(".snip").querySelector("code").textContent;
  navigator.clipboard.writeText(code).then(() => { btn.textContent = "Copied"; setTimeout(() => (btn.textContent = "Copy"), 1500); });
});

const results = document.getElementById("results");
if (results) {
  const q = new URLSearchParams(location.search).get("q") || "";
  const input = document.getElementById("q");
  const status = document.getElementById("search-status");
  input.value = q;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const label = { online: "Online", auth: "Online · sign-in required", local: "Runs locally", down: "Unreachable", unknown: "Not checked" };
  fetch("/data/index.json").then((r) => r.json()).then((all) => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) { status.textContent = `${all.length.toLocaleString()} agents indexed. Type what you need.`; return; }
    const scored = [];
    for (const a of all) {
      const title = a.title.toLowerCase(), desc = a.description.toLowerCase(), kw = a.kw.toLowerCase();
      let s = 0;
      for (const t of terms) {
        const hit = (title.includes(t) ? 6 : 0) + (desc.includes(t) ? 3 : 0) + (kw.includes(t) ? 2 : 0) + (a.category.includes(t) ? 2 : 0);
        if (!hit) { s = 0; break; }
        s += hit;
      }
      if (s) scored.push([s + a.score / 25, a]);
    }
    scored.sort((x, y) => y[0] - x[0]);
    status.textContent = `${scored.length} matches for “${q}”.`;
    results.innerHTML = scored.slice(0, 60).map(([, a]) => `<li class="card"><a href="/agents/${esc(a.slug)}/">
<div class="card-h"><strong>${esc(a.title)}</strong><span class="st st-${esc(a.status)}">${esc(label[a.status] || a.status)}</span></div>
<p>${esc(a.description.slice(0, 160))}</p><div class="meta"><span>${esc(a.publisher)}</span>${a.tools ? `<span>${a.tools} tools</span>` : ""}<span>Score ${a.score}</span></div></a></li>`).join("");
  });
}

// Submission and order forms (/submit/, /advertise/). Paid plans redirect to the payment provider's checkout.
const MESSAGES = {
  pending: (id) => `Thanks! Your submission is in the review queue. Reference: ${id}. We reply by email, usually within 7 days.`,
  payment_unavailable: (id) => `Received (reference ${id}). Online payment is not open yet, so we will email you a payment link within one business day. Nothing has been charged.`,
};
function wireForm(formId, statusId) {
  const form = document.getElementById(formId);
  if (!form) return;
  const status = document.getElementById(statusId);
  const show = (text) => { status.hidden = false; status.textContent = text; };
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const btn = form.querySelector("button[type=submit]");
    const data = Object.fromEntries(new FormData(form).entries());
    btn.disabled = true;
    show("Sending…");
    try {
      const res = await fetch("/api/submit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) { show(body.error || "Something went wrong. Please try again."); btn.disabled = false; return; }
      if (body.approve_url) { show("Redirecting to secure checkout…"); location.href = body.approve_url; return; }
      show((MESSAGES[body.status] || MESSAGES.pending)(body.id || ""));
      form.reset();
    } catch {
      show("Network error. Please try again.");
    }
    btn.disabled = false;
  });
}
wireForm("submit-form", "submit-status");
wireForm("sponsor-form", "sponsor-status");

// Checkout return page: confirm the payment and say what happens next.
const done = document.getElementById("done-status");
if (done) {
  const params = new URLSearchParams(location.search);
  const id = params.get("id") || "";
  const next = { fast_track: "We will review it within 2 business days and email you.", sponsor: "We will confirm the slot by email within one business day." };
  if (params.get("cancel")) {
    done.textContent = `Payment cancelled. Nothing was charged. Reference: ${id}. You can submit again any time.`;
  } else {
    const confirm = (attempt) => fetch("/api/order/confirm", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) })
      .then((r) => r.json().then((b) => ({ ok: r.ok, b })))
      .then(({ ok, b }) => {
        if (ok && b.status === "paid") done.textContent = `Payment received, thank you. Reference: ${id}. ${next[b.plan] || ""}`;
        else done.textContent = `We could not confirm the payment yet (${b.detail || b.error || "pending"}). If you were charged, we will see it and email you. Reference: ${id}.`;
      })
      .catch(() => (attempt < 2 ? setTimeout(() => confirm(attempt + 1), 3000) : (done.textContent = `Connection problem while confirming. If you were charged, we will see it and email you. Reference: ${id}.`)));
    confirm(0);
  }
}
