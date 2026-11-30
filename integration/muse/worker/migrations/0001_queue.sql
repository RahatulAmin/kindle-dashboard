CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    request_hash TEXT NOT NULL,
    operation TEXT NOT NULL,
    payload TEXT,
    state TEXT NOT NULL CHECK (state IN ('queued', 'leased', 'succeeded', 'failed', 'expired')),
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    available_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    lease_id TEXT,
    lease_until INTEGER,
    result TEXT,
    result_until INTEGER,
    dedupe_until INTEGER NOT NULL
);

CREATE INDEX jobs_claim ON jobs (state, available_at, lease_until, expires_at);
CREATE INDEX jobs_expiry ON jobs (state, expires_at);
CREATE INDEX jobs_result_expiry ON jobs (state, result_until);
CREATE INDEX jobs_dedupe_expiry ON jobs (dedupe_until);

CREATE TABLE rate_windows (
    principal TEXT NOT NULL,
    minute INTEGER NOT NULL,
    hits INTEGER NOT NULL,
    PRIMARY KEY (principal, minute)
);
CREATE INDEX rate_expiry ON rate_windows (minute);
