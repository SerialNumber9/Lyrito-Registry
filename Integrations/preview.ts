/** Display-only preview. Do not authorize installation from cards.json. */

const formats = ["skill_md", "agent_plugin_v1", "mcp_json"] as const;
type Format = typeof formats[number];
const source = /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/tree\/[a-f0-9]{40}\/[\w./-]+$/;

export interface Preview {
  name: string;
  description: string;
  repo_url: string;
  format_type: Format;
  version_digest: string;
  reported_status: "PASS" | "WARN" | "BLOCK";
}

function isFormat(value: unknown): value is Format {
  return formats.some(f => f === value);
}

export function parseCards(data: unknown, kind?: string, query = ""): Preview[] {
  if (!Array.isArray(data) || (kind !== undefined && !isFormat(kind))) {
    throw new Error("Expected a cards array and a supported format");
  }
  const results: Preview[] = [];
  for (const [i, item] of data.entries()) {
    const { name, description, repo_url, format_type, version_digest, security_status } = item ?? {};
    if (typeof name !== "string" || !name.trim() ||
        typeof description !== "string" || !description.trim() ||
        typeof repo_url !== "string" || !source.test(repo_url) ||
        repo_url.split("/").slice(3).some(p => ["", ".", ".."].includes(p)) ||
        !isFormat(format_type) || typeof version_digest !== "string" ||
        !/^[a-f0-9]{64}$/.test(version_digest) ||
        !["PASS", "WARN", "BLOCK"].includes(security_status)) {
      throw new Error("Invalid card at index " + i);
    }
    if (kind && format_type !== kind) continue;
    if (!(name + " " + description).toLowerCase().includes(query.toLowerCase())) continue;
    results.push({ name, description, repo_url, format_type, version_digest, reported_status: security_status });
  }
  return results;
}

/** Fetch just the unsigned preview via gh in Node. */
export async function fetchCards(): Promise<unknown> {
  const { spawn } = await import("node:child_process");
  const { once } = await import("node:events");
  const { json } = await import("node:stream/consumers");
  const child = spawn("gh", ["api", "--hostname", "github.com",
    "repos/SerialNumber9/Lyrito-Registry/contents/cards.json?ref=main",
    "-H", "Accept: application/vnd.github.raw+json"], { stdio: ["ignore", "pipe", "inherit"] });
  const [[code], data] = await Promise.all([once(child, "close"), json(child.stdout)]);
  if (code !== 0) throw new Error("Unable to fetch cards.json");
  return data;
}

if (import.meta.main) {
  const { readFile } = await import("node:fs/promises");
  const { parseArgs } = await import("node:util");
  const { values, positionals } = parseArgs({
    allowPositionals: true, options: { live: { type: "boolean" }, format: { type: "string" }, query: { type: "string" } },
  });
  if (positionals.length !== (values.live ? 0 : 1)) throw new Error("Pass cards.json or --live");
  const data = values.live ? await fetchCards() : JSON.parse(await readFile(positionals[0], "utf8"));
  console.log(JSON.stringify(parseCards(data, values.format, values.query), null, 2));
}
