#!/usr/bin/env python3
"""Check what an Odoo server exposes over HTTP(S): database manager, database list, version, TLS redirect,
security headers. Only harmless GET/POST requests to public information endpoints; no login, no attack.

Usage: http_probe.py <base URL>        e.g. http_probe.py https://erp.example.com

Use it only on servers you run or may test. Part of odoo-devops-kit by Avantgarde Systems (MIT).
"""
import json
import ssl
import sys
import urllib.error
import urllib.request

UA = "odoo-server-audit (https://github.com/Avantgarde-Systems/odoo-skills)"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, data=None, follow=True):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(
        {"Content-Type": "application/json"} if data else {})})
    opener = urllib.request.build_opener(*(() if follow else (NoRedirect,)))
    try:
        with opener.open(req, timeout=15) as res:
            return res.status, dict(res.headers), res.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read(20000).decode("utf-8", "replace")
    except (urllib.error.URLError, ssl.SSLError, TimeoutError, OSError) as exc:
        return None, {}, str(exc)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    base = sys.argv[1].rstrip("/")
    out = []
    add = lambda level, msg: out.append((level, msg))

    status, headers, body = fetch(base + "/web/login")
    if status is None:
        sys.exit(f"cannot reach {base}: {body}")
    add("INFO", f"/web/login answers {status}")

    if base.startswith("https://"):
        plain = "http://" + base[len("https://"):]
        s, h, b = fetch(plain + "/web/login", follow=False)
        if s in (301, 302, 307, 308) and h.get("Location", "").startswith("https://"):
            add("OK", "http redirects to https")
        elif s is None:
            add("OK", "plain http is not reachable")
        else:
            add("MEDIUM", f"plain http answers {s} without redirecting to https")
        hsts = headers.get("Strict-Transport-Security")
        add("OK" if hsts else "LOW", f"Strict-Transport-Security: {hsts or 'missing'}")
    else:
        add("HIGH", "no HTTPS: passwords and session cookies travel in clear text")

    for path, what in (("/web/database/manager", "database manager"), ("/web/database/selector", "database list")):
        s, _, b = fetch(base + path)
        if s == 200 and ("database" in b.lower()):
            add("HIGH", f"{what} is public ({path}): set list_db = False and restrict it in the proxy")
        else:
            add("OK", f"{what} not available ({path} -> {s})")

    s, _, b = fetch(base + "/web/database/list", data=json.dumps(
        {"jsonrpc": "2.0", "method": "call", "params": {}}).encode())
    try:
        res = json.loads(b)
        if isinstance(res.get("result"), list):
            add("HIGH", f"database names are listed: {len(res['result'])} database(s)")
        else:
            add("OK", "database names are not listed")
    except ValueError:
        add("OK", f"database list endpoint not available ({s})")

    s, _, b = fetch(base + "/web/webclient/version_info", data=json.dumps(
        {"jsonrpc": "2.0", "method": "call", "params": {}}).encode())
    try:
        ver = json.loads(b).get("result", {}).get("server_version")
        add("INFO", f"Odoo version shown to anonymous visitors: {ver}" if ver else "version not shown")
    except ValueError:
        add("INFO", "version endpoint not available")

    server = headers.get("Server", "")
    if any(ch.isdigit() for ch in server):
        add("LOW", f"Server header shows a version: {server} (server_tokens off in nginx)")
    for h, level in (("X-Content-Type-Options", "LOW"), ("Content-Security-Policy", "INFO")):
        if h not in headers:
            add(level, f"{h} missing")
    cookie = headers.get("Set-Cookie", "")
    if "session_id" in cookie and base.startswith("https://") and "secure" not in cookie.lower():
        add("MEDIUM", "session cookie without Secure flag (proxy_mode / x-forwarded-proto missing?)")

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3, "OK": 4}
    for level, msg in sorted(out, key=lambda x: order[x[0]]):
        print(f"{level:6} {msg}")


if __name__ == "__main__":
    main()
