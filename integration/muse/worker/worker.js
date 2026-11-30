import contract from "./openapi.json";
import { isObject, validSubmission } from "./inputs.js";

const QUEUE_TTL = 4 * 60 * 60;
const RESULT_TTL = 15 * 60;
const DEDUPE_TTL = 24 * 60 * 60;
const LEASE_TTL = 120;
const MAX_ATTEMPTS = 4;
const MAX_ACTIVE = 100;
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const encoder = new TextEncoder();
const BASE_HEADERS = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };

class ApiError extends Error {
  constructor(status, code, headers = {}) {
    super(code);
    this.status = status;
    this.headers = headers;
  }
}

function json(value, status = 200, headers = {}) {
  return Response.json(value, { status, headers: { ...BASE_HEADERS, ...headers } });
}

function empty() {
  return new Response(null, { status: 204, headers: BASE_HEADERS });
}

async function digest(value) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value)));
  return [...hash].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

function equalDigest(left, right) {
  let difference = 0;
  for (let index = 0; index < 64; index++) difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  return difference === 0;
}

async function authorize(request, env, principal, now) {
  const muse = env.MUSE_TOKEN_SHA256;
  const poller = env.POLLER_TOKEN_SHA256;
  if (![muse, poller].every((value) => typeof value === "string" && /^[a-f0-9]{64}$/.test(value)) ||
      equalDigest(muse, poller)) throw new ApiError(503, "relay_unavailable");
  const match = /^Bearer ([A-Za-z0-9_-]{43,128})$/i.exec(request.headers.get("Authorization") || "");
  if (!match || !equalDigest(await digest(match[1]), principal === "muse" ? muse : poller)) {
    throw new ApiError(401, "unauthorized", { "WWW-Authenticate": "Bearer" });
  }

  const minute = Math.floor(now / 60);
  const limit = principal === "muse" ? 40 : 20;
  const allowed = await env.QUEUE.prepare(`
    INSERT INTO rate_windows (principal, minute, hits) VALUES (?, ?, 1)
    ON CONFLICT (principal, minute) DO UPDATE SET hits = hits + 1 WHERE hits < ?
    RETURNING hits`).bind(principal, minute, limit).first();
  if (!allowed) throw new ApiError(429, "rate_limited", { "Retry-After": String(60 - now % 60) });
}

async function readJSON(request, limit) {
  if (!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type") || "")) {
    throw new ApiError(415, "json_required");
  }
  if (Number(request.headers.get("Content-Length")) > limit) throw new ApiError(413, "body_too_large");
  if (!request.body) throw new ApiError(400, "invalid_json");
  const reader = request.body.getReader();
  const buffer = new Uint8Array(limit);
  let offset = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (offset + value.length > limit) throw new ApiError(413, "body_too_large");
      buffer.set(value, offset);
      offset += value.length;
    }
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buffer.subarray(0, offset)));
  } catch (error) {
    if (error instanceof ApiError) {
      // Do not await the peer while rejecting an oversized stream.
      void reader.cancel().catch(() => {});
      throw error;
    }
    throw new ApiError(400, "invalid_json");
  } finally {
    reader.releaseLock();
  }
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (!isObject(value)) return value;
  return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]));
}

function expired(row, now) {
  if (row.state === "expired") return true;
  if (row.state === "succeeded" || row.state === "failed") return row.result_until <= now;
  return row.expires_at <= now || (row.state === "leased" && row.attempts >= MAX_ATTEMPTS && row.lease_until <= now);
}

function view(row, now) {
  if (expired(row, now)) return json({ error: "job_expired", job_id: row.id }, 410);
  const out = { job_id: row.id, operation: row.operation, status: row.state === "leased" ? "running" : row.state };
  if (row.result !== null && row.result !== undefined) out.result = JSON.parse(row.result);
  return json(out, 200, out.result ? {} : { "Retry-After": "10" });
}

async function submit(request, db, now) {
  const key = request.headers.get("Idempotency-Key") || "";
  if (!/^[A-Za-z0-9._~-]{8,128}$/.test(key)) throw new ApiError(400, "invalid_idempotency_key");
  const body = await readJSON(request, 16 * 1024);
  if (!validSubmission(body)) throw new ApiError(422, "invalid_operation_or_input");
  const hash = await digest(JSON.stringify(canonical(body)));
  const keyHash = await digest(key);
  const id = crypto.randomUUID();
  const row = await db.prepare(`
    INSERT INTO jobs (id, idempotency_key, request_hash, operation, payload, state, created_at,
                      expires_at, available_at, dedupe_until)
    SELECT ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?
    WHERE (SELECT count(*) FROM jobs WHERE state IN ('queued', 'leased') AND expires_at > ?) < ?
    ON CONFLICT (idempotency_key) DO NOTHING
    RETURNING id`).bind(id, keyHash, hash, body.operation, JSON.stringify(body.input), now, now + QUEUE_TTL,
      now, now + DEDUPE_TTL, now, MAX_ACTIVE).first();
  if (row) return json({ job_id: id, operation: body.operation, status: "queued" }, 202, { "Retry-After": "10" });
  const existing = await db.prepare("SELECT * FROM jobs WHERE idempotency_key = ?").bind(keyHash).first();
  if (!existing) throw new ApiError(429, "queue_full", { "Retry-After": "30" });
  if (!equalDigest(existing.request_hash, hash)) throw new ApiError(409, "idempotency_conflict");
  return view(existing, now);
}

async function claim(db, now) {
  const lease = crypto.randomUUID();
  const row = await db.prepare(`
    UPDATE jobs SET state = 'leased', lease_id = ?, lease_until = ?, attempts = attempts + 1
    WHERE id = (
      SELECT id FROM jobs WHERE expires_at > ? AND attempts < ? AND
        ((state = 'queued' AND available_at <= ?) OR (state = 'leased' AND lease_until <= ?))
      ORDER BY created_at, rowid LIMIT 1
    )
    RETURNING id, lease_id, lease_until, operation, payload`).bind(
      lease, now + LEASE_TTL, now, MAX_ATTEMPTS, now, now,
    ).first();
  if (!row) return empty();
  return json({ job_id: row.id, lease: row.lease_id, lease_until: row.lease_until,
    operation: row.operation, input: JSON.parse(row.payload) });
}

async function result(request, db, id, now) {
  const body = await readJSON(request, 40 * 1024);
  if (!isObject(body) || typeof body.lease !== "string" || !UUID.test(body.lease) ||
      !["succeeded", "failed", "retry"].includes(body.kind) ||
      Object.keys(body).some((key) => !["lease", "kind", "result"].includes(key))) {
    throw new ApiError(422, "invalid_result");
  }
  if (body.kind === "retry") {
    if (Object.hasOwn(body, "result")) throw new ApiError(422, "invalid_result");
    const row = await db.prepare(`
      UPDATE jobs SET state = CASE WHEN attempts >= ? THEN 'failed' ELSE 'queued' END,
        available_at = ?, lease_id = NULL, lease_until = NULL,
        payload = CASE WHEN attempts >= ? THEN NULL ELSE payload END,
        result = CASE WHEN attempts >= ? THEN ? ELSE NULL END,
        result_until = CASE WHEN attempts >= ? THEN ? ELSE NULL END
      WHERE id = ? AND state = 'leased' AND lease_id = ? AND lease_until > ? AND expires_at > ?
      RETURNING id`).bind(MAX_ATTEMPTS, now + 30, MAX_ATTEMPTS, MAX_ATTEMPTS,
        JSON.stringify({ http_status: 503, error: "retry_limit" }),
        MAX_ATTEMPTS, now + RESULT_TTL, id, body.lease, now, now).first();
    if (!row) throw new ApiError(409, "lease_mismatch");
    return empty();
  }
  if (!isObject(body.result) || !Number.isInteger(body.result.http_status) ||
      (body.kind === "succeeded" ? body.result.http_status < 200 || body.result.http_status > 299
        : body.result.http_status < 400 || body.result.http_status > 599)) {
    throw new ApiError(422, "invalid_result");
  }
  const row = await db.prepare(`
    UPDATE jobs SET state = ?, result = ?, result_until = ?, payload = NULL,
                    lease_id = NULL, lease_until = NULL
    WHERE id = ? AND state = 'leased' AND lease_id = ? AND lease_until > ? AND expires_at > ?
    RETURNING id`).bind(body.kind, JSON.stringify(body.result), now + RESULT_TTL, id, body.lease, now, now).first();
  if (!row) throw new ApiError(409, "lease_mismatch");
  return empty();
}

async function cleanup(db, now) {
  await db.batch([
    db.prepare(`UPDATE jobs SET state = 'expired', payload = NULL, result = NULL,
      lease_id = NULL, lease_until = NULL, result_until = NULL
      WHERE (state IN ('queued', 'leased') AND expires_at <= ?)
      OR (state = 'leased' AND attempts >= ? AND lease_until <= ?)
      OR (state IN ('succeeded', 'failed') AND result_until <= ?)`).bind(now, MAX_ATTEMPTS, now, now),
    db.prepare("DELETE FROM jobs WHERE dedupe_until <= ?").bind(now),
    db.prepare("DELETE FROM rate_windows WHERE minute < ?").bind(Math.floor(now / 60) - 5),
  ]);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    const now = Math.floor(Date.now() / 1000);
    try {
      if (request.method === "GET" && path === "/openapi.json" && !url.search) {
        return json({ ...contract, servers: [{ url: url.origin }] });
      }
      if (url.search) throw new ApiError(400, "query_not_supported");
      if (request.method === "POST" && path === "/v1/jobs") {
        await authorize(request, env, "muse", now);
        return await submit(request, env.QUEUE, now);
      }
      const job = path.startsWith("/v1/jobs/") && path.slice(9);
      if (request.method === "GET" && job && UUID.test(job)) {
        await authorize(request, env, "muse", now);
        const row = await env.QUEUE.prepare("SELECT * FROM jobs WHERE id = ?").bind(job).first();
        if (!row) throw new ApiError(404, "job_not_found");
        return view(row, now);
      }
      if (request.method === "POST" && path === "/internal/v1/claim") {
        await authorize(request, env, "poller", now);
        return await claim(env.QUEUE, now);
      }
      const completion = /^\/internal\/v1\/jobs\/([^/]+)\/result$/.exec(path);
      if (request.method === "POST" && completion && UUID.test(completion[1])) {
        await authorize(request, env, "poller", now);
        return await result(request, env.QUEUE, completion[1], now);
      }
      throw new ApiError(404, "not_found");
    } catch (error) {
      // Avoid emitting headers, URLs, request bodies, or database errors to logs.
      if (error instanceof ApiError) return json({ error: error.message }, error.status, error.headers);
      return json({ error: "relay_unavailable" }, 503, { "Retry-After": "30" });
    }
  },
  scheduled(_controller, env, ctx) {
    ctx.waitUntil(cleanup(env.QUEUE, Math.floor(Date.now() / 1000)));
  },
};
