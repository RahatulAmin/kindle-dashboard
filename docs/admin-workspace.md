# Interactive admin workspace (release candidate)

The refreshed web administration uses the same landscape image and hit-region metadata as the Paperwhite 2's KOReader dashboard. No new Kindle plugin, firmware change, database migration, or external service is required.

[Desktop screenshot](admin-previews/desktop.png) · [Mobile screenshot](admin-previews/mobile.png) (synthetic demo data).

## What is new

- The Overview has open-task, active-deadline and briefing counts, an interactive Kindle preview, quick links, the next active deadlines and NAS/weather checks.
- The workspace is limited to 1120 CSS pixels. The centered Kindle preview is never wider than 560 CSS pixels, shrinks on shorter desktop screens, and fits the available width on tablets and phones. The smaller preview retains the full native image and working touch regions; narrow layouts have larger task and pagination controls below it.
- The preview is also available at **Kindle Display**, **Widgets** and **Muse Briefing**. Select its tabs or the actual on-screen navigation buttons. Check or uncheck a task to update the shared SQLite record; the native Kindle sees changes on its next normal refresh.
- The task and deadline lists have inline checkboxes, priority and visibility badges, filtering, existing editors and refresh controls. Deadlines also have an interactive monthly calendar.
- Saving widget settings immediately refreshes the preview. Widget order and item limits still affect the portrait display; the native landscape layout retains its fixed regions.
- The preview automatically refreshes while visible, using the native frame's refresh interval (30 seconds). A failed refresh disables stale interactions; returning to the page or pressing Refresh retries. A disabled sharing setting removes the preview.
- The browser does **not** mirror the physical Kindle's selected page, battery, Wi-Fi status, or sleep state. The power region is intentionally disabled. The real Kindle and browser can display different tabs without affecting each other. Pomodoro and Photo Library remain planned features.

## Security and compatibility

Two new endpoints under `/api/v1/kindle-preview` use the existing administrator session. The completion endpoint requires the CSRF header, a fresh signed frame capability, and the same task version and visibility checks as the native client. Its capabilities use a separate signing-key domain from device capabilities. Bearer tokens and device keys cannot authenticate here. Neither the device token nor the app signing key is sent to the browser. Responses containing frame data are non-cacheable.

Existing device and assistant endpoints retain their authentication and contracts. The application does not need a schema migration or a rebuild of the Kindle plugin for this change.

## Stage before deploying

On a separate checkout, install the existing pinned dependencies and build the UI:

```sh
python -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run typecheck && npm run build)
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests integration/muse/tests -q
```

Use an isolated database and a different local port from your existing service. Do not start a second server on the live SQLite database. The production NAS remains LAN-only. Follow the existing deployment and backup documentation before replacing its running build.

An optional isolated browser smoke test is available:

```sh
# Install Playwright in a separate development environment; not a runtime dependency.
python -m pip install playwright
python -m playwright install chromium
python scripts/test-admin-workspace.py --backend-python .venv/bin/python
```

If you already have a compatible Chromium installation, use `--chromium /path/to/chromium`. The smoke test creates a temporary database with synthetic data, starts a loopback-only service on a free port, exercises the real built frontend, and shuts the server down. It never accepts a production URL or database. Use `--screenshots /path/to/directory` to save screenshots of the synthetic workspace.

## Acceptance checklist

- Sign in and confirm Overview loads; no private data is accessible from the preview endpoint when signed out.
- Enable Kindle data sharing in your **isolated staging** settings and enable the desired widgets.
- Click the Todo checkbox directly on the preview, verify it toggles in Tasks, and check that the physical Kindle refreshes to match. Repeat to reopen.
- Navigate Calendar, Pomodoro and Muse with the actual bottom strip. Verify pagination, enabled widgets, prayer strip and current content.
- The browser power control must not suspend the physical device.
- Confirm that sharing off removes the preview and that an offline/error state cannot perform stale writes.
- Use a narrow mobile screen and keyboard navigation. The automated smoke test also checks widths from 320px through 2560px, short desktop viewports, the frame aspect ratio and scaled touch actions. Test the new task/deadline forms and monthly deadline calendar.
- Check normal KOReader navigation and sleep/wake; the client is unchanged.

Only promote the tested branch after staging acceptance. Roll back by restoring the prior approved application commit and frontend build, then restarting that service. No database downgrade is required.
