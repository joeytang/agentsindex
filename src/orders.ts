// Submissions and paid orders. Every submission is a KV record `sub:<id>`;
// paid plans go through the first configured provider: Dodo Payments, Creem, then
// PayPal Orders v2 (create here, confirm when the buyer returns to /submit/done/).
// Prices come from offers.json, never from the client.
import offers from "../offers.json";
import { createCheckout, creemReady, fetchCheckout, paidOrderId, verifiedEvent, type CreemEnv } from "./creem";
import * as dodo from "./dodo";

export interface OrdersEnv extends CreemEnv, dodo.DodoEnv {
  SUBS: KVNamespace;
  PAYPAL_MODE?: string; // off | sandbox | live
  PAYPAL_CLIENT_ID?: string;
  PAYPAL_CLIENT_SECRET?: string;
  PAID_FEED_TOKEN?: string; // secret: the owner's payment watcher reads /api/admin/paid with it
}

type Plan = "free" | "fast_track" | "sponsor";

interface Submission {
  id: string;
  plan: Plan;
  status: "pending" | "awaiting_payment" | "paid" | "payment_unavailable";
  created: string;
  email: string;
  fields: Record<string, string>;
  price_usd: number;
  provider?: "dodo" | "creem" | "paypal";
  dodo_mode?: string;
  paypal_mode?: string;
  creem_mode?: string;
  checkout_id?: string;
  order_id?: string;
  capture_id?: string;
  paid_at?: string;
  review?: "approved" | "declined" | "merged" | "listed"; // set by scripts/submissions.py
  listed_slug?: string; // review "listed": the existing page this request was folded into
  upgrade_of?: string; // the free submission this fast-track order upgrades
  manual?: boolean; // made by scripts/submissions.py adorder for an ad sold by email; paid through /api/pay/<id>
}

const PLANS: Plan[] = ["free", "fast_track", "sponsor"];
const PAID: Record<Exclude<Plan, "free">, { usd: number; name: string }> = {
  fast_track: offers.fast_track,
  sponsor: offers.sponsor,
};
const LIMITS: Record<string, number> = {
  name: 80, url: 300, mcp_url: 300, a2a_url: 300, repo: 300, description: 500, category: 40, email: 200, agent: 300,
};
const RATE_PER_HOUR = 6;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const err = (message: string, status = 400) => Response.json({ error: message }, { status });

function clean(raw: Record<string, unknown>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, max] of Object.entries(LIMITS)) {
    const v = typeof raw[k] === "string" ? (raw[k] as string).trim() : "";
    if (v) out[k] = v.slice(0, max);
  }
  return out;
}

function isHttpUrl(s: string | undefined): boolean {
  if (!s) return false;
  try {
    const u = new URL(s);
    return u.protocol === "https:" || u.protocol === "http:";
  } catch {
    return false;
  }
}

function validate(plan: Plan, f: Record<string, string>): string | null {
  if (!f.email || !EMAIL_RE.test(f.email)) return "A valid email is required.";
  if (plan === "sponsor") return f.agent ? null : "Tell us which agent to sponsor.";
  if (!f.name) return "Agent name is required.";
  if (!isHttpUrl(f.url)) return "Website or docs URL must start with https://";
  if (!f.description || f.description.length < 20) return "Describe what the agent does (at least 20 characters).";
  for (const k of ["mcp_url", "a2a_url", "repo"]) if (f[k] && !isHttpUrl(f[k])) return `${k} must be a URL.`;
  return null;
}

export async function rateLimited(env: OrdersEnv, request: Request): Promise<boolean> {
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const key = `rl:${ip}:${new Date().toISOString().slice(0, 13)}`;
  const n = Number((await env.SUBS.get(key)) || 0);
  if (n >= RATE_PER_HOUR) return true;
  await env.SUBS.put(key, String(n + 1), { expirationTtl: 3600 });
  return false;
}

function newId(): string {
  const rand = crypto.getRandomValues(new Uint8Array(5));
  return `s${Date.now().toString(36)}${[...rand].map((b) => b.toString(36).padStart(2, "0")).join("").slice(0, 6)}`;
}

const save = (env: OrdersEnv, s: Submission) => env.SUBS.put(`sub:${s.id}`, JSON.stringify(s));

async function load(env: OrdersEnv, id: string): Promise<Submission | null> {
  if (!/^s[a-z0-9]{6,20}$/.test(id)) return null;
  return env.SUBS.get<Submission>(`sub:${id}`, "json");
}

// ---------- PayPal ----------

function paypalBase(mode: string): string {
  return mode === "live" ? "https://api-m.paypal.com" : "https://api-m.sandbox.paypal.com";
}

function paypalReady(env: OrdersEnv): boolean {
  return (env.PAYPAL_MODE === "live" || env.PAYPAL_MODE === "sandbox") && !!env.PAYPAL_CLIENT_ID && !!env.PAYPAL_CLIENT_SECRET;
}

async function paypalToken(env: OrdersEnv): Promise<string> {
  const res = await fetch(`${paypalBase(env.PAYPAL_MODE!)}/v1/oauth2/token`, {
    method: "POST",
    headers: { Authorization: `Basic ${btoa(`${env.PAYPAL_CLIENT_ID}:${env.PAYPAL_CLIENT_SECRET}`)}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: "grant_type=client_credentials",
  });
  if (!res.ok) throw new Error(`paypal token ${res.status}`);
  return ((await res.json()) as { access_token: string }).access_token;
}

async function paypal(env: OrdersEnv, path: string, body: unknown, requestId: string): Promise<{ status: number; data: any }> {
  const token = await paypalToken(env);
  const res = await fetch(`${paypalBase(env.PAYPAL_MODE!)}${path}`, {
    method: body === null ? "GET" : "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", "PayPal-Request-Id": requestId },
    body: body === null ? undefined : JSON.stringify(body),
  });
  return { status: res.status, data: await res.json().catch(() => ({})) };
}

async function createOrder(env: OrdersEnv, s: Submission, origin: string): Promise<string> {
  const offer = PAID[s.plan as Exclude<Plan, "free">];
  const done = `${origin}/submit/done/?id=${s.id}`;
  const { status, data } = await paypal(env, "/v2/checkout/orders", {
    intent: "CAPTURE",
    purchase_units: [{
      reference_id: s.id,
      custom_id: s.id,
      description: `Agents Index ${offer.name}`.slice(0, 127),
      amount: { currency_code: "USD", value: offer.usd.toFixed(2) },
    }],
    payment_source: { paypal: { experience_context: {
      brand_name: "Agents Index", user_action: "PAY_NOW", shipping_preference: "NO_SHIPPING",
      return_url: done, cancel_url: `${done}&cancel=1`,
    } } },
  }, `create-${s.id}`);
  if (status >= 300) throw new Error(`paypal create ${status} ${JSON.stringify(data).slice(0, 300)}`);
  const link = (data.links || []).find((l: { rel: string }) => l.rel === "payer-action" || l.rel === "approve");
  if (!link) throw new Error("paypal create: no approve link");
  s.order_id = data.id;
  return link.href;
}

function captureOk(data: any, s: Submission): string | null {
  const unit = data.purchase_units?.[0];
  const cap = unit?.payments?.captures?.[0];
  if (data.status !== "COMPLETED" || !cap || cap.status !== "COMPLETED") return null;
  if (cap.amount?.currency_code !== "USD" || Number(cap.amount?.value) !== s.price_usd) return null;
  if ((unit.custom_id || cap.custom_id) !== s.id && unit.reference_id !== s.id) return null;
  return cap.id;
}

// ---------- handlers ----------

export async function submitHandler(request: Request, env: OrdersEnv, origin: string): Promise<Response> {
  if (request.method !== "POST") return err("POST only", 405);
  let raw: Record<string, unknown>;
  try {
    raw = (await request.json()) as Record<string, unknown>;
  } catch {
    return err("Send JSON.");
  }
  if (raw.website2) return Response.json({ ok: true }); // honeypot
  const plan = (PLANS.includes(raw.plan as Plan) ? raw.plan : "free") as Plan;
  const fields = clean(raw);
  const problem = validate(plan, fields);
  if (problem) return err(problem);
  if (await rateLimited(env, request)) return err("Too many submissions from this address. Try again in an hour.", 429);
  const s: Submission = {
    id: newId(), plan, status: plan === "free" ? "pending" : "awaiting_payment", created: new Date().toISOString(),
    email: fields.email, fields, price_usd: plan === "free" ? 0 : PAID[plan].usd,
  };
  if (plan === "free") {
    await save(env, s);
    return Response.json({ id: s.id, status: s.status });
  }
  const approve = (await dodoCheckout(env, s, origin)) || (await creemCheckout(env, s, origin)) || (await paypalCheckout(env, s, origin));
  if (!approve) {
    // Neither provider can take the payment (not configured, or e.g. PAYEE_ACCOUNT_RESTRICTED): follow up by email.
    const pending: Submission = { ...s, status: "payment_unavailable" };
    await save(env, pending);
    return Response.json({ id: pending.id, status: pending.status });
  }
  await save(env, s);
  return Response.json({ id: s.id, status: s.status, approve_url: approve });
}

// Each returns the checkout URL after recording the provider on `s`, or "" when that provider cannot take it.
async function dodoCheckout(env: OrdersEnv, s: Submission, origin: string): Promise<string> {
  if (!dodo.dodoReady(env, s.plan)) return "";
  try {
    const { url, checkoutId } = await dodo.createCheckout(env, s, origin);
    Object.assign(s, { provider: "dodo", dodo_mode: env.DODO_MODE, checkout_id: checkoutId });
    return url;
  } catch (e) {
    console.error("dodo checkout failed", s.id, String(e).slice(0, 300));
    return "";
  }
}

async function creemCheckout(env: OrdersEnv, s: Submission, origin: string): Promise<string> {
  if (!creemReady(env, s.plan)) return "";
  try {
    const { url, checkoutId } = await createCheckout(env, s, origin);
    Object.assign(s, { provider: "creem", creem_mode: env.CREEM_MODE, checkout_id: checkoutId });
    return url;
  } catch (e) {
    console.error("creem checkout failed", s.id, String(e).slice(0, 300));
    return "";
  }
}

async function paypalCheckout(env: OrdersEnv, s: Submission, origin: string): Promise<string> {
  if (!paypalReady(env)) return "";
  try {
    const url = await createOrder(env, s, origin);
    Object.assign(s, { provider: "paypal", paypal_mode: env.PAYPAL_MODE });
    return url;
  } catch (e) {
    console.error("paypal create failed", s.id, String(e).slice(0, 300));
    return "";
  }
}

const escHtml = (v: string) => v.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

function payConfirmHtml(s: Submission): string {
  const name = escHtml(s.fields.agent || "Sponsored placement");
  const site = s.fields.url ? `<p><strong>Site:</strong> <a href="${escHtml(s.fields.url)}" rel="nofollow noopener">${escHtml(s.fields.url)}</a></p>` : "";
  const cat = s.fields.category ? `<p><strong>Category:</strong> ${escHtml(s.fields.category)}</p>` : "";
  const term = escHtml(offers.sponsor.term);
  const id = escHtml(s.id);
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Pay for Sponsored Placement | Agents Index</title><link rel="stylesheet" href="/style.css"></head><body><main class="wrap"><h1>Confirm sponsored placement</h1><p><strong>Order:</strong> ${id}</p><p><strong>Listing:</strong> ${name}</p>${site}${cat}<p><strong>Plan:</strong> Sponsored placement — $${s.price_usd} one-time (${term}, does not renew).</p><p class="muted">Payments are processed by PayPal; clicking the button below opens a PayPal checkout session.</p><form method="POST" action="/api/pay/${id}"><button class="btn" type="submit">Continue to PayPal ($${s.price_usd})</button></form></main></body></html>`;
}

/** GET /api/pay/<id>: shows a lightweight confirmation page without side effects.
 *  POST /api/pay/<id>: opens a fresh PayPal order and redirects, so link scanners never overwrite order_id. */
export async function payLinkHandler(request: Request, env: OrdersEnv, id: string, origin: string): Promise<Response> {
  if (request.method !== "GET" && request.method !== "HEAD" && request.method !== "POST") return err("Method not allowed.", 405);
  const s = await load(env, id);
  if (!s || !s.manual || s.plan === "free") return err("Unknown order.", 404);
  if (s.status === "paid") return Response.redirect(`${origin}/submit/done/?id=${s.id}`, 303);
  if (s.status !== "awaiting_payment" || s.review === "declined") return err("This order is closed. Reply to our email if you still want it.", 409);
  if (request.method === "GET" || request.method === "HEAD") {
    return new Response(request.method === "HEAD" ? null : payConfirmHtml(s), {
      headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
  const url = await paypalCheckout(env, s, origin);
  if (!url) return err("Payment is unavailable right now. Reply to our email and we will send another way to pay.", 503);
  await save(env, s);
  return Response.redirect(url, 303);
}

const PAID_INDEX_TTL_S = 180 * 24 * 3600;

async function markPaid(env: OrdersEnv, s: Submission, ref: string): Promise<Submission> {
  const paid: Submission = { ...s, status: "paid", capture_id: ref, paid_at: new Date().toISOString() };
  await save(env, paid);
  // One index key per payment, so the owner's watcher can list payments without scanning every submission.
  const meta = { id: paid.id, plan: paid.plan, usd: paid.price_usd, provider: paid.provider || "", name: (paid.fields.name || paid.fields.agent || "").slice(0, 80) };
  await env.SUBS.put(`paid:${paid.paid_at}:${paid.id}`, "1", { metadata: meta, expirationTtl: PAID_INDEX_TTL_S });
  return paid;
}

/** GET /api/admin/paid: payments recorded by markPaid, newest last. Bearer PAID_FEED_TOKEN; no emails. */
export async function paidFeedHandler(request: Request, env: OrdersEnv): Promise<Response> {
  const token = env.PAID_FEED_TOKEN || "";
  const got = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!token || got.length !== token.length) return err("Not found", 404);
  let diff = 0;
  for (let i = 0; i < token.length; i++) diff |= token.charCodeAt(i) ^ got.charCodeAt(i);
  if (diff) return err("Not found", 404);
  const keys: { name: string; metadata?: unknown }[] = [];
  let cursor: string | undefined;
  do {
    const page = await env.SUBS.list({ prefix: "paid:", cursor });
    keys.push(...page.keys);
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  return Response.json({ payments: keys.map((k) => ({ key: k.name, paid_at: k.name.split(":").slice(1, -1).join(":"), ...(k.metadata as object) })) });
}

async function confirmCreem(env: OrdersEnv, s: Submission): Promise<Response> {
  if (!s.checkout_id || s.creem_mode !== env.CREEM_MODE || !env.CREEM_API_KEY) return err("This order cannot be confirmed here.", 409);
  const checkout = await fetchCheckout(env, s.checkout_id);
  const ref = paidOrderId(env, checkout, s);
  if (!ref) return Response.json({ id: s.id, plan: s.plan, status: s.status, detail: checkout?.status || "not completed" }, { status: 402 });
  const paid = await markPaid(env, s, ref);
  return Response.json({ id: paid.id, plan: paid.plan, status: paid.status });
}

async function confirmDodo(env: OrdersEnv, s: Submission): Promise<Response> {
  if (!s.checkout_id || s.dodo_mode !== env.DODO_MODE || !env.DODO_API_KEY) return err("This order cannot be confirmed here.", 409);
  const payment = await dodo.fetchSessionPayment(env, s.checkout_id);
  const ref = dodo.paidPaymentId(env, payment, s);
  if (!ref) return Response.json({ id: s.id, plan: s.plan, status: s.status, detail: payment?.status || "not completed" }, { status: 402 });
  const paid = await markPaid(env, s, ref);
  return Response.json({ id: paid.id, plan: paid.plan, status: paid.status });
}

/** Dodo payment.succeeded webhook. Always 200 for a valid signature so Dodo stops retrying. */
export async function dodoWebhookHandler(request: Request, env: OrdersEnv): Promise<Response> {
  if (request.method !== "POST") return err("POST only", 405);
  const event = await dodo.verifiedEvent(env, request);
  if (!event) return err("Bad signature.", 401);
  if (event.type !== "payment.succeeded") return Response.json({ ok: true });
  const payment = event.data;
  const s = await load(env, String(payment?.metadata?.submission || ""));
  if (!s || s.status === "paid" || s.provider !== "dodo" || s.dodo_mode !== env.DODO_MODE) return Response.json({ ok: true });
  const ref = dodo.paidPaymentId(env, payment, s);
  if (ref) await markPaid(env, s, ref);
  else console.error("dodo webhook: payment does not match order", s.id, String(payment?.status));
  return Response.json({ ok: true });
}

/** Creem checkout.completed webhook. Always 200 for a valid signature so Creem stops retrying. */
export async function creemWebhookHandler(request: Request, env: OrdersEnv): Promise<Response> {
  if (request.method !== "POST") return err("POST only", 405);
  const event = await verifiedEvent(env, request);
  if (!event) return err("Bad signature.", 401);
  if (event.eventType !== "checkout.completed") return Response.json({ ok: true });
  const checkout = event.object;
  const s = await load(env, String(checkout?.request_id || ""));
  if (!s || s.status === "paid" || s.provider !== "creem") return Response.json({ ok: true });
  const ref = paidOrderId(env, checkout, s);
  if (ref) await markPaid(env, s, ref);
  else console.error("creem webhook: checkout does not match order", s.id, String(checkout?.status));
  return Response.json({ ok: true });
}

export async function captureHandler(request: Request, env: OrdersEnv): Promise<Response> {
  if (request.method !== "POST") return err("POST only", 405);
  const { id } = ((await request.json().catch(() => ({}))) || {}) as { id?: string };
  const s = await load(env, id || "");
  if (!s) return err("Unknown order.", 404);
  if (s.status === "paid") return Response.json({ id: s.id, plan: s.plan, status: s.status });
  if (s.provider === "dodo") return confirmDodo(env, s);
  if (s.provider === "creem") return confirmCreem(env, s);
  if (!s.order_id || !paypalReady(env) || s.paypal_mode !== env.PAYPAL_MODE) return err("This order cannot be confirmed here.", 409);
  let { status, data } = await paypal(env, `/v2/checkout/orders/${s.order_id}/capture`, {}, `capture-${s.id}`);
  if (status === 422) ({ status, data } = await paypal(env, `/v2/checkout/orders/${s.order_id}`, null, `get-${s.id}`));
  const captureId = status < 300 ? captureOk(data, s) : null;
  if (!captureId) {
    console.error("capture not completed", s.id, status, JSON.stringify(data).slice(0, 300));
    return Response.json({ id: s.id, plan: s.plan, status: s.status, detail: data?.details?.[0]?.issue || data?.status || "not completed" }, { status: 402 });
  }
  const paid = await markPaid(env, s, captureId);
  return Response.json({ id: paid.id, plan: paid.plan, status: paid.status });
}

export async function statusHandler(env: OrdersEnv, id: string): Promise<Response> {
  const s = await load(env, id);
  if (!s) return err("Unknown order.", 404);
  return Response.json({ id: s.id, plan: s.plan, status: s.status, created: s.created, review: s.review || "open", name: s.fields.name || "", ...(s.listed_slug ? { listed_slug: s.listed_slug } : {}) });
}

// Fast-track an open free submission: a new fast_track order carrying the same fields, paid through the usual checkout.
export async function upgradeHandler(request: Request, env: OrdersEnv, id: string, origin: string): Promise<Response> {
  if (request.method !== "POST") return err("POST only", 405);
  const free = await load(env, id);
  if (!free) return err("Unknown submission.", 404);
  // Approved free listings wait up to a month to go live (build.py SUBMISSION_HOLD_DAYS), so they can still be fast-tracked.
  if (free.plan !== "free" || (free.review && free.review !== "approved")) {
    return err("Only a free submission that is queued or approved and waiting to go live can be fast-tracked.", 409);
  }
  if (await rateLimited(env, request)) return err("Too many attempts from this address. Try again in an hour.", 429);
  const s: Submission = {
    id: newId(), plan: "fast_track", status: "awaiting_payment", created: new Date().toISOString(),
    email: free.email, fields: free.fields, price_usd: PAID.fast_track.usd, upgrade_of: free.id,
  };
  const approve = (await dodoCheckout(env, s, origin)) || (await creemCheckout(env, s, origin)) || (await paypalCheckout(env, s, origin));
  if (!approve) return err("Online payment is not open yet. Your free submission stays in the queue.", 503);
  await save(env, s);
  return Response.json({ id: s.id, status: s.status, approve_url: approve });
}
