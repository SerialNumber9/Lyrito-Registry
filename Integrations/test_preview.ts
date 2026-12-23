import assert from "node:assert/strict";
import test from "node:test";
import { parseCards } from "./preview.ts";

const card = {
  name: "demo", description: "Search GitHub", format_type: "skill_md",
  repo_url: "https://github.com/org/repo/tree/" + "a".repeat(40) + "/demo",
  version_digest: "b".repeat(64), security_status: "WARN", install: "ignore",
};

test("filter previews without forwarding untrusted install fields", () => {
  const rows = parseCards([card, { ...card, format_type: "mcp_json" }], "skill_md", "github");
  assert.equal(rows.length, 1);
  assert.equal(rows[0].reported_status, "WARN");
  assert.ok(!("install" in rows[0]));
  assert.deepEqual(parseCards([card], "agent_plugin_v1"), []);
});

test("reject malformed cards even when filtered out", () => {
  for (const invalid of [
    null, { ...card, repo_url: card.repo_url + "/../x" },
    { ...card, repo_url: "javascript:alert(1)" }, { ...card, version_digest: "bad" },
    { ...card, security_status: "unknown" }, { ...card, format_type: "other" },
  ]) assert.throws(() => parseCards([invalid], "mcp_json"));
  assert.throws(() => parseCards({}, "skill_md"));
  assert.throws(() => parseCards([], "bad"));
});
