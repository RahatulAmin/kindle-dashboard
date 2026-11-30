/* Local test harness only. This file is not imported by the Worker. */
import { readFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { Miniflare, convertV4MiniflareOptions } from "miniflare";

const path = (name) => fileURLToPath(new URL(name, import.meta.url));
const worker = await build({ entryPoints: [path("worker.js")], bundle: true, write: false, format: "esm" });
const compiled = await import("data:text/javascript;base64," + Buffer.from(worker.outputFiles[0].text).toString("base64"));
const miniflare = new Miniflare(convertV4MiniflareOptions({
  modules: true,
  script: worker.outputFiles[0].text,
  scriptPath: path("worker.js"),
  compatibilityDate: "2026-11-26",
  host: "127.0.0.1",
  port: 0,
  bindings: { MUSE_TOKEN_SHA256: process.env.TEST_MUSE_HASH, POLLER_TOKEN_SHA256: process.env.TEST_POLLER_HASH },
  d1Databases: { QUEUE: "test-muse-relay" },
}));
try {
  const db = await miniflare.getD1Database("QUEUE");
  const schema = await readFile(path("migrations/0001_queue.sql"), "utf8");
  await db.batch(schema.split(";").map((statement) => statement.trim()).filter(Boolean).map((statement) => db.prepare(statement)));
  const ready = await miniflare.ready;
  process.stdout.write(JSON.stringify({ url: ready.origin }) + "\n");

  // Deterministic clock-related fixtures are injected over the subprocess pipe.
  for await (const line of createInterface({ input: process.stdin })) {
    const { action, id } = JSON.parse(line);
    let query;
    if (action === "release") query = "UPDATE jobs SET lease_until = 0, available_at = 0 WHERE id = ?";
    if (action === "expire-result") query = "UPDATE jobs SET result_until = 0 WHERE id = ?";
    if (action === "expire-queued") query = "UPDATE jobs SET expires_at = 0 WHERE id = ?";
    if (action === "reset-rate") {
      await db.prepare("DELETE FROM rate_windows").run();
      process.stdout.write('{"ok":true}\n');
    } else if (action === "cleanup") {
      const pending = [];
      compiled.default.scheduled({}, { QUEUE: db }, { waitUntil: (task) => pending.push(task) });
      await Promise.all(pending);
      process.stdout.write('{"ok":true}\n');
    } else if (action === "inspect") {
      const row = await db.prepare("SELECT state, payload IS NULL AS payload_cleared, result IS NULL AS result_cleared FROM jobs WHERE id = ?").bind(id).first();
      process.stdout.write(JSON.stringify(row) + "\n");
    } else if (query) {
      await db.prepare(query).bind(id).run();
      process.stdout.write('{"ok":true}\n');
    } else {
      throw new Error("Unexpected staging action");
    }
  }
} finally {
  await miniflare.dispose();
}
