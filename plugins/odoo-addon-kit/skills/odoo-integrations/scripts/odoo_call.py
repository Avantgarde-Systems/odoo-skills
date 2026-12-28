#!/usr/bin/env python3
"""Call a model method of an Odoo 17-20 server from outside, standard library only.

  ODOO_API_KEY=... python3 odoo_call.py --url https://erp.example.com --db prod --login bot@example.com \\
      res.partner search_read --kw '{"domain": [["is_company", "=", true]], "fields": ["name"], "limit": 5}'
  ... res.partner read --ids 7,8 --kw '{"fields": ["name", "email"]}'
  ... res.partner write --ids 7 --kw '{"vals": {"phone": "+1 555 0100"}}'

Uses JSON-2 (POST /json/2/<model>/<method>, Odoo 19+) and falls back to JSON-RPC (/jsonrpc, every version, deprecated
since 19) when the server has no JSON-2 or with --api jsonrpc. The API key comes from the environment variable
ODOO_API_KEY (or the one named by --key-env), never from the command line. Arguments are named (--kw) in both cases:
JSON-2 accepts only named arguments. Prints the result as JSON; exit 1 with the server's message on error.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request


class OdooError(Exception):
    pass


def post(url, payload, headers=None, timeout=60):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, body[:500]


def call_json2(base, db, key, model, method, ids, kw):
    payload = dict(kw)
    if ids:
        payload["ids"] = ids
    status, data = post(f"{base}/json/2/{model}/{method}", payload,
                        {"Authorization": f"bearer {key}", "X-Odoo-Database": db})
    if status == 200:
        return data
    if status == 404 and not isinstance(data, dict):
        raise LookupError("no JSON-2 on this server")  # HTML 404 page: Odoo 17/18
    message = data.get("message") if isinstance(data, dict) else data
    raise OdooError(f"JSON-2 {status}: {message}")


def call_jsonrpc(base, db, login, key, model, method, ids, kw):
    def rpc(service, method_name, *args):
        status, data = post(f"{base}/jsonrpc", {"jsonrpc": "2.0", "method": "call", "id": 1, "params": {
            "service": service, "method": method_name, "args": list(args)}})
        if status != 200 or not isinstance(data, dict):
            raise OdooError(f"JSON-RPC HTTP {status}: {data}")
        if data.get("error"):
            error = data["error"]
            raise OdooError(f"JSON-RPC: {error.get('data', {}).get('message') or error.get('message')}")
        return data["result"]

    uid = rpc("common", "authenticate", db, login, key, {})
    if not uid:
        raise OdooError("JSON-RPC: login or API key refused")
    return rpc("object", "execute_kw", db, uid, key, model, method, [ids] if ids else [], kw)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", required=True, help="Odoo address, e.g. https://erp.example.com")
    parser.add_argument("--db", required=True)
    parser.add_argument("--login", help="needed for JSON-RPC (Odoo 17/18)")
    parser.add_argument("--key-env", default="ODOO_API_KEY", help="environment variable that holds the API key")
    parser.add_argument("--api", choices=["auto", "json2", "jsonrpc"], default="auto")
    parser.add_argument("model")
    parser.add_argument("method")
    parser.add_argument("--ids", default="", help="comma-separated record ids for record methods")
    parser.add_argument("--kw", default="{}", help="named arguments as a JSON object")
    args = parser.parse_args()
    key = os.environ.get(args.key_env)
    if not key:
        sys.exit(f"set the API key in the environment variable {args.key_env}")
    base = args.url.rstrip("/")
    ids = [int(i) for i in args.ids.split(",") if i.strip()]
    kw = json.loads(args.kw)
    try:
        if args.api in ("auto", "json2"):
            try:
                result = call_json2(base, args.db, key, args.model, args.method, ids, kw)
            except LookupError:
                if args.api == "json2":
                    raise OdooError("this server has no JSON-2 endpoint (Odoo 17/18): use --api jsonrpc")
                result = None
                args.api = "jsonrpc"
        if args.api == "jsonrpc":
            if not args.login:
                raise OdooError("JSON-RPC needs --login")
            result = call_jsonrpc(base, args.db, args.login, key, args.model, args.method, ids, kw)
    except (OdooError, urllib.error.URLError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
