#!/usr/bin/env python3
"""Probe each remote MCP endpoint: initialize + tools/list, no tool calls.

Writes data/probes.json: {server_name: {url, transport, status, http, auth, tools, server_info, ms, checked_at}}
status: online (tools listed) | auth (endpoint answers but needs sign-in/key) | down (no usable answer)
History of the last 14 results per server goes to data/history.json for uptime.
"""
import json, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import submitted_entry  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "data"
UA = "AgentsIndexBot/0.1 (+https://agentsindex.org/methodology)"
TIMEOUT = 12
PROTO = "2025-06-18"
PROTO_MODERN = "2026-07-28"  # stateless revision: server/discover + per-request _meta envelope, no session
_ENVELOPE = {"io.modelcontextprotocol/protocolVersion": PROTO_MODERN,
             "io.modelcontextprotocol/clientInfo": {"name": "agentsindex-probe", "version": "0.2"},
             "io.modelcontextprotocol/clientCapabilities": {}}



class _KeepPost(urllib.request.HTTPRedirectHandler):
    """Follow 307/308 for POST (urllib refuses by default), e.g. /mcp -> /mcp/; https targets only."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if code in (307, 308) and req.get_method() == "POST" and newurl.startswith("https://"):
            return urllib.request.Request(newurl, data=req.data, headers=dict(req.header_items()), method="POST")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_KeepPost)

def _post(url, body, session=None, proto=PROTO):
    headers = {"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": proto}
    if proto == PROTO_MODERN:
        headers["Mcp-Method"] = body["method"]
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with _OPENER.open(req, timeout=TIMEOUT) as r:
        raw = r.read(2_000_000).decode("utf-8", "replace")
        return r.status, r.headers.get("Mcp-Session-Id"), _parse(raw)


def _parse(raw):
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    for line in raw.splitlines():  # SSE: take the first data line that is a JSON-RPC response
        if line.startswith("data:"):
            try:
                msg = json.loads(line[5:].strip())
                if "result" in msg or "error" in msg:
                    return msg
            except ValueError:
                continue
    return None


def _tool_rows(tools):
    return [{"name": t.get("name", ""), "title": (t.get("title") or t.get("annotations", {}).get("title") or ""),
             "description": (t.get("description") or "")[:400],
             "read_only": bool(t.get("annotations", {}).get("readOnlyHint"))} for t in tools[:80]]


def _probe_modern(url):
    """2026-07-28 servers answer server/discover instead of initialize; None if this isn't one."""
    t0 = time.time()
    try:
        code, _, disc = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "server/discover",
                                    "params": {"_meta": _ENVELOPE}}, proto=PROTO_MODERN)
        res = (disc or {}).get("result") or {}
        if PROTO_MODERN not in (res.get("supportedVersions") or []):
            return None
        out = {"url": url, "transport": "streamable-http", "proto": PROTO_MODERN, "http": code,
               "ms": int((time.time() - t0) * 1000),
               "server_info": (res.get("_meta") or {}).get("io.modelcontextprotocol/serverInfo", {})}
        _, _, tl = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list",
                               "params": {"_meta": _ENVELOPE}}, proto=PROTO_MODERN)
        tools = (tl or {}).get("result", {}).get("tools")
        out["status"] = "auth" if tools is None and tl and "error" in tl else "online"
        out["tools"] = _tool_rows(tools or [])
        return out
    except Exception:  # HTTP errors included: the legacy result already recorded auth/down
        return None


def probe_http(url):
    legacy = _probe_legacy(url)
    if legacy.get("status") != "down":
        return legacy
    return _probe_modern(url) or legacy


def _probe_legacy(url):
    out = {"url": url, "transport": "streamable-http"}
    t0 = time.time()
    try:
        code, sid, init = _post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": PROTO, "capabilities": {}, "clientInfo": {"name": "agentsindex-probe", "version": "0.1"}}})
        out["http"] = code
        out["ms"] = int((time.time() - t0) * 1000)
        if not init or "result" not in init:
            out["status"] = "down"
            return out
        out["server_info"] = init["result"].get("serverInfo", {})
        try:
            _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
        except Exception:
            pass
        _, _, tl = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid)
        tools = (tl or {}).get("result", {}).get("tools")
        if tools is None:
            out["status"] = "auth" if tl and "error" in tl else "online"
            out["tools"] = []
        else:
            out["status"] = "online"
            out["tools"] = _tool_rows(tools)
        return out
    except urllib.error.HTTPError as e:
        out["http"] = e.code
        out["ms"] = int((time.time() - t0) * 1000)
        www = e.headers.get("WWW-Authenticate", "") or ""
        if e.code in (401, 403):
            out["status"] = "auth"
            out["auth"] = "oauth" if "resource_metadata" in www or "Bearer" in www else "key"
        else:
            out["status"] = "down"
        return out
    except Exception as e:
        out["status"] = "down"
        out["error"] = type(e).__name__
        return out


def probe_sse(url):
    out = {"url": url, "transport": "sse"}
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/event-stream"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            out["http"] = r.status
            r.read(64)
            out["status"] = "online" if r.status == 200 else "down"
    except urllib.error.HTTPError as e:
        out["http"] = e.code
        out["status"] = "auth" if e.code in (401, 403) else "down"
    except Exception as e:
        out["status"] = "down"
        out["error"] = type(e).__name__
    out["ms"] = int((time.time() - t0) * 1000)
    out["tools"] = []
    return out


def probe_server(s):
    best = None
    for rem in (s.get("remotes") or [])[:3]:
        url = rem.get("url", "")
        if not url.startswith("https://") or "{" in url:
            continue
        res = probe_sse(url) if rem.get("type") == "sse" else probe_http(url)
        rank = {"online": 3, "auth": 2, "down": 1}[res["status"]]
        if not best or rank > best[0]:
            best = (rank, res)
        if rank == 3:
            break
    if not best:
        return s["name"], None
    res = best[1]
    res["checked_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return s["name"], res


MIN_ANSWER_RATIO = 0.5  # vs the previous run


def looks_sane(results):
    """A run where most endpoints suddenly stop answering is our network, not theirs.

    12-04 a run during a local network outage marked 52k of 56k endpoints down and that went into
    everyone's uptime. Keep yesterday's probes and history instead and let daily.sh stop before deploy.
    """
    prev_path = ROOT / "probes.json"
    prev = json.loads(prev_path.read_text()) if prev_path.exists() else {}
    answered = sum(1 for r in results.values() if r["status"] in ("online", "auth"))
    before = sum(1 for r in prev.values() if r.get("status") in ("online", "auth"))
    if before and answered < MIN_ANSWER_RATIO * before:
        print(f"probe run rejected: {answered} endpoints answered vs {before} last run; keeping old data", file=sys.stderr)
        return False
    return True


def main():
    submitted = [submitted_entry(x) for x in json.loads((ROOT.parent / "submitted.json").read_text())]
    servers = [s for s in json.loads((ROOT / "registry.json").read_text()) + submitted if s.get("remotes")]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    if limit:
        servers = servers[:limit]
    results = {}
    with ThreadPoolExecutor(max_workers=96) as ex:
        for i, (name, res) in enumerate(ex.map(probe_server, servers), 1):
            if res:
                results[name] = res
            if i % 500 == 0:
                print(f"{i}/{len(servers)}", file=sys.stderr, flush=True)
    if limit is None and not looks_sane(results):
        sys.exit(1)
    (ROOT / "probes.json").write_text(json.dumps(results, ensure_ascii=False))
    hist_path = ROOT / "history.json"
    hist = json.loads(hist_path.read_text()) if hist_path.exists() else {}
    for name, r in results.items():
        hist[name] = (hist.get(name, []) + [[r["checked_at"], r["status"]]])[-14:]
    hist_path.write_text(json.dumps(hist))
    from collections import Counter
    print(Counter(r["status"] for r in results.values()), "of", len(servers))


if __name__ == "__main__":
    main()
