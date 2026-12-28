"""Publish version-specific static evidence. Run from a full Registry checkout."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from registry import catalog
from registry.scanner import scan_content
from registry.sdk.policy import verified_tools
from registry.script_review import notice
from registry.tiers import tool_tier
from report_link import report_url

HERE = Path(__file__).resolve().parent
FIRST = "a0168f9a12889874b3e5b67298daf406d2392f14"  # first signed per-package policy
FORMATS = {"skill_md": "Skill", "agent_plugin_v1": "Plugin", "mcp_json": "MCP"}
SCOPES = {
    "Skill": "Instructions and packaged attachments. Agent behavior and generated output are outside scope.",
    "Plugin": "Plugin manifest and bundled files. External dependencies and runtime behavior are outside scope.",
    "MCP": "Server configuration only. Endpoint ownership, responses and runtime behavior are outside scope.",
}


def git(*args):
    return subprocess.check_output(["git", *args])


def history():
    # Keep immutable source evidence even if an entry leaves the latest catalog.
    # cached=True permits historical expiry for evidence only, never current status.
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Full signed history required")
    commits = git("log", "--format=%H", FIRST + "^..HEAD", "--", "sources.json").decode().split()
    if FIRST not in commits:
        raise ValueError("Missing signed history")
    seen = set()
    for commit in commits:
        env = json.loads(git("show", commit + ":sources.json"))
        policy = json.loads(env["payload"])
        pins = set(policy["packages"].items())
        if pins <= seen:
            continue
        tools = catalog.verify({"sources": env, "catalog": git("show", commit + ":upstream.json").decode()},
                               cached=True)
        for t in tools:
            pin = (t["repo_url"], t["provenance"]["sha256"])
            if pin not in seen:
                yield t, commit, policy["version"]
        seen.update(pins)


def availability(pin, active, checkpoint):
    if checkpoint is None:
        return "unverified"
    if pin[1] in checkpoint["revoked"]:
        return "withdrawn"
    if pin[1] in checkpoint["quarantined"]:
        return "quarantined"
    return "listed" if pin in active else "archived"


def record(tool, commit, version, status, checked, eclipse=None):
    proof = tool["provenance"]
    url, digest = tool["repo_url"], proof["sha256"]
    fmt = FORMATS[tool["format_type"]]
    files = []
    for path, body in [("Manifest", tool["manifest_content"]), *sorted(tool["extra_files"].items())]:
        scan = scan_content(body)
        files.append(dict(path=path, sha256=sha256(body.encode()).hexdigest(), status=scan.status,
                          rules=sorted({f["rule_id"] for f in scan.findings})))
    verdict = max((f["status"] for f in files), key=("PASS", "WARN", "BLOCK").index)
    result = dict(name=tool["name"], kind=fmt, repo_url=url, version_digest=digest,
                  report_url=report_url(url, digest), owner_id=proof["owner_id"],
                  repository_id=proof["repository_id"], source_policy=version, source_commit=commit,
                  checked_at=checked, availability=status, scan=verdict, security_tier=tool_tier(tool),
                  scope=SCOPES[fmt], files=files)
    if review := notice(url, digest):
        result["script_review"] = {k: review[k] for k in ("scripts", "permissions", "risk")}
    if eclipse:
        result["eclipse"] = {k: eclipse[k] for k in ("skillId", "expectedContentHash", "finding", "date")}
    return result


def document(title, body, prefix=""):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{escape(title)} · Lyrito Registry</title><link rel="stylesheet" href="{prefix}style.css">
<body><header><a href="{prefix or './'}">✦ Lyrito Registry</a> / Static reviews</header>
<main>{body}</main><footer>Static evidence only · Check current signed policies before use.
No runtime permissions granted. <a href="{prefix}../">Security notices</a></footer></body></html>"""


def detail(r):
    state = r["availability"]
    esc = lambda k: escape(str(r[k]))
    source = esc("repo_url")
    owner, revision = source.removeprefix("https://github.com/").split("/tree/")
    body = f"""<p class="label">{esc('kind')} · {owner}</p><h1>{esc('name')}</h1>
<p class="{'neutral' if state == 'listed' else 'warning'}">Catalog status: <strong>{state.upper()}</strong>
 · as of {esc('checked_at')}</p>
<p>{esc('scope')}</p><h2>Static analysis</h2>
<p><strong>{esc('scan')}</strong> · {esc('security_tier')} · {len(r['files'])} files checked</p>
<p>Rules scan the packaged text for risky commands, data access and instruction patterns.
A passing scan cannot guarantee safety.</p>"""
    if s := r.get("script_review"):
        body += f"""<aside><strong>Contains scripts · {escape(s['risk'])} risk</strong>
<p>{escape(', '.join(s['scripts']))}</p>{escape(str(s['permissions']))}</aside>"""
    if e := r.get("eclipse"):
        body += f"""<h2>Review notes · {escape(e['date'])}</h2><p>{escape(e['finding'])}</p>
<p>{escape(e['skillId'])} · Expected Eclipse contentHash <code>{escape(e['expectedContentHash'])}</code></p>"""
    body += f"""<h2>Version identity</h2><small>Package SHA-256</small><code>{esc('version_digest')}</code>
<p><a href="{source}">{owner} / {revision}</a></p>
<p>Repository ID {esc('repository_id')} · Owner ID {esc('owner_id')} ·
<a href="https://github.com/SerialNumber9/Lyrito-Registry/blob/{esc('source_commit')}/sources.json">Signed policy v{esc('source_policy')}</a></p>
<h2>File inventory</h2>"""
    for f in r["files"]:
        body += f"""<section>{escape(f['path'])} · {escape(f['status'])} {escape(', '.join(f['rules']))}
<code>{escape(f['sha256'])}</code></section>"""
    return document(r["name"], body + '<p><a href="report.json">Download JSON</a> · <a href="../">All reports</a></p>', "../")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def build(state, output):
    checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    try:
        active = {(t["repo_url"], t["provenance"]["sha256"]) for t in verified_tools(Path("."), state)}
        checkpoint = json.loads(state.read_bytes())
    except Exception as exc:
        # Preserve historical evidence during a feed outage, never reuse a positive status.
        print("Cannot establish current availability:", type(exc).__name__, file=sys.stderr)
        active, checkpoint = set(), None
    notes = {(r["repo_url"], r["sha256"]): r for r in
             json.loads((HERE / "eclipse-ai-registry/reviews.json").read_bytes())}
    output.mkdir(parents=True)
    rows = []
    for tool, commit, version in history():
        pin = tool["repo_url"], tool["provenance"]["sha256"]
        r = record(tool, commit, version, availability(pin, active, checkpoint), checked, notes.get(pin))
        folder = output / r["report_url"].split("/")[-2]
        folder.mkdir()
        write_json(folder / "report.json", r)
        (folder / "index.html").write_text(detail(r), encoding="utf8")
        rows.append({k: r[k] for k in ("name", "kind", "repo_url", "version_digest", "report_url",
                                       "availability", "scan", "security_tier", "checked_at")})
    if not rows or active - {(r["repo_url"], r["version_digest"]) for r in rows}:
        raise ValueError("Incomplete review archive")
    rows.sort(key=lambda r: (r["name"].casefold(), r["repo_url"], r["version_digest"]))
    write_json(output / "index.json", rows)
    links = []
    for r in rows:
        slug = r["report_url"].split("/")[-2]
        repo = r["repo_url"].split("/tree/")[0].removeprefix("https://github.com/")
        links.append(f"""<li data-pin="{escape(r['repo_url'])} {r['version_digest']}">
<a href="{slug}/">{escape(r['name'])}</a> · {r['kind']} · {r['availability']}
<small>{escape(repo)} · {r['version_digest'][:12]}</small></li>""")
    body = f"""<h1>Static review archive</h1><p>{len(rows):,} versions · {checked} ·
<a href="index.json">JSON index</a></p><input type="search" placeholder="Filter by name, repository, commit or SHA-256"
aria-label="Filter reports"><p id="count" role="status"></p><ul>{''.join(links)}</ul>
<script>
const items = document.querySelectorAll('li');
document.querySelector('input').oninput = event => {{
  const query = event.target.value.trim().toLowerCase();
  let n = 0;
  for (const item of items) {{
    item.hidden = !(item.textContent + ' ' + item.dataset.pin).toLowerCase().includes(query);
    if (!item.hidden) n++;
  }}
  document.getElementById('count').textContent = n + ' matches';
}};
</script>"""
    (output / "index.html").write_text(document("Static review archive", body), encoding="utf8")
    (output / "style.css").write_bytes((HERE / "reports.css").read_bytes())
    print(f"Published {len(rows)} version reports, {len(active)} currently listed")
    return checkpoint is not None


if __name__ == "__main__":
    if not build(Path(sys.argv[1]), Path(sys.argv[2])):
        sys.exit(2)
