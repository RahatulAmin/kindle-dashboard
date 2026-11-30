# Kindle Dashboard v0.5.0 candidate

- Optional Meta Muse Custom Connector through a Cloudflare Worker and D1 queue. A local outbound poller keeps the dashboard private.
- Read and update tasks and deadlines, and publish a briefing. The Kindle Calendar tab shows upcoming shared deadlines as a read-only agenda.
- The Paperwhite 2 Home launcher and KOReader plugin remain compatible with the v0.4.0 setup. A monthly Calendar view and the Pomodoro timer remain previews.

See the [setup and rollback guide](MUSE_CONNECTOR.md), the [connector prompt](MUSE_CONNECTOR_PROMPT.md), and the [beginner installation guide](../README.md).

The live staging relay accepted a versioned deadline update, rejected a stale update, and restored the original deadline. Framebuffer captures from the physical Paperwhite 2 confirmed the staging task in Todo, the upcoming deadline in Calendar, all three Muse priorities, and a badge count of 3. A physical tap completed the task, the staging relay reported it checked, and reopening it through the relay cleared the checkbox on the next Kindle refresh. The full dashboard and poller suite passed 89 tests. The isolated workerd/D1 end-to-end rehearsal, frontend build and type check, Lua harness, shell checks, and Compose validation also passed. Production deployment requires separate approval and fresh credentials.

[Paperwhite 2 installation ZIP](../kindle-koreader/kindle-dashboard-pw2-v0.5.0.zip) SHA-256

`aefd77e43c21eba4e567a04d59a910405116e05235dcc020353ff7086db6620c`
