// Creem checkout for paid plans. A checkout is created here; payment is confirmed
// either when the buyer returns to /submit/done/ (we fetch the checkout) or by the
// signed checkout.completed webhook, whichever comes first.
import offers from "../offers.json";

export interface CreemEnv {
  CREEM_MODE?: string; // off | test | live
  CREEM_API_KEY?: string;
  CREEM_WEBHOOK_SECRET?: string;
}

type PaidPlan = "fast_track" | "sponsor";

export interface CreemOrder {
  id: string;
  plan: string;
  email: string;
  price_usd: number;
}

function base(mode: string): string {
  return mode === "live" ? "https://api.creem.io" : "https://test-api.creem.io";
}

function productId(env: CreemEnv, plan: string): string {
  const ids = (offers as Record<string, { creem?: Record<string, string> }>)[plan]?.creem;
  return ids?.[env.CREEM_MODE || ""] || "";
}

export function creemReady(env: CreemEnv, plan: string): boolean {
  return (env.CREEM_MODE === "live" || env.CREEM_MODE === "test") && !!env.CREEM_API_KEY && !!productId(env, plan);
}

async function creem(env: CreemEnv, path: string, body?: unknown): Promise<{ status: number; data: any }> {
  const res = await fetch(`${base(env.CREEM_MODE!)}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: { "x-api-key": env.CREEM_API_KEY!, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: res.status, data: await res.json().catch(() => ({})) };
}

/** Returns the hosted checkout URL and the checkout id to store on the order. */
export async function createCheckout(env: CreemEnv, o: CreemOrder, origin: string): Promise<{ url: string; checkoutId: string }> {
  const { status, data } = await creem(env, "/v1/checkouts", {
    product_id: productId(env, o.plan),
    request_id: o.id,
    customer: { email: o.email },
    success_url: `${origin}/submit/done/?id=${o.id}`,
    metadata: { submission: o.id, plan: o.plan },
  });
  if (status >= 300 || !data.checkout_url) throw new Error(`creem checkout ${status} ${JSON.stringify(data).slice(0, 300)}`);
  return { url: data.checkout_url, checkoutId: data.id };
}

/** The Creem order id when a checkout is completed and paid for exactly this order, else null. */
export function paidOrderId(env: CreemEnv, checkout: any, o: CreemOrder): string | null {
  const order = checkout?.order;
  if (checkout?.status !== "completed" || !order || order.status !== "paid") return null;
  if (checkout.request_id !== o.id) return null;
  const product = typeof checkout.product === "string" ? checkout.product : checkout.product?.id;
  if ((order.product || product) !== productId(env, o.plan as PaidPlan)) return null;
  if (order.currency !== "USD" || Number(order.sub_total ?? order.amount) !== o.price_usd * 100) return null;
  return order.id;
}

export async function fetchCheckout(env: CreemEnv, checkoutId: string): Promise<any> {
  const { status, data } = await creem(env, `/v1/checkouts?checkout_id=${encodeURIComponent(checkoutId)}`);
  if (status >= 300) throw new Error(`creem get checkout ${status}`);
  return data;
}

async function hmacHex(secret: string, payload: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(payload));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Parses a webhook body after checking its creem-signature header; null when the signature is wrong. */
export async function verifiedEvent(env: CreemEnv, request: Request): Promise<any | null> {
  if (!env.CREEM_WEBHOOK_SECRET) return null;
  const raw = await request.text();
  const expected = await hmacHex(env.CREEM_WEBHOOK_SECRET, raw);
  const got = request.headers.get("creem-signature") || "";
  if (got.length !== expected.length) return null;
  let diff = 0;
  for (let i = 0; i < got.length; i++) diff |= got.charCodeAt(i) ^ expected.charCodeAt(i);
  if (diff) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}
