import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { lookup, search } from "./index.mjs";

test("bad options fail before launch", async () => {
  await assert.rejects(search("any", {}), /state/);
  await assert.rejects(lookup({}, { state: "state" }), /array/);
  await assert.rejects(search("x", { state: "state", python: "lyrito-nonexistent-python" }), /ENOENT/);
});

const snapshot = process.env.LYRITO_TEST_SNAPSHOT;
test("installed SDK preserves exact versions, order and CLI boundaries", { skip: !snapshot }, async t => {
  const dir = await mkdtemp(join(tmpdir(), "lyrito sdk "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const options = { state: join(dir, "private state.json"), snapshot };
  const entries = await search("", options);
  assert.ok(entries.length);
  const first = entries[0];
  assert.ok(first.security_tier);
  assert.ok(!("manifest_content" in first));
  const other = { ...first, version_digest: "0".repeat(64) };
  const fake = { ...first, security_tier: "fake", name: "fake" };
  assert.deepEqual(await lookup([fake, other, first], options), [first, null, first]);
  assert.deepEqual(await search("--help", { ...options, kind: first.format_type }),
    entries.filter(e => e.format_type === first.format_type && (e.name + " " + e.description).includes("--help")));
  await assert.rejects(lookup([{ ...first, version_digest: "" }], options), /version_digest/);
  await assert.rejects(search("", { ...options, snapshot: join(dir, "missing") }), /failed/i);
});
