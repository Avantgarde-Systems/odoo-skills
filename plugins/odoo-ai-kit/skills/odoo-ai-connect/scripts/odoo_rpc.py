#!/usr/bin/env python3
"""Small, read-only-by-default client for an Odoo 17-20 database (standard library only).

Credentials come from the environment or an env file, never from the command line:
    ODOO_URL=https://erp.example.com  ODOO_DB=prod  ODOO_LOGIN=ai.reader@example.com  ODOO_API_KEY=...

Usage:
    odoo_rpc.py [--env .env.odoo] check
    odoo_rpc.py models [text]                      models whose name or technical name contains text
    odoo_rpc.py fields <model> [text]              fields with type, relation, required, readonly
    odoo_rpc.py count <model> [domain]
    odoo_rpc.py search <model> [domain] [--fields a,b] [--limit 20] [--order "date desc"] [--offset 0]
    odoo_rpc.py read <model> <id,id> [--fields a,b]
    odoo_rpc.py group <model> [domain] --by field[:month] [--sum amount_total] [--limit 50]
    odoo_rpc.py call <model> <method> '<json kwargs>' [--ids 1,2] --allow-write

Domains are JSON or Python-like lists: '[["state", "=", "sale"]]'. Odoo 19-20 use the JSON-2 API
(/json/2, bearer API key); 17-18 use /jsonrpc. Write methods run only with --allow-write.
Part of odoo-ai-kit by Avantgarde Systems (MIT).
"""
import argparse
import ast
import json
import os
import sys
import urllib.error
import urllib.request

READ_METHODS = {"search_read", "read", "search_count", "search", "fields_get", "name_search", "read_group",
                "formatted_read_group", "default_get", "check_access_rights", "has_access", "name_get"}


def load_env(path):
    if path and os.path.isfile(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    cfg = {k: os.environ.get(f"ODOO_{k.upper()}", "") for k in ("url", "db", "login", "api_key")}
    missing = [f"ODOO_{k.upper()}" for k in ("url", "db", "api_key") if not cfg[k]]
    if missing:
        sys.exit(f"missing settings: {', '.join(missing)} (environment or --env file)")
    cfg["url"] = cfg["url"].rstrip("/")
    return cfg


def post(url, payload, headers=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read() or b"null")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(body)
            msg = err.get("message") or err.get("error", {}).get("data", {}).get("message") or body
        except ValueError:
            msg = body[:500]
        sys.exit(f"HTTP {exc.code}: {msg}")
    except urllib.error.URLError as exc:
        sys.exit(f"cannot reach {url}: {exc.reason}")


class Odoo:
    def __init__(self, cfg):
        self.cfg = cfg
        info = post(cfg["url"] + "/web/webclient/version_info", {"jsonrpc": "2.0", "method": "call", "params": {}})
        info = (info or {}).get("result") or {}
        self.version = info.get("server_version", "?")
        self.major = int(str(info.get("server_version_info", [0])[0]).split("~")[-1] or 0) \
            if info.get("server_version_info") else 0
        self.uid = None

    def _jsonrpc(self, service, method, *args):
        res = post(self.cfg["url"] + "/jsonrpc", {"jsonrpc": "2.0", "method": "call",
                                                   "params": {"service": service, "method": method, "args": args}})
        if res.get("error"):
            data = res["error"].get("data", {})
            sys.exit(f"Odoo error: {data.get('name', '')}: {data.get('message') or res['error'].get('message')}")
        return res["result"]

    def call(self, model, method, ids=None, **kwargs):
        if self.major >= 19:
            body = dict(kwargs)
            if ids:
                body["ids"] = ids
            return post(f"{self.cfg['url']}/json/2/{model}/{method}", body, {
                "Authorization": f"bearer {self.cfg['api_key']}", "X-Odoo-Database": self.cfg["db"]})
        if self.uid is None:
            if not self.cfg["login"]:
                sys.exit("Odoo 17-18 needs ODOO_LOGIN as well")
            self.uid = self._jsonrpc("common", "authenticate", self.cfg["db"], self.cfg["login"],
                                     self.cfg["api_key"], {})
            if not self.uid:
                sys.exit("authentication failed: check ODOO_DB, ODOO_LOGIN and ODOO_API_KEY")
        args = [ids] if ids is not None else []
        return self._jsonrpc("object", "execute_kw", self.cfg["db"], self.uid, self.cfg["api_key"],
                             model, method, args, kwargs)


def domain(text):
    if not text:
        return []
    try:
        return json.loads(text)
    except ValueError:
        return ast.literal_eval(text)


def show(data):
    print(json.dumps(data, indent=1, ensure_ascii=False, default=str))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", default=os.environ.get("ODOO_ENV_FILE", ".env.odoo"))
    ap.add_argument("command", choices=["check", "models", "fields", "count", "search", "read", "group", "call"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--fields")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--order")
    ap.add_argument("--by")
    ap.add_argument("--sum")
    ap.add_argument("--ids")
    ap.add_argument("--allow-write", action="store_true")
    a = ap.parse_args()
    odoo = Odoo(load_env(a.env))
    fields = a.fields.split(",") if a.fields else None
    arg = a.args + [None, None, None]

    if a.command == "check":
        me = odoo.call("res.users", "search_read", domain=[["login", "=", odoo.cfg["login"]]] if odoo.cfg["login"]
                       else [], fields=["name", "login"], limit=1) if odoo.major < 19 else \
            odoo.call("res.users", "context_get")
        print(f"Odoo {odoo.version} at {odoo.cfg['url']}, database {odoo.cfg['db']}: connected")
        if odoo.major >= 19:
            print(f"user language {me.get('lang')}, timezone {me.get('tz')}")
        else:
            print(f"user {me[0]['name'] if me else '?'}")
    elif a.command == "models":
        dom = ["|", ["model", "ilike", arg[0]], ["name", "ilike", arg[0]]] if arg[0] else []
        show(odoo.call("ir.model", "search_read", domain=dom, fields=["model", "name"], limit=a.limit or 200,
                       order="model"))
    elif a.command == "fields":
        res = odoo.call(arg[0], "fields_get", attributes=["string", "type", "relation", "required", "readonly",
                                                          "store", "selection"])
        rows = {k: v for k, v in sorted(res.items()) if not arg[1] or arg[1].lower() in (k + v["string"]).lower()}
        show(rows)
    elif a.command == "count":
        print(odoo.call(arg[0], "search_count", domain=domain(arg[1])))
    elif a.command == "search":
        kw = {"domain": domain(arg[1]), "fields": fields or ["display_name"], "limit": a.limit, "offset": a.offset}
        if a.order:
            kw["order"] = a.order
        show(odoo.call(arg[0], "search_read", **kw))
    elif a.command == "read":
        show(odoo.call(arg[0], "read", ids=[int(x) for x in arg[1].split(",")], fields=fields or ["display_name"]))
    elif a.command == "group":
        if not a.by:
            sys.exit("--by is required")
        by = a.by.split(",")
        sums = a.sum.split(",") if a.sum else []
        if odoo.major >= 19:
            show(odoo.call(arg[0], "formatted_read_group", domain=domain(arg[1]), groupby=by,
                           aggregates=["__count"] + [f"{s}:sum" for s in sums], limit=a.limit))
        else:
            show(odoo.call(arg[0], "read_group", domain=domain(arg[1]), fields=[f"{s}:sum" for s in sums] or ["__count"],
                           groupby=by, limit=a.limit, lazy=False))
    elif a.command == "call":
        model, method = arg[0], arg[1]
        if method not in READ_METHODS and not a.allow_write:
            sys.exit(f"{method} may change data: it runs only with --allow-write, after the user approved it")
        kwargs = json.loads(arg[2]) if arg[2] else {}
        ids = [int(x) for x in a.ids.split(",")] if a.ids else None
        show(odoo.call(model, method, ids=ids, **kwargs))


if __name__ == "__main__":
    main()
