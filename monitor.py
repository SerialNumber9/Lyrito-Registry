"""Anonymous, read-only MCP inventory. No ambient proxy, cookies or auth."""
import hashlib
import http.client
import ipaddress
import json
import signal
import socket
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

LIMIT = 1024 * 1024


def connect(host):
    context = ssl.create_default_context()
    address = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)[0][4][0]
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast or ip in ipaddress.ip_network("64:ff9b::/96"):
        raise ValueError()
    conn = http.client.HTTPSConnection(host, timeout=6)
    sock = socket.create_connection((address, 443), timeout=6)
    if sock.getpeername()[0] != address:
        sock.close()
        raise ValueError()
    conn.sock = context.wrap_socket(sock, server_hostname=host)
    return conn


def inventory(server, dial=connect):
    url = urlsplit(server["url"])
    if url.scheme != "https" or url.netloc not in {"api.githubcopilot.com", "mcp.management.azure.com"}:
        raise ValueError()
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
               **server.get("headers", {})}
    budget = LIMIT

    def rpc(method, seq, params):
        nonlocal budget
        request = dict(jsonrpc="2.0", method=method, params=params)
        if seq:
            request["id"] = seq
        conn = dial(url.hostname)
        try:
            conn.request("POST", url.path or "/", json.dumps(request), headers)
            res = conn.getresponse()
            if res.status in (401, 403):
                raise PermissionError()
            if not 200 <= res.status < 300:
                raise ValueError()
            if not seq:
                return
            session = res.getheader("Mcp-Session-Id")
            if session and seq == 1:
                if len(session) > 512 or not all(33 <= ord(c) <= 126 for c in session):
                    raise ValueError()
                headers["Mcp-Session-Id"] = session
            raw = res.read(budget + 1)
            budget -= len(raw)
            if budget < 0:
                raise ValueError()
            if res.getheader("Content-Type", "").startswith("text/event-stream"):
                raw = b"\n".join(x[5:] for x in raw.splitlines() if x.startswith(b"data:"))
            data = json.loads(raw)
            if data["id"] != seq or data["jsonrpc"] != "2.0" or "error" in data:
                raise ValueError()
            return data["result"]
        finally:
            conn.close()

    result = rpc("initialize", 1, dict(protocolVersion="2025-06-18", capabilities={},
                                       clientInfo=dict(name="Lyrito", version="1")))
    if result["protocolVersion"] not in ("2025-06-18", "2025-11-25", "2025-03-26"):
        raise ValueError()
    headers["MCP-Protocol-Version"] = result["protocolVersion"]
    rpc("notifications/initialized", None, {})
    tools, params = {}, {}
    for seq in range(2, 10):
        page = rpc("tools/list", seq, params)
        for tool in page["tools"]:
            name = tool["name"]
            if not isinstance(name, str) or not name or name in tools or not isinstance(tool["inputSchema"], dict):
                raise ValueError()
            tools[name] = tool
        if "nextCursor" not in page:
            if not tools:
                raise ValueError()
            return hashlib.sha256(json.dumps(tools, sort_keys=True, allow_nan=False).encode()).hexdigest()
        cursor = page["nextCursor"]
        if not isinstance(cursor, str) or not cursor or len(cursor) > 2048:
            raise ValueError()
        params = dict(cursor=cursor)
    raise ValueError()


def check(server, previous, probe=inventory):
    baseline = previous.get("baseline")
    try:
        current = probe(server)
        status = "changed" if current != baseline else "stable"
    except PermissionError:
        current, status = None, "login"
    except Exception:
        current, status = None, "unavailable"
    return dict(status=status, baseline=baseline, observed=current, checked=datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    def timeout(*_):
        raise TimeoutError()

    signal.signal(signal.SIGALRM, timeout)
    path = Path("mcp-status.json")
    old = json.loads(path.read_text()) if path.exists() else {}
    results = {}
    for name, rule in json.loads(Path("app/registry/mcp.json").read_text()).items():
        server = json.loads(rule["files"]["mcp.json"])["mcpServers"][name]
        signal.alarm(25)
        digest = rule["source"]["sha256"]
        previous = old.get(name, {})
        results[name] = dict(check(server, previous if previous.get("digest") == digest else {}), digest=digest)
        signal.alarm(0)
    path.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
