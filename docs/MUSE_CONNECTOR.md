# Phase 3C · Meta Muse connector

The connector exposes an authenticated queue at a Cloudflare `workers.dev` HTTPS origin. Muse submits a job and checks its status. A Python process on the dashboard server polls outbound, forwards only the supported operations to its configured private dashboard, and returns a bounded result. The NAS has no public route or listening port for this connector. The dashboard and KOReader plugin use the v0.5.0 release interfaces.

[Public connector OpenAPI](../integration/muse/worker/openapi.json) · [Ready-to-paste Muse prompt](MUSE_CONNECTOR_PROMPT.md) · [Dashboard API behavior](ASSISTANT_API.md)

## Run isolated staging verification

The NAS client uses the standard Python library. The Worker has no runtime npm dependencies. The development dependencies pin Wrangler, Miniflare and esbuild to reproduce Cloudflare workerd/D1 locally.

From the release checkout, with the development environment installed:

```bash
export REPO="$PWD"
npm --prefix integration/muse/worker ci
.venv/bin/python integration/muse/tests/staging_e2e.py \
  --staging-db /path/to/staging/dashboard.sqlite3 \
  --work-dir "$(mktemp -d)"
```

The test copies the staging SQLite database with the SQLite backup API and runs an isolated dashboard and workerd on loopback. It uses generated test credentials and removes the copy on exit. This rehearsal needs no Cloudflare account or production credential.

## Create the free staging relay

1. Sign into a Cloudflare account on the Workers Free plan. Create the account's free `workers.dev` subdomain under **Workers & Pages**. Use a staging Worker and D1 database distinct from any future production relay. [Cloudflare workers.dev setup](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/) · [D1 free-plan limits](https://developers.cloudflare.com/d1/platform/pricing/)
2. From `integration/muse/worker`, run the commands below. Wrangler login opens Cloudflare in your browser. Use the D1 database ID returned by `create` in `wrangler.jsonc`, set the Worker name and `database_name` to your staging values, and keep the configuration file local. [Cloudflare D1 setup](https://developers.cloudflare.com/d1/get-started/)

   ```bash
   cp wrangler.example.jsonc wrangler.jsonc
   npx wrangler login
   npx wrangler d1 create kindle-muse-relay-staging
   # Edit wrangler.jsonc with the staging Worker name, D1 name, and D1 ID.
   npx wrangler d1 migrations apply kindle-muse-relay-staging --remote
   npx wrangler deploy
   ```

   The first deployment advertises the public API schema. Job routes return 503 until both distinct credential hashes are installed. The example enables the five-minute cleanup trigger and disables preview URLs and Workers observability.

3. Generate two separate 256-bit relay tokens on the NAS. Keep them in distinct mode-600 files outside the repository. Set their SHA-256 hashes as Worker secrets over standard input.

   ```bash
   export STATE="$HOME/.local/state/kindle-muse-staging"
   install -d -m 700 "$STATE"
   (
     umask 077
     python3 - "$STATE" <<'PY'
from pathlib import Path
from secrets import token_urlsafe
import sys
root = Path(sys.argv[1])
for name in ("muse-token", "poller-token"):
    with (root / name).open("x") as file:
        file.write(token_urlsafe(32) + "\n")
PY
   )
   digest() {
     python3 -c 'from hashlib import sha256; from pathlib import Path; import sys; print(sha256(Path(sys.argv[1]).read_bytes().strip()).hexdigest())' "$1"
   }
   digest "$STATE/muse-token" | npx wrangler secret put MUSE_TOKEN_SHA256
   digest "$STATE/poller-token" | npx wrangler secret put POLLER_TOKEN_SHA256
   ```

   The Muse credential goes into Muse's connector secret field. The poller credential goes into the NAS poller configuration. Neither is the Kindle device key. Rotate a relay token by generating a new value, replacing its Worker hash, and updating only the corresponding client.

4. Issue a third credential for the local dashboard, using the **staging** service environment from a private terminal. Give this token only read and write scopes. The CLI displays the raw value once. Enter it privately in the poller's configuration file. Keep it on the dashboard server.

   ```bash
   cd "$REPO"
   set -a
   . /path/to/private/staging-dashboard.env
   set +a
   PYTHONPATH=backend .venv/bin/python -m app.api_tokens create muse-relay-staging \
     --scopes tasks:read,tasks:write,deadlines:read,deadlines:write,briefing:read,briefing:write
   ```

5. Install a private config file from the [example](../integration/muse/config.example.json). Set `relay_url` to the staging HTTPS Worker origin, `dashboard_url` to the staging service's private IPv4 address and port, and `state_dir` to the private state directory created above. Copy the two corresponding tokens into their designated fields in a private editor. Dashboard and relay addresses are operator-controlled configuration. The poller accepts no URLs from jobs and rejects redirects.

   ```bash
   cd "$REPO"
   install -m 600 integration/muse/config.example.json "$STATE/config.json"
   # Edit "$STATE/config.json" privately.
   install -d -m 700 "$HOME/.config/systemd/user"
   sed -e "s|@REPO@|$REPO|g" -e "s|@STATE@|$STATE|g" \
     deploy/systemd/kindle-muse-poller.service > "$HOME/.config/systemd/user/kindle-muse-poller-staging.service"
   systemctl --user daemon-reload
   systemctl --user enable --now kindle-muse-poller-staging.service
   ```

   This creates one outbound service. It is independent of the dashboard and its backup timer. Use one poller and one private journal per relay. On the NAS, the local journal persists across restarts and removes entries after 48 hours. Stop the dedicated staging unit to pause cloud execution.

6. Open Muse at [muse.ai](https://muse.ai/) and ask it to create a private Custom Connector using the [prepared prompt](MUSE_CONNECTOR_PROMPT.md). Give Muse the authenticated staging relay's **Muse** token through its secret field. The Worker serves a credential-free OpenAPI contract at `/openapi.json`. Run staged reads and writes on synthetic records before approving any use with production data. [Meta Help Center on custom connectors](https://www.meta.com/help/superintelligence/1687253048996149/)

## Operations and retries

| Operation | Input |
| --- | --- |
| `list_tasks`, `list_deadlines` | Optional completion, due-date range, external identity and update-time filters. Results page by `limit` and `offset`. |
| `create_task`, `create_deadline` | Entry fields. A stable `source` and `external_ref` pair upserts within the collection. Without a pair the poller derives one from the job ID. |
| `update_task`, `update_deadline` | `id`, `expected_updated_at`, and changed fields. Omitted fields remain intact. |
| `complete_task`, `reopen_task` | Task `id` and the most recent `expected_updated_at`. |
| `read_briefing`, `publish_briefing` | Empty input for reads. Title and up to six short lines for publishing. |

Submit `POST /v1/jobs` with a fresh opaque `Idempotency-Key` per intent, and use `GET /v1/jobs/{job_id}` to wait for `succeeded` or `failed`. HTTP 200 on the status endpoint means the status was retrieved. Inspect the job status and `result.http_status` before reporting success. List results omit descriptions and return at most 25 items. Writes only return documented dashboard fields.

A duplicate with the same key and equivalent JSON returns the prior job. A different payload with that key returns 409. The dashboard's optimistic version protects Kindle completions and other concurrent edits. A stale update returns a failed job with HTTP 409 and, when available, the current version and ID. Read the current record and reconcile before issuing a new intent.

A job can wait up to four hours for an offline NAS. The relay uses a two-minute lease, up to four claims, and a 30-second delay for retryable failures. The NAS poller checks for work every 30 seconds. If a response might have been lost after a write, the poller reads the target and checks that it already matches the intended state. It never blindly replays an uncertain write. If the read cannot confirm the result, Muse receives `outcome_unknown` and should inspect the current state before proposing a new write.

The relay caps submissions at 16 KiB, active jobs at 100, Muse requests at 40 per minute, and poller requests at 20 per minute. Respect `Retry-After`. Completed payloads are cleared immediately, and results become inaccessible after 15 minutes. The cleanup trigger purges expired content every five minutes and keeps only deduplication metadata for up to 24 hours from submission. Cloud backup retention follows the platform; application expiry controls what the connector can retrieve. Use the relay only for the dashboard information you intend to share with Cloudflare and Muse. [Cloudflare D1 Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)

## Production deployment after staging acceptance

1. Back up the live database using the [backup guide](DATABASE.md). Record the running version and verify a restore in an isolated directory. Keep the existing private listener and Kindle configuration.
2. Prepare a separate production Worker and D1 database, a separate mode-700 state directory, and a production poller unit named `kindle-muse-poller.service`. Repeat the provisioning steps above with new credentials for all three roles. Set the production poller’s dashboard URL to the server's existing private listener. Use loopback if the dashboard already listens there. Keep all credential files and local Wrangler bindings outside version control.
3. Deploy the approved dashboard version using your existing [deployment method](DEPLOYMENT.md). Check dashboard health and a local Kindle frame before enabling the production poller. Start only the dedicated production poller. Verify a read through the new Worker, then a write and a read-back on a synthetic record before granting the production connector ongoing access.
4. Give the production connector only the production Muse bearer token. Confirm that an unauthenticated job request and a request using the poller credential are both rejected. Check the poller status without sharing full logs or configuration.

### Roll back the connector

1. Stop and disable `kindle-muse-poller.service`. Revoke the poller’s dashboard API token using `PYTHONPATH=backend .venv/bin/python -m app.api_tokens revoke TOKEN_ID` with the production environment loaded privately. This also blocks any in-flight process that still holds the token after shutdown.
2. Disconnect the production connector in Muse. Rotate the Muse and poller bearer credentials or remove the production Worker route. Leave that relay disabled until queued work has expired or its queue has been deliberately retired. A disconnected connector alone does not empty the Cloudflare queue.
3. If the dashboard upgrade itself needs rollback, restore its previous code and web build using the [deployment guide](DEPLOYMENT.md). This release adds no dashboard database migration beyond v0.4.0. Keep the live database when possible so unrelated edits survive. Use a backup restore only for database recovery, after saving the current database separately.
4. Verify the web dashboard, Kindle frames and physical Home launch again. Cloudflare and Muse may retain data under their own retention settings. Revoke access and review those settings when decommissioning.

### Concurrency and privacy notes

Use one poller and one persistent local journal per relay. The Worker claims and finalizes jobs with atomic SQL updates and validates the lease before accepting a result. Task and deadline changes require the current record version. Briefing publication replaces the whole briefing and uses last-writer-wins semantics across distinct jobs, so coordinate updates if several clients can publish a briefing. A retry of the same job is still protected by the job ID and journal.

Only the Worker has a public HTTPS address. The poller initiates outbound HTTPS and uses a separately scoped dashboard token on a private origin. Keep router port forwarding and inbound tunnels off. The relay processes the dashboard fields submitted or returned for authorized jobs. Use it only for data you intend to share with Cloudflare and Meta. The Kindle visibility flag controls what appears on the Kindle. The scoped assistant API can list records that are hidden from the Kindle.
