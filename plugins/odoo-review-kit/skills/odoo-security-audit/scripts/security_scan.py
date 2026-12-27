#!/usr/bin/env python3
"""Inventory of the attack surface of an Odoo module, as JSON: models and their access lines, record rules, HTTP
routes, RPC-callable methods, and risky code (sudo, raw SQL, eval, subprocess, outgoing requests, Markup, secrets).

Usage: security_scan.py <module_dir>

It reads files only. Every item is a lead for a human or agent review, not a verdict.
Part of odoo-review-kit by Avantgarde Systems (MIT).
"""
import ast
import csv
import json
import os
import re
import sys

SECRET = re.compile(r"(pass(word)?|secret|token|api_?key|private_?key|credential)", re.I)
RISKY = [
    ("sudo", r"\.sudo\(", "sudo(): check the user cannot reach data or actions beyond their rights"),
    ("sql", r"\.execute\(\s*(f['\"]|['\"][^'\"]*['\"]\s*(%|\.format)|[a-zA-Z_]+\s*(%|\+))",
     "SQL built from strings: use parameters or SQL()"),
    ("sql", r"\.execute\(", "raw SQL: bypasses access rights and record rules"),
    ("eval", r"\b(eval|exec)\(|safe_eval\(", "code evaluation: where does the expression come from?"),
    ("subprocess", r"\bsubprocess\.|os\.system\(|os\.popen\(", "shell/process call: check arguments are not user input"),
    ("network", r"\brequests\.(get|post|put|patch|delete|request)\(|urlopen\(|http\.client",
     "outgoing request: host from admin config only, timeout set, no secrets in URLs"),
    ("xss", r"\bMarkup\(|\|safe\b|t-raw|markupsafe", "Markup/raw HTML: user input must be escaped first"),
    ("files", r"\bopen\(|os\.path\.join\(|send_file\(|shutil\.", "file access: path must not come from user input"),
    ("crypto", r"\bmd5\(|sha1\(|random\.(random|randint|choice)\(", "weak hash or non-crypto random for security use"),
    ("compare", r"==\s*\w*(token|secret|key|signature)\b|\b(token|secret|key|signature)\w*\s*==",
     "secret compared with ==: use hmac.compare_digest"),
    ("attachment", r"['\"]public['\"]\s*:\s*True|public=True", "public attachment: readable without login"),
    ("csrf", r"csrf\s*=\s*False", "CSRF disabled: the route needs its own authentication"),
    ("cors", r"cors\s*=", "CORS enabled: check the allowed origin"),
    ("logging", r"_logger\.\w+\(.*(token|password|secret|key)", "possible secret in logs"),
]


def lit(node):
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def scan_python(path, rel, out):
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except SyntaxError as exc:
        out["errors"].append(f"{rel}: {exc}")
        return
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        attrs = {}
        for stmt in cls.body:
            if isinstance(stmt, ast.Assign):
                for t in stmt.targets:
                    if isinstance(t, ast.Name):
                        attrs[t.id] = lit(stmt.value)
        bases = {getattr(b, "attr", getattr(b, "id", "")) for b in cls.bases}
        model = attrs.get("_name") or (attrs.get("_inherit") if isinstance(attrs.get("_inherit"), str) else None)
        is_model = bool(bases & {"Model", "TransientModel", "AbstractModel"})
        is_controller = "Controller" in bases or any("Controller" in b for b in bases)
        for stmt in cls.body:
            if is_model and isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                fn = stmt.value.func
                ftype = getattr(fn, "attr", "")
                for t in stmt.targets:
                    if isinstance(t, ast.Name) and SECRET.search(t.id) and ftype in ("Char", "Text", "Binary"):
                        kw = {k.arg: lit(k.value) for k in stmt.value.keywords}
                        out["secret_fields"].append({
                            "model": model, "field": t.id, "groups": kw.get("groups"),
                            "where": f"{rel}:{stmt.lineno}",
                            "note": "readable by everyone who can read the model" if not kw.get("groups") else ""})
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decos = [d for d in stmt.decorator_list]
            route = None
            for d in decos:
                f = d.func if isinstance(d, ast.Call) else d
                name = getattr(f, "attr", getattr(f, "id", ""))
                if name == "route" and isinstance(d, ast.Call):
                    kw = {k.arg: lit(k.value) for k in d.keywords}
                    urls = lit(d.args[0]) if d.args else kw.get("route")
                    route = {"urls": urls, "auth": kw.get("auth", "user"), "type": kw.get("type", "http"),
                             "methods": kw.get("methods"), "csrf": kw.get("csrf", True),
                             "readonly": kw.get("readonly"), "function": stmt.name, "where": f"{rel}:{stmt.lineno}"}
            if route:
                out["routes"].append(route)
            elif is_model and not stmt.name.startswith("_") and model:
                api = [getattr(d.func if isinstance(d, ast.Call) else d, "attr", "") for d in decos]
                if {"onchange", "depends", "constrains", "private"} & set(api):
                    continue
                out["rpc_methods"].append({"model": model, "method": stmt.name, "where": f"{rel}:{stmt.lineno}",
                                           "decorators": [a for a in api if a]})
        if is_model and attrs.get("_name"):
            out["models"].append({"model": attrs["_name"], "where": f"{rel}:{cls.lineno}",
                                  "kind": next(iter(bases & {"Model", "TransientModel", "AbstractModel"}), "?")})
        if is_controller:
            out["controllers"].append(f"{rel}:{cls.lineno} {cls.name}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    module = sys.argv[1].rstrip("/")
    out = {"module": os.path.basename(module), "models": [], "access": [], "rules": [], "routes": [],
           "rpc_methods": [], "secret_fields": [], "controllers": [], "risky_code": [], "errors": []}
    for root, dirs, files in os.walk(module):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "i18n", "tests", "static", ".git")]
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, module)
            if name.endswith(".py"):
                scan_python(path, rel, out)
                for lineno, line in enumerate(open(path, encoding="utf-8"), 1):
                    seen = set()
                    for kind, rx, hint in RISKY:
                        if kind not in seen and re.search(rx, line):
                            seen.add(kind)
                            out["risky_code"].append({"kind": kind, "where": f"{rel}:{lineno}", "hint": hint,
                                                      "code": line.strip()[:140]})
            elif name.endswith(".csv") and name.startswith(("ir.model.access", "ir.access")):
                with open(path, encoding="utf-8") as fh:
                    for row in csv.DictReader(fh):
                        out["access"].append({k: v for k, v in row.items() if v})
            elif name.endswith(".xml"):
                text = open(path, encoding="utf-8").read()
                for m in re.finditer(r'<record[^>]+model="ir\.rule"[^>]*>(.*?)</record>', text, re.S):
                    body = m.group(1)
                    get = lambda f: (re.search(rf'name="{f}"[^>]*>(.*?)</field>|name="{f}"[^>]*eval="([^"]*)"', body, re.S) or [None, None, None])
                    g = get("groups")
                    out["rules"].append({
                        "where": f"{rel}:{text[:m.start()].count(chr(10)) + 1}",
                        "model": (re.search(r'name="model_id"[^>]*ref="([^"]+)"', body) or [None, None])[1],
                        "groups": (g[1] or g[2]) if g[0] else None,
                        "global": not g[0],
                        "domain": ((get("domain_force")[1] or get("domain_force")[2] or "").strip())[:200]})
                for lineno, line in enumerate(text.splitlines(), 1):
                    if re.search(r"t-raw|t-out=\"[^\"]*\|safe|widget=\"html\"[^>]*sanitize", line):
                        out["risky_code"].append({"kind": "xss", "where": f"{rel}:{lineno}",
                                                  "hint": "raw HTML output", "code": line.strip()[:140]})
    covered = {a.get("model_id:id", a.get("model_id/id", "")).split(".")[-1] for a in out["access"]}
    for m in out["models"]:
        m["access_lines"] = "model_" + m["model"].replace(".", "_") in covered
    json.dump(out, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
