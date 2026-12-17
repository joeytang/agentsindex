// Agents Index Worker. Static pages come from the assets binding; this handles
// the JSON API and a stateless MCP endpoint (Streamable HTTP, JSON responses)
// so agents can search the index without crawling it.

import { captureHandler, creemWebhookHandler, dodoWebhookHandler, paidFeedHandler, payLinkHandler, statusHandler, submitHandler, upgradeHandler, type OrdersEnv } from "./orders";
import { badgeSvg } from "./badge";
import { reviewHandler, type ReviewsEnv } from "./reviews";

interface Env extends OrdersEnv, ReviewsEnv {
  ASSETS: Fetcher;
}

interface Entry {
  id: string;
  slug: string;
  title: string;
  description: string;
  category: string;
  tags: string[];
  status: string;
  tools: number;
  score: number;
  url: string;
  publisher: string;
  kw: string;
}

type BadgeRecord = { status: string; tools: unknown[]; rating?: { avg: number; count: number } | null };

const SITE = "Agents Index";
// www and the old workers.dev address redirect here; API and MCP calls keep working on any host.
const CANONICAL_HOST = "agentsindex.org";
// Search Console ownership file; served here because the assets layer would 307 it to a path without .html.
const GOOGLE_VERIFICATION = "google3f267dface197e92.html";
// Public half of the key that publishes org.agentsindex/* to the official MCP Registry (private key: ~/.config/agentsindex/).
const MCP_REGISTRY_AUTH = "v=MCPv1; k=ed25519; p=W8E171RdOK0VLmcWDWXh5OetgQV4ihbslHBj0pCvLZI=";
// Glama connector claim (thcbnu account; same token as freellm-mcp). Glama rechecks it, so keep it published.
const GLAMA_PATHS = ["/.well-known/glama.json", "/mcp/.well-known/glama.json"];
const GLAMA_CLAIM = { $schema: "https://glama.ai/mcp/schemas/connector.json", claim: "glama_claim_hXVq_1u6qVbYcF_o_TUNVHxkB_eQImWm" };
// Discovery file for directories that look for /.well-known/mcp.json before listing an endpoint (mcpub.dev requires it).
const MCP_DISCOVERY = {
  name: "Agents Index",
  description: "Search MCP servers and AI agents, with daily handshake status (online, needs sign-in, not answering) and the tools each server reports.",
  registry_name: "org.agentsindex/agentsindex",
  endpoints: [{ transport: "streamable-http", url: "https://agentsindex.org/mcp" }],
  website: "https://agentsindex.org",
};
const MAX_LIMIT = 50;
const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=3600" };

let indexCache: { at: number; data: Entry[] } | null = null;

async function loadIndex(env: Env, origin: string): Promise<Entry[]> {
  if (indexCache && Date.now() - indexCache.at < 10 * 60_000) return indexCache.data;
  const res = await env.ASSETS.fetch(new Request(`${origin}/data/index.json`));
  if (!res.ok) throw new Error(`index load failed: ${res.status}`);
  const data = (await res.json()) as Entry[];
  indexCache = { at: Date.now(), data };
  return data;
}

function search(all: Entry[], query: string, category = "", liveOnly = false, limit = 10): Entry[] {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  const scored: [number, Entry][] = [];
  for (const a of all) {
    if (category && a.category !== category && !a.tags.includes(category)) continue;
    if (liveOnly && a.status !== "online" && a.status !== "auth") continue;
    let s = terms.length ? 0 : 1;
    const title = a.title.toLowerCase(), desc = a.description.toLowerCase(), kw = a.kw.toLowerCase();
    for (const t of terms) {
      const hit = (title.includes(t) ? 6 : 0) + (desc.includes(t) ? 3 : 0) + (kw.includes(t) ? 2 : 0) + (a.category.includes(t) ? 2 : 0);
      if (!hit) { s = 0; break; }
      s += hit;
    }
    if (s) scored.push([s + a.score / 25, a]);
  }
  scored.sort((x, y) => y[0] - x[0]);
  return scored.slice(0, Math.min(Math.max(limit, 1), MAX_LIMIT)).map(([, a]) => a);
}

function publicEntry(a: Entry, origin: string) {
  const { kw: _kw, ...rest } = a;
  return { ...rest, page: `${origin}/agents/${a.slug}/`, json: `${origin}/api/agent/${a.slug}` };
}

// Same FNV-1a as scripts/build.py shard_of(): full records live in 256 shard files.
function shardOf(slug: string): number {
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(slug)) h = Math.imul(h ^ b, 0x01000193) >>> 0;
  return h % 256;
}

async function agentRecord(env: Env, origin: string, idOrSlug: string): Promise<unknown | null> {
  const all = await loadIndex(env, origin);
  const hit = all.find((a) => a.id === idOrSlug || a.slug === idOrSlug);
  if (!hit) return null;
  const res = await env.ASSETS.fetch(new Request(`${origin}/data/a/${shardOf(hit.slug)}.json`));
  if (!res.ok) return publicEntry(hit, origin);
  const shard = (await res.json()) as Record<string, unknown>;
  return { ...(shard[hit.slug] as object), page: `${origin}/agents/${hit.slug}/` };
}

async function categories(env: Env, origin: string): Promise<unknown> {
  const res = await env.ASSETS.fetch(new Request(`${origin}/data/categories.json`));
  return res.json();
}

async function api(url: URL, env: Env): Promise<Response> {
  const origin = url.origin;
  const p = url.searchParams;
  if (url.pathname === "/api/search") {
    const all = await loadIndex(env, origin);
    const hits = search(all, p.get("q") ?? "", p.get("category") ?? "", p.get("live") === "1", Number(p.get("limit") ?? 10));
    return Response.json({ source: SITE, query: p.get("q") ?? "", results: hits.map((a) => publicEntry(a, origin)) }, { headers: JSON_HEADERS });
  }
  if (url.pathname === "/api/agents") {
    const all = await loadIndex(env, origin);
    return Response.json({ source: SITE, count: all.length, agents: all.map((a) => publicEntry(a, origin)) }, { headers: JSON_HEADERS });
  }
  if (url.pathname === "/api/categories") return Response.json(await categories(env, origin), { headers: JSON_HEADERS });
  if (url.pathname.startsWith("/api/agent/")) {
    const rec = await agentRecord(env, origin, decodeURIComponent(url.pathname.slice("/api/agent/".length)));
    return rec ? Response.json(rec, { headers: JSON_HEADERS }) : Response.json({ error: "not found" }, { status: 404, headers: JSON_HEADERS });
  }
  return Response.json({ error: "not found" }, { status: 404, headers: JSON_HEADERS });
}

// ---- MCP ----

const MCP_TOOLS = [
  {
    name: "search_agents",
    title: "Search agents",
    description: "Find AI agents and MCP servers that can do a task. Returns ranked matches with live status, tool count and connection URL.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "What the agent should do, e.g. 'send email' or 'generate video'" },
        category: { type: "string", description: "Optional category slug from list_categories" },
        live_only: { type: "boolean", description: "Only agents that answered our latest probe" },
        limit: { type: "number", description: "Max results, 1-50 (default 10)" },
      },
      required: ["query"],
    },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "get_agent",
    title: "Get agent details",
    description: "Full record for one agent: description, tools, endpoints, packages, status, uptime and publisher.",
    inputSchema: { type: "object", properties: { id: { type: "string", description: "Registry id (e.g. io.github.user/server) or slug" } }, required: ["id"] },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
  {
    name: "list_categories",
    title: "List categories",
    description: "All categories with descriptions and agent counts.",
    inputSchema: { type: "object", properties: {} },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
];

type Rpc = { jsonrpc: "2.0"; id?: string | number | null; method: string; params?: Record<string, unknown> };

function textResult(data: unknown) {
  return { content: [{ type: "text", text: JSON.stringify(data, null, 1) }], structuredContent: data };
}

async function callTool(name: string, args: Record<string, unknown>, env: Env, origin: string) {
  if (name === "search_agents") {
    const all = await loadIndex(env, origin);
    const hits = search(all, String(args.query ?? ""), String(args.category ?? ""), Boolean(args.live_only), Number(args.limit ?? 10));
    return textResult({ results: hits.map((a) => publicEntry(a, origin)) });
  }
  if (name === "get_agent") {
    const rec = await agentRecord(env, origin, String(args.id ?? ""));
    return rec ? textResult(rec) : { content: [{ type: "text", text: "No agent with that id." }], isError: true };
  }
  if (name === "list_categories") return textResult({ categories: await categories(env, origin) });
  return null;
}

async function handleRpc(msg: Rpc, env: Env, origin: string): Promise<unknown | null> {
  const ok = (result: unknown) => ({ jsonrpc: "2.0", id: msg.id ?? null, result });
  const err = (code: number, message: string) => ({ jsonrpc: "2.0", id: msg.id ?? null, error: { code, message } });
  if (msg.id === undefined) return null; // notification
  switch (msg.method) {
    case "initialize":
      return ok({
        protocolVersion: (msg.params?.protocolVersion as string) || "2025-06-18",
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: "agentsindex", title: SITE, version: "0.1.0" },
        instructions: "Use search_agents to find an agent or MCP server for a task, then get_agent for setup details.",
      });
    case "ping":
      return ok({});
    case "tools/list":
      return ok({ tools: MCP_TOOLS });
    case "tools/call": {
      const res = await callTool(String(msg.params?.name ?? ""), (msg.params?.arguments as Record<string, unknown>) ?? {}, env, origin);
      return res ? ok(res) : err(-32602, "Unknown tool");
    }
    default:
      return err(-32601, "Method not found");
  }
}

async function mcp(request: Request, env: Env, origin: string): Promise<Response> {
  const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "POST, OPTIONS" };
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (request.method !== "POST") return new Response("Method not allowed. POST JSON-RPC to this endpoint.", { status: 405, headers: { ...cors, Allow: "POST" } });
  let body: Rpc | Rpc[];
  try {
    body = await request.json();
  } catch {
    return Response.json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }, { status: 400, headers: cors });
  }
  const batch = Array.isArray(body) ? body : [body];
  const out = (await Promise.all(batch.map((m) => handleRpc(m, env, origin)))).filter((x) => x !== null);
  if (!out.length) return new Response(null, { status: 202, headers: cors });
  return Response.json(Array.isArray(body) ? out : out[0], { headers: cors });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const isApi = url.pathname === "/mcp" || url.pathname.startsWith("/api/");
    if (url.hostname !== CANONICAL_HOST && url.hostname !== "localhost" && !isApi && (request.method === "GET" || request.method === "HEAD")) {
      return Response.redirect(`https://${CANONICAL_HOST}${url.pathname}${url.search}`, 301);
    }
    if (url.pathname === `/${GOOGLE_VERIFICATION}`) {
      return new Response(`google-site-verification: ${GOOGLE_VERIFICATION}`, { headers: { "Content-Type": "text/html; charset=utf-8" } });
    }
    if (url.pathname === "/.well-known/mcp-registry-auth") {
      return new Response(MCP_REGISTRY_AUTH, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
    }
    if (GLAMA_PATHS.includes(url.pathname)) return Response.json(GLAMA_CLAIM);
    if (url.pathname === "/.well-known/mcp.json") return Response.json(MCP_DISCOVERY, { headers: JSON_HEADERS });
    try {
      if (url.pathname === "/mcp") return await mcp(request, env, url.origin);
      if (url.pathname === "/api/submit") return await submitHandler(request, env, url.origin);
      if (url.pathname === "/api/paypal/capture" || url.pathname === "/api/order/confirm") return await captureHandler(request, env);
      if (url.pathname === "/api/dodo/webhook") return await dodoWebhookHandler(request, env);
      if (url.pathname === "/api/creem/webhook") return await creemWebhookHandler(request, env);
      if (url.pathname === "/api/admin/paid") return await paidFeedHandler(request, env);
      if (url.pathname === "/api/review") {
        return await reviewHandler(request, env, async (slug) => (await agentRecord(env, url.origin, slug)) as { slug: string; website?: string } | null);
      }
      if (url.pathname.startsWith("/api/pay/")) {
        let id: string;
        try {
          id = decodeURIComponent(url.pathname.slice("/api/pay/".length));
        } catch {
          return Response.json({ error: "Invalid order id." }, { status: 400 });
        }
        return await payLinkHandler(request, env, id, url.origin);
      }
      if (url.pathname.startsWith("/api/submission/")) {
        const [id, action] = url.pathname.slice("/api/submission/".length).split("/");
        if (action === "upgrade") return await upgradeHandler(request, env, id, url.origin);
        return await statusHandler(env, id);
      }
      if (url.pathname.startsWith("/badge/") && url.pathname.endsWith(".svg")) {
        const slug = decodeURIComponent(url.pathname.slice("/badge/".length, -".svg".length));
        return badgeSvg((await agentRecord(env, url.origin, slug)) as BadgeRecord | null, url.searchParams.get("style") || "status");
      }
      if (url.pathname.startsWith("/api/")) return await api(url, env);
    } catch (e) {
      console.error("handler error", url.pathname, e);
      return Response.json({ error: "internal error" }, { status: 500 });
    }
    return env.ASSETS.fetch(request);
  },
};
