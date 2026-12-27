#!/usr/bin/env python3
"""Find common performance traps in an Odoo 17-20 module's Python code (static, standard library only).

Usage: perf_scan.py <module or addons path> [--json]

Reports file:line with a hint for:
- ORM queries or writes inside loops over records (search, search_count, read_group, create, write, unlink, browse, read,
  env.cr.execute) - the N+1 pattern;
- len(search(...)) instead of search_count; search([]) without a limit followed by filtered();
- stored computed fields whose compute method has no @api.depends;
- Many2one fields without an index whose model has a One2many pointing at them (slow lookups and deletes).
It reads files only. Hints are leads, not verdicts: check each in context.
Part of odoo-addon-kit by Avantgarde Systems (MIT).
"""
import ast
import json
import os
import sys

QUERY = {"search", "search_count", "search_read", "read_group", "_read_group", "formatted_read_group", "browse",
         "read", "create", "write", "unlink", "search_fetch", "name_search", "exists", "execute", "copy"}


def call_name(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)


def recordset_like(node):
    """Rough test that a call is on the ORM: self..., env[...]..., records..., not dict/list methods."""
    f = node.func
    if not isinstance(f, ast.Attribute):
        return False
    base = f.value
    while isinstance(base, (ast.Attribute, ast.Call, ast.Subscript)):
        if isinstance(base, ast.Subscript) and isinstance(base.value, ast.Attribute) and base.value.attr == "env":
            return True
        if isinstance(base, ast.Attribute) and base.attr in ("env", "cr"):
            return True
        base = base.func if isinstance(base, ast.Call) else base.value
    return isinstance(base, ast.Name) and base.id in ("self", "rec", "record", "records", "line", "lines", "order",
                                                      "move", "partner", "product", "Model", "model")


class Scan(ast.NodeVisitor):
    def __init__(self, path, out):
        self.path, self.out, self.loop = path, out, 0
        self.fn = None

    def add(self, node, kind, hint):
        self.out.append({"where": f"{self.path}:{node.lineno}", "kind": kind, "hint": hint,
                         "function": self.fn})

    def visit_FunctionDef(self, node):
        prev, self.fn = self.fn, node.name
        self.generic_visit(node)
        self.fn = prev

    @staticmethod
    def over_records(it):
        """Loops over a recordset: self, x_ids / x_id paths, search/filtered/mapped/browse/sorted results."""
        if isinstance(it, ast.Name):
            return it.id in ("self", "records", "recs", "lines", "orders", "moves", "partners", "products")
        if isinstance(it, ast.Attribute):
            return it.attr.endswith(("_ids", "_id")) or it.attr in ("lines",)
        if isinstance(it, ast.Call):
            n = call_name(it)
            return n in ("search", "filtered", "mapped", "browse", "sorted", "with_context", "sudo", "with_company")
        return False

    def _loop(self, node):
        its = [node.iter] if isinstance(node, ast.For) else [g.iter for g in getattr(node, "generators", [])]
        rec = any(self.over_records(i) for i in its)
        self.loop += rec
        self.generic_visit(node)
        self.loop -= rec

    visit_For = visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _loop

    def visit_Call(self, node):
        name = call_name(node)
        if self.loop and name in QUERY and recordset_like(node):
            what = "SQL query" if name == "execute" else f".{name}()"
            kind = "query-in-compute-loop" if (self.fn or "").startswith(("_compute", "_inverse", "_search")) \
                else "query-in-loop"
            self.add(node, kind, f"{what} inside a loop: one query per iteration; collect ids/values "
                     "first and do one search/read_group/create(list)/write on the whole set")
        if name == "len" and node.args and isinstance(node.args[0], ast.Call) and call_name(node.args[0]) == "search":
            self.add(node, "len-search", "len(search(...)): use search_count(...)")
        if name == "filtered" and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Call) \
                and call_name(node.func.value) == "search":
            inner = node.func.value
            if not any(k.arg == "limit" for k in inner.keywords):
                self.add(node, "search-filtered", "search(...).filtered(...): put the condition into the domain "
                         "so the database filters, instead of loading every record")
        self.generic_visit(node)


def model_info(tree):
    """Per class: model name, fields (name -> (type, kwargs)), methods with decorators."""
    out = []
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        name, inherit, fields, methods = None, None, {}, {}
        for st in cls.body:
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                t = st.targets[0].id
                if t in ("_name", "_inherit") and isinstance(st.value, ast.Constant):
                    if t == "_name":
                        name = st.value.value
                    else:
                        inherit = st.value.value
                v = st.value
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and \
                        isinstance(v.func.value, ast.Name) and v.func.value.id == "fields":
                    kw = {k.arg: k.value for k in v.keywords if k.arg}
                    fields[t] = (v.func.attr, kw, v.args, st.lineno)
            if isinstance(st, ast.FunctionDef):
                decos = []
                for d in st.decorator_list:
                    target = d.func if isinstance(d, ast.Call) else d
                    decos.append(target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", ""))
                methods[st.name] = decos
        transient = any(getattr(b, "attr", getattr(b, "id", "")) == "TransientModel" for b in cls.bases)
        if not transient:
            out.append((name or inherit, fields, methods))
    return out


def const(node):
    return node.value if isinstance(node, ast.Constant) else None


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    out, models = [], []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("tests", "migrations", "__pycache__", "node_modules", ".git")]
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            try:
                tree = ast.parse(open(path, encoding="utf-8").read(), path)
            except SyntaxError as exc:
                out.append({"where": f"{path}:{exc.lineno}", "kind": "syntax", "hint": str(exc), "function": None})
                continue
            Scan(os.path.relpath(path, root), out).visit(tree)
            for model, fields, methods in model_info(tree):
                models.append((os.path.relpath(path, root), model, fields, methods))
    inverse = {}
    for path, model, fields, methods in models:
        for fname, (ftype, kw, args, line) in fields.items():
            if ftype == "One2many":
                comodel = const(args[0]) if args else const(kw.get("comodel_name"))
                inv = const(args[1]) if len(args) > 1 else const(kw.get("inverse_name"))
                if comodel and inv:
                    inverse.setdefault((comodel, inv), []).append(f"{model}.{fname}")
            compute = const(kw.get("compute"))
            if compute and const(kw.get("store")) and compute in methods and "depends" not in methods[compute]:
                out.append({"where": f"{path}:{line}", "kind": "compute-no-depends", "function": compute,
                            "hint": f"stored compute {fname} -> {compute}() has no @api.depends: it is computed once "
                                    "and never recomputed, or recomputed for every record on update"})
    for path, model, fields, methods in models:
        for fname, (ftype, kw, args, line) in fields.items():
            if ftype == "Many2one" and (model, fname) in inverse and not kw.get("index"):
                out.append({"where": f"{path}:{line}", "kind": "m2o-no-index", "function": None,
                            "hint": f"{model}.{fname} is the inverse of {', '.join(inverse[(model, fname)])} but has "
                                    "no index: add index=True (reading the one2many and deleting parents scan the table)"})
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return
    for row in sorted(out, key=lambda r: (r["kind"], r["where"])):
        fn = f" in {row['function']}()" if row["function"] else ""
        print(f"{row['where']}{fn}: [{row['kind']}] {row['hint']}")
    print(f"\n{len(out)} hints")


if __name__ == "__main__":
    main()
