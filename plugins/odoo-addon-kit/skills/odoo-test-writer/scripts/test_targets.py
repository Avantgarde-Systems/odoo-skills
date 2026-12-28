#!/usr/bin/env python3
"""List what an Odoo module does that tests should cover, and which of it the tests never mention.

Usage: python3 test_targets.py <module path> [--json]

Reads the module's Python files with `ast` (stdlib only, nothing is imported or run) and lists per model:
compute methods with the fields they compute, constraints, onchanges, overrides of create/write/unlink/copy and
other inherited methods, buttons (`action_*`, `button_*`) and crons, plus HTTP routes in controllers. A target
counts as mentioned when its method name appears under tests/, or for a compute one of its fields, for a
constraint ValidationError plus one of its fields, for an onchange Form plus one of its fields. "Not mentioned" is a lead,
not proof: a test can cover a compute without naming it.
"""
import ast
import json
import os
import re
import sys

ORM_OVERRIDES = {"create", "write", "unlink", "copy", "default_get", "name_search", "_name_search", "search",
                 "_search", "read", "web_read", "action_confirm", "action_post", "button_validate"}


def dotted(node):
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    if isinstance(node, ast.Name):
        return node.id
    return ""


def literal(node):
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def class_model(cls):
    name = inherit = None
    for stmt in cls.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            key = stmt.targets[0].id
            if key == "_name":
                name = literal(stmt.value)
            elif key == "_inherit":
                inherit = literal(stmt.value)
    if isinstance(inherit, list):
        inherit = inherit[0] if len(inherit) == 1 else ", ".join(inherit)
    return name or inherit


def field_calls(cls):
    """Fields with compute=, inverse= or search=: (name, kind, method, line)."""
    out = []
    for stmt in cls.body:
        if not (isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call)):
            continue
        if not dotted(stmt.value.func).startswith("fields."):
            continue
        fname = stmt.targets[0].id if isinstance(stmt.targets[0], ast.Name) else "?"
        for kw in stmt.value.keywords:
            if kw.arg in ("compute", "inverse", "search") and isinstance(kw.value, ast.Constant):
                out.append((fname, kw.arg, kw.value.value, stmt.lineno))
    return out


def decorator_fields(fn):
    names = []
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and dotted(d.func).split(".")[-1] in ("depends", "constrains", "onchange"):
            for arg in d.args:
                value = literal(arg)
                if isinstance(value, str):
                    names.append(value.split(".")[0])
    return names


def method_kind(fn, model_is_new):
    decos = [dotted(d.func if isinstance(d, ast.Call) else d) for d in fn.decorator_list]
    if any(d.endswith("constrains") for d in decos):
        return "constraint"
    if any(d.endswith("onchange") for d in decos):
        return "onchange"
    if any(d.endswith("depends") for d in decos):
        return "compute"
    if any(d.endswith("route") for d in decos):
        return "route"
    if fn.name.startswith(("action_", "button_")):
        return "button"
    if fn.name.startswith("_cron") or "cron" in fn.name:
        return "cron"
    if fn.name in ORM_OVERRIDES or (not model_is_new and not fn.name.startswith("_compute_")):
        calls_super = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                          and isinstance(n.func.value, ast.Call) and dotted(n.func.value.func) == "super"
                          for n in ast.walk(fn))
        if calls_super:
            return "override"
    return None


def scan(module):
    targets = []
    for root, dirs, files in os.walk(module):
        dirs[:] = [d for d in dirs if d not in ("tests", "migrations", "upgrades", "__pycache__", "static")]
        for fname in sorted(files):
            if not fname.endswith(".py"):
                continue
            path = os.path.join(root, fname)
            rel = os.path.relpath(path, module)
            try:
                tree = ast.parse(open(path, encoding="utf-8").read(), path)
            except SyntaxError as exc:
                targets.append({"file": rel, "line": exc.lineno, "kind": "syntax-error", "name": str(exc)})
                continue
            for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
                model = class_model(cls) or cls.name
                is_new = any(isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name)
                             and s.targets[0].id == "_name" for s in cls.body)
                for fname_, kind, method, line in field_calls(cls):
                    targets.append({"file": rel, "line": line, "model": model, "kind": f"field-{kind}",
                                    "name": fname_, "method": method})
                for fn in [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                    kind = method_kind(fn, is_new)
                    if kind:
                        targets.append({"file": rel, "line": fn.lineno, "model": model, "kind": kind,
                                        "name": fn.name, "fields": decorator_fields(fn)})
    return targets


def test_text(module):
    chunks = []
    tests = os.path.join(module, "tests")
    for root, _dirs, files in os.walk(tests):
        for fname in files:
            if fname.endswith((".py", ".js", ".xml")):
                chunks.append(open(os.path.join(root, fname), encoding="utf-8", errors="replace").read())
    static_tests = os.path.join(module, "static", "tests")
    for root, _dirs, files in os.walk(static_tests):
        for fname in files:
            if fname.endswith(".js"):
                chunks.append(open(os.path.join(root, fname), encoding="utf-8", errors="replace").read())
    return "\n".join(chunks)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    module = argv[0].rstrip("/")
    if not os.path.isfile(os.path.join(module, "__manifest__.py")):
        print(f"{module}: no __manifest__.py, not an Odoo module")
        return 2
    targets = scan(module)
    text = test_text(module)
    def said(word):
        return isinstance(word, str) and bool(re.search(rf"\b{re.escape(word)}\b", text))

    computed = {}
    for t in targets:
        if t["kind"] == "field-compute":
            computed.setdefault((t["model"], t["method"]), []).append(t["name"])
    targets = [t for t in targets if t["kind"] != "field-compute"]
    for t in targets:
        if t["kind"] == "compute":
            # the fields this method computes, not the fields it depends on
            t["fields"] = computed.get((t["model"], t["name"]), [])
            t["mentioned"] = said(t["name"]) or any(said(f) for f in t["fields"])
        elif t["kind"] == "constraint":
            t["mentioned"] = said(t["name"]) or (said("ValidationError") and any(said(f) for f in t["fields"]))
        elif t["kind"] == "onchange":
            t["mentioned"] = said(t["name"]) or (said("Form") and any(said(f) for f in t["fields"]))
        else:
            t["mentioned"] = said(t["name"]) or said(t.get("method"))
    # compute methods named in compute= but without @api.depends
    known = {(t["model"], t["name"]) for t in targets if t["kind"] == "compute"}
    for (model, method), fields_ in computed.items():
        if (model, method) not in known:
            targets.append({"file": "?", "line": 0, "model": model, "kind": "compute", "name": method,
                            "fields": fields_, "mentioned": said(method) or any(said(f) for f in fields_)})
    if "--json" in argv:
        print(json.dumps(targets, indent=1))
        return 0
    has_tests = bool(text.strip())
    print(f"{module}: {len(targets)} targets, tests folder {'found' if has_tests else 'MISSING or empty'}")
    order = ["override", "constraint", "compute", "field-inverse", "field-search", "onchange",
             "button", "cron", "route", "syntax-error"]
    for kind in order:
        group = [t for t in targets if t["kind"] == kind]
        if not group:
            continue
        print(f"\n{kind} ({len(group)})")
        for t in group:
            mark = "  " if t["mentioned"] else "! "
            extra = f" -> {t['method']}" if t.get("method") and t["kind"].startswith("field-") else ""
            if t.get("fields"):
                extra += f"  ({', '.join(t['fields'])})"
            print(f"  {mark}{t['file']}:{t['line']}  {t.get('model', '')}  {t['name']}{extra}")
    missing = [t for t in targets if not t["mentioned"]]
    print(f"\n{len(missing)} of {len(targets)} not mentioned in tests (marked !)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
