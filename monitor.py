"""Anonymous, read-only MCP inventory. No ambient proxy, cookies or auth."""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlsplit

LIMIT = 1024 * 1024


def connect(host):
    context = ssl.create_default_context()
    address = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)[0][4][0]
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and (ip.ipv4_mapped or ip.sixtofour or ip.teredo):
        raise ValueError()
    if not ip.is_global or ip.is_multicast or ip in ipaddress.ip_network("64:ff9b::/96"):
        raise ValueError()
    conn = http.client.HTTPSConnection(host, timeout=6)
    sock = socket.create_connection((address, 443), timeout=6)
    if sock.getpeername()[0] != address:
        sock.close()
        raise ValueError()
    conn.sock = context.wrap_socket(sock, server_hostname=host)
    return conn


def endpoint(server):
    # Only public, reviewed routing information. Never forward arbitrary headers.
    raw = server["url"]
    url = urlsplit(raw)
    if (server.get("type", "streamable-http") not in ("streamable-http", "http")
            or set(server) - {"url", "headers", "type"}
            or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::443)?(?:/[A-Za-z0-9._~/-]*)?", raw)
            or not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}", url.hostname or "")
            or url.hostname.endswith((".localhost", ".internal", ".local"))
            or url.path.startswith("//")):
        raise ValueError("Unsupported endpoint")
    headers = server.get("headers", {})
    if not isinstance(headers, dict) or len(headers)>1 or any(
            not re.fullmatch(r"x-(?:mcp-)?toolset", k.lower())
            or not re.fullmatch(r"[\w.,-]{1,128}", v, re.ASCII) for k,v in headers.items()):
        raise ValueError("Unsupported routing headers")
    return url


def inventory(server, dial=connect):
    url = endpoint(server)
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
        status = "pending" if not baseline else ("changed" if current != baseline else "stable")
    except PermissionError:
        current, status = None, "login"
    except Exception:
        current, status = None, "unavailable"
    return dict(status=status, baseline=baseline, observed=current, checked=datetime.now(timezone.utc).isoformat())
