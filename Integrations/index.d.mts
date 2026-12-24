export type Format = "skill_md" | "agent_plugin_v1" | "mcp_json";

export interface Identity {
  repo_url: string;
  version_digest: string;
  format_type: Format;
}

export interface Summary extends Identity {
  name: string;
  description: string;
  security_tier: string;
  script_review?: { scripts: string[]; permissions: string; risk: "low" | "sensitive" };
}

export interface Options {
  /** Persistent checkpoint file in a private, writable directory. */
  state: string;
  /** Omit for live GitHub CLI access. */
  snapshot?: string;
  /** Trusted Python interpreter with the Lyrito wheel installed. */
  python?: string;
  signal?: AbortSignal;
}

export function search(query: string, options: Options & { kind?: Format }): Promise<Summary[]>;
export function lookup(requests: readonly Identity[], options: Options): Promise<(Summary | null)[]>;
