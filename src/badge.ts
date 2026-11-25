// README badge: "Agents Index | Online · 12 tools". Cached for an hour.
const STATUS: Record<string, [string, string]> = {
  online: ["Online", "#1f7a4d"],
  auth: ["Online", "#1f7a4d"],
  local: ["Runs locally", "#8a5a00"],
  down: ["Unreachable", "#a23b2a"],
};

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
const width = (s: string) => Math.round(s.length * 6.4 + 14);

type BadgeRecord = { status: string; tools: unknown[]; rating?: { avg: number; count: number } | null };

/** style "reviews": "★ 4.6 · 12 reviews", or an invitation to write the first one. */
function rightSide(rec: BadgeRecord | null, style: string): [string, string] {
  if (!rec) return ["Not listed", "#999"];
  if (style === "reviews") {
    const r = rec.rating;
    return r && r.count ? [`★ ${r.avg.toFixed(1)} · ${r.count} review${r.count === 1 ? "" : "s"}`, "#b7791f"] : ["Write a review", "#2b6cb0"];
  }
  const [label, color] = STATUS[rec.status] || ["Listed", "#555"];
  return [rec.tools?.length ? `${label} · ${rec.tools.length} tools` : label, color];
}

export function badgeSvg(rec: BadgeRecord | null, style = "status"): Response {
  const left = "Agents Index";
  const [right, color] = rightSide(rec, style);
  const lw = width(left), rw = width(right), w = lw + rw;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="20" role="img" aria-label="${esc(left)}: ${esc(right)}">
<title>${esc(left)}: ${esc(right)}</title><clipPath id="r"><rect width="${w}" height="20" rx="3"/></clipPath>
<g clip-path="url(#r)"><rect width="${lw}" height="20" fill="#16181d"/><rect x="${lw}" width="${rw}" height="20" fill="${color}"/></g>
<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">
<text x="${lw / 2}" y="14">◆ ${esc(left)}</text><text x="${lw + rw / 2}" y="14">${esc(right)}</text></g></svg>`;
  return new Response(svg, { headers: { "Content-Type": "image/svg+xml; charset=utf-8", "Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*" } });
}
