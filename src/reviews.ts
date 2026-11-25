// User reviews. Reviewers sign in with Google (Google Identity Services hands the page an ID token,
// verified here against Google's keys); one review per Google account per agent, stored as
// `rev:<slug>:<google sub>` with status "pending" until the owner approves it (scripts/reviews.py).
// Approved reviews are built into the static pages from reviews.json. We keep the reviewer's
// display name and email domain (to catch publishers reviewing themselves), never the address.

import { rateLimited } from "./orders";

export interface ReviewsEnv {
  SUBS: KVNamespace;
  INVITE_SECRET?: string; // secret: signs publisher invite links (scripts/reviews.py invite <slug>)
}

// Resolves an id or slug; reviews are always keyed by the record's own slug.
export type AgentLookup = (idOrSlug: string) => Promise<{ slug: string; website?: string } | null>;

// "Agents Index" OAuth client in Google Cloud project ancient-ensign-515811-i5 (thcbnu account).
export const GOOGLE_CLIENT_ID = "850186126676-4bb1nru8tp8reggeet9nfa6kv0ahpf2t.apps.googleusercontent.com";
const GOOGLE_ISSUERS = ["accounts.google.com", "https://accounts.google.com"];
const GOOGLE_CERTS = "https://www.googleapis.com/oauth2/v3/certs";
const PER_ACCOUNT_PER_DAY = 5;
const FREE_MAIL = new Set(["gmail.com", "googlemail.com"]);

interface Review {
  agent: string;
  sub: string;
  name: string;
  email_domain: string;
  rating: number;
  title: string;
  body: string;
  use_case: string;
  incentive: boolean;
  invited: boolean;
  created: string;
  status: "pending";
}

interface GoogleClaims {
  sub: string;
  aud: string;
  iss: string;
  exp: number;
  email?: string;
  email_verified?: boolean;
  name?: string;
  given_name?: string;
  family_name?: string;
}

let keyCache: { at: number; keys: (JsonWebKey & { kid: string })[] } | null = null;

async function googleKeys(fresh = false): Promise<(JsonWebKey & { kid: string })[]> {
  if (!fresh && keyCache && Date.now() - keyCache.at < 3600_000) return keyCache.keys;
  const res = await fetch(GOOGLE_CERTS);
  if (!res.ok) throw new Error(`google certs ${res.status}`);
  const { keys } = (await res.json()) as { keys: (JsonWebKey & { kid: string })[] };
  keyCache = { at: Date.now(), keys };
  return keys;
}

const b64url = (s: string) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

/** Returns the token's claims if Google signed it for our client and it has not expired; otherwise null. */
export async function verifyGoogleToken(token: string): Promise<GoogleClaims | null> {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  let header: { kid?: string; alg?: string }, claims: GoogleClaims, signature: Uint8Array;
  try {
    header = JSON.parse(new TextDecoder().decode(b64url(parts[0])));
    claims = JSON.parse(new TextDecoder().decode(b64url(parts[1])));
    signature = b64url(parts[2]);
  } catch {
    return null;
  }
  if (header.alg !== "RS256") return null;
  // Google rotates keys; an unknown kid gets one refetch before we give up.
  const jwk = (await googleKeys()).find((k) => k.kid === header.kid) || (await googleKeys(true)).find((k) => k.kid === header.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const signed = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
  if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, signature, signed))) return null;
  if (claims.aud !== GOOGLE_CLIENT_ID || !GOOGLE_ISSUERS.includes(claims.iss) || claims.exp * 1000 < Date.now()) return null;
  return claims;
}

async function hmacHex(secret: string, text: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(text)));
  return [...mac].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Invite code a publisher puts in links to /review/; same formula as scripts/reviews.py. */
export async function inviteCode(env: ReviewsEnv, slug: string): Promise<string | null> {
  return env.INVITE_SECRET ? (await hmacHex(env.INVITE_SECRET.trim(), `invite:${slug}`)).slice(0, 16) : null;
}

function displayName(c: GoogleClaims): string {
  const first = (c.given_name || c.name || "").trim().split(/\s+/)[0] || "Google user";
  const last = (c.family_name || "").trim();
  return (last ? `${first} ${last[0]}.` : first).slice(0, 40);
}

const hostOf = (u?: string) => {
  try {
    return u ? new URL(u).hostname.toLowerCase().replace(/^www\./, "") : "";
  } catch {
    return "";
  }
};

/** True when the reviewer's email is at the publisher's own domain or a subdomain of it, either way round. */
function isPublisher(emailDomain: string, agent: { website?: string }): boolean {
  if (!emailDomain || FREE_MAIL.has(emailDomain)) return false;
  const host = hostOf(agent.website);
  return !!host && (host === emailDomain || host.endsWith(`.${emailDomain}`) || emailDomain.endsWith(`.${host}`));
}

const clean = (v: unknown, max: number) => String(v ?? "").replace(/\s+/g, " ").trim().slice(0, max);
const fail = (error: string, status = 400) => Response.json({ error }, { status });

export async function reviewHandler(request: Request, env: ReviewsEnv, lookup: AgentLookup): Promise<Response> {
  if (request.method !== "POST") return fail("POST only.", 405);
  const f = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  if (!f) return fail("Invalid request.");
  const claims = await verifyGoogleToken(String(f.credential || ""));
  if (!claims) return fail("Your Google sign-in expired. Sign in again and resubmit.", 401);
  if (!claims.email_verified) return fail("Your Google account email is not verified.", 403);
  const agent = await lookup(clean(f.agent, 140));
  if (!agent) return fail("We could not find that agent.", 404);
  const slug = agent.slug;
  const rating = Number(f.rating);
  if (!Number.isInteger(rating) || rating < 1 || rating > 5) return fail("Pick a rating from 1 to 5 stars.");
  const body = String(f.body ?? "").trim().slice(0, 3000);
  if (body.length < 40) return fail("Tell other users a little more (at least 40 characters).");
  if (f.affiliated !== "no") return fail("Publishers, their staff and competitors cannot review this agent. Publishers can reply to reviews once they claim the listing.", 403);
  if (f.incentive !== "yes" && f.incentive !== "no") return fail("Tell us whether you received anything for this review.");
  const emailDomain = (claims.email || "").split("@")[1]?.toLowerCase() || "";
  if (isPublisher(emailDomain, agent)) return fail("This Google account is at the publisher's domain, so it cannot review this agent.", 403);

  const key = `rev:${slug}:${claims.sub}`;
  const prev = (await env.SUBS.get(key, "json")) as { status?: string } | null;
  if (prev?.status === "rejected") return fail("We did not publish your earlier review of this agent. Email us if you think that was a mistake.", 403);
  if (await rateLimited(env as Parameters<typeof rateLimited>[0], request)) return fail("Too many attempts from this address. Try again in an hour.", 429);
  const day = new Date().toISOString().slice(0, 10);
  const rl = `rlr:${claims.sub}:${day}`;
  const n = Number((await env.SUBS.get(rl)) || 0);
  if (n >= PER_ACCOUNT_PER_DAY) return fail("You have sent several reviews today. Please try again tomorrow.", 429);
  await env.SUBS.put(rl, String(n + 1), { expirationTtl: 86400 });

  const expected = await inviteCode(env, slug);
  const review: Review = {
    agent: slug,
    sub: claims.sub,
    name: displayName(claims),
    email_domain: emailDomain,
    rating,
    title: clean(f.title, 100),
    body,
    use_case: clean(f.use_case, 200),
    incentive: f.incentive === "yes",
    invited: !!expected && clean(f.invite, 40) === expected,
    created: new Date().toISOString(),
    status: "pending",
  };
  await env.SUBS.put(key, JSON.stringify(review));
  return Response.json({ ok: true, status: "pending", name: review.name });
}
