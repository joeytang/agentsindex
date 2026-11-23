// Dodo Payments checkout for paid plans. A checkout session is created here; payment is
// confirmed either when the buyer returns to /submit/done/ (we fetch the session, then the
// payment) or by the signed payment.succeeded webhook, whichever comes first.
import offers from "../offers.json";

export interface DodoEnv {
  DODO_MODE?: string; // off | test | live
  DODO_API_KEY?: string;
  DODO_WEBHOOK_SECRET?: string;
}

export interface DodoOrder {
  id: string;
  plan: string;
  email: string;
  checkout_id?: string;
}

const WEBHOOK_TOLERANCE_S = 5 * 60;

function base(mode: string): string {
  return mode === "live" ? "https://live.dodopayments.com" : "https://test.dodopayments.com";
}

function productId(env: DodoEnv, plan: string): string {
  const ids = (offers as Record<string, { dodo?: Record<string, string> }>)[plan]?.dodo;
  return ids?.[env.DODO_MODE || ""] || "";
}

export function dodoReady(env: DodoEnv, plan: string): boolean {
  return (env.DODO_MODE === "live" || env.DODO_MODE === "test") && !!env.DODO_API_KEY && !!productId(env, plan);
}

async function dodo(env: DodoEnv, path: string, body?: unknown): Promise<{ status: number; data: any }> {
  const res = await fetch(`${base(env.DODO_MODE!)}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: { Authorization: `Bearer ${env.DODO_API_KEY}`, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: res.status, data: await res.json().catch(() => ({})) };
}

/** Returns the hosted checkout URL and the session id to store on the order. */
export async function createCheckout(env: DodoEnv, o: DodoOrder, origin: string): Promise<{ url: string; checkoutId: string }> {
  const { status, data } = await dodo(env, "/checkouts", {
    product_cart: [{ product_id: productId(env, o.plan), quantity: 1 }],
    customer: { email: o.email },
    return_url: `${origin}/submit/done/?id=${o.id}`,
    metadata: { submission: o.id, plan: o.plan },
  });
  if (status >= 300 || !data.checkout_url) throw new Error(`dodo checkout ${status} ${JSON.stringify(data).slice(0, 300)}`);
  return { url: data.checkout_url, checkoutId: data.session_id };
}

/** The payment id when `payment` succeeded for exactly this order and plan, else null. */
export function paidPaymentId(env: DodoEnv, payment: any, o: DodoOrder): string | null {
  if (payment?.status !== "succeeded" || !payment.payment_id) return null;
  if (payment.metadata?.submission !== o.id) return null;
  if (o.checkout_id && payment.checkout_session_id && payment.checkout_session_id !== o.checkout_id) return null;
  const cart: any[] = Array.isArray(payment.product_cart) ? payment.product_cart : [];
  if (!cart.some((item) => item?.product_id === productId(env, o.plan))) return null;
  return payment.payment_id;
}

/** The payment behind a checkout session, or null while the buyer has not paid. */
export async function fetchSessionPayment(env: DodoEnv, checkoutId: string): Promise<any | null> {
  const session = await dodo(env, `/checkouts/${encodeURIComponent(checkoutId)}`);
  if (session.status >= 300) throw new Error(`dodo get checkout ${session.status}`);
  const paymentId = session.data?.payment_id;
  if (!paymentId) return null;
  const payment = await dodo(env, `/payments/${encodeURIComponent(paymentId)}`);
  if (payment.status >= 300) throw new Error(`dodo get payment ${payment.status}`);
  return payment.data;
}

function b64(bytes: ArrayBuffer | Uint8Array): string {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)));
}

function constantTimeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

/** Standard Webhooks signature: base64 HMAC-SHA256 of `${id}.${timestamp}.${body}`, key = base64 secret after `whsec_`. */
export async function signWebhook(secret: string, id: string, timestamp: string, body: string): Promise<string> {
  const raw = Uint8Array.from(atob(secret.replace(/^whsec_/, "")), (c) => c.charCodeAt(0));
  const key = await crypto.subtle.importKey("raw", raw, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(`${id}.${timestamp}.${body}`)));
}

/** Parses a webhook body after checking its signature and age; null when either is wrong. */
export async function verifiedEvent(env: DodoEnv, request: Request, nowS = Math.floor(Date.now() / 1000)): Promise<any | null> {
  if (!env.DODO_WEBHOOK_SECRET) return null;
  const id = request.headers.get("webhook-id") || "";
  const ts = request.headers.get("webhook-timestamp") || "";
  const sigs = (request.headers.get("webhook-signature") || "").split(" ");
  if (!id || !/^\d+$/.test(ts) || Math.abs(nowS - Number(ts)) > WEBHOOK_TOLERANCE_S) return null;
  const raw = await request.text();
  const expected = await signWebhook(env.DODO_WEBHOOK_SECRET, id, ts, raw);
  if (!sigs.some((s) => s.startsWith("v1,") && constantTimeEqual(s.slice(3), expected))) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}
