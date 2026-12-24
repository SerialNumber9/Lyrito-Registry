/** Node backend adapter. Only the installed, isolated Python SDK handles trust. */
import { spawn } from "node:child_process";
import { once } from "node:events";
import { text } from "node:stream/consumers";
import { resolve } from "node:path";

function required(value, name) {
  if (typeof value !== "string" || !value.trim()) throw new TypeError(name + " is required");
  return value;
}

async function run({ python = "python", state, snapshot, signal }, args, input) {
  const flags = ["-I", "-m", "registry.sdk", "--state", resolve(required(state, "state"))];
  if (snapshot !== undefined) flags.push("--snapshot", resolve(required(snapshot, "snapshot")));
  const child = spawn(required(python, "python"), [...flags, ...args], { signal, windowsHide: true });
  const closed = once(child, "close");
  // The SDK may reject arguments or exit before consuming a large request.
  let writeError;
  child.stdin.on("error", error => { writeError = error; });
  child.stdin.end(input);
  const [[code], stdout, stderr] = await Promise.all([closed, text(child.stdout), text(child.stderr)]);
  if (code !== 0) throw new Error(stderr.trim() || "Lyrito SDK failed");
  if (writeError) throw writeError;
  const rows = JSON.parse(stdout);
  if (!Array.isArray(rows)) throw new Error("Invalid SDK response");
  return rows;
}

export async function search(query, { kind, ...options }) {
  if (typeof query !== "string") throw new TypeError("Expected a search string");
  const args = ["--search=" + query];
  if (kind !== undefined) args.push("--format=" + required(kind, "kind"));
  return run(options, args);
}

export async function lookup(requests, options) {
  if (!Array.isArray(requests)) throw new TypeError("Expected an array of identities");
  const identities = requests.map(({ repo_url, version_digest, format_type }) =>
    ({ repo_url, version_digest, format_type }));
  const rows = await run(options, [], JSON.stringify(identities));
  if (rows.length !== identities.length) throw new Error("Incomplete SDK response");
  for (const [i, row] of rows.entries()) {
    if (row !== null && Object.keys(identities[i]).some(k => row[k] !== identities[i][k])) {
      throw new Error("Unexpected SDK identity");
    }
  }
  return rows;
}
