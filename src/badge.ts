// README badge: "Agents Index | Online · 12 tools". Cached for an hour.
const STATUS: Record<string, [string, string]> = {
  online: ["Online", "#1f7a4d"],
  auth: ["Online", "#1f7a4d"],
  local: ["Runs locally", "#8a5a00"],
  down: ["Unreachable", "#a23b2a"],
};

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
const width = (s: string) => Math.round(s.length * 6.4 + 14);

export function badgeSvg(rec: { status: string; tools: unknown[] } | null): Response {
  const left = "Agents Index";
  const [label, color] = rec ? STATUS[rec.status] || ["Listed", "#555"] : ["Not listed", "#999"];
  const right = rec && rec.tools?.length ? `${label} · ${rec.tools.length} tools` : label;
  const lw = width(left), rw = width(right), w = lw + rw;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="20" role="img" aria-label="${esc(left)}: ${esc(right)}">
<title>${esc(left)}: ${esc(right)}</title><clipPath id="r"><rect width="${w}" height="20" rx="3"/></clipPath>
<g clip-path="url(#r)"><rect width="${lw}" height="20" fill="#16181d"/><rect x="${lw}" width="${rw}" height="20" fill="${color}"/></g>
<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">
<text x="${lw / 2}" y="14">◆ ${esc(left)}</text><text x="${lw + rw / 2}" y="14">${esc(right)}</text></g></svg>`;
  return new Response(svg, { headers: { "Content-Type": "image/svg+xml; charset=utf-8", "Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*" } });
}
