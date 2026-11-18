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
