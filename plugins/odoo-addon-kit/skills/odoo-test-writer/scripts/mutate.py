#!/usr/bin/env python3
"""Check that a module's tests catch bugs: change one small thing in the code, run the tests, put it back.

Usage:
  python3 mutate.py <module path> --list [--files models/a.py ...]
  python3 mutate.py <module path> --run "<test command>" [--files ...] [--max 30] [--timeout 900]

Each mutant changes one spot inside a function body: == <-> !=, < <-> >=, > <-> <=, in <-> not in,
is <-> is not, and <-> or, True <-> False, `not x` -> `x`, + <-> -, * <-> /, an integer n -> n + 1.
The test command runs once without changes first (it must pass), then once per mutant. A mutant is "caught"
when the command exits non-zero or Odoo prints "N failed, M error(s) of T tests" with N or M above 0; it
"survived" when the tests still pass (T above 0): that spot has no test that notices a bug there. Files are always restored, also on Ctrl+C.

The rewritten file is produced by ast.unparse: comments and formatting differ while a mutant runs, the code
is the same apart from the one change. Run it on a clean git tree, and check `git status` afterwards.
"""
import argparse
import ast
import copy
import os
import re
import signal
import subprocess
import sys
import time

SWAP_CMP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
            ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
SWAP_BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
RESULT_RE = re.compile(r"(\d+) failed, (\d+) error\(s\) of (\d+) tests")


def module_files(module, only):
    if only:
        return [os.path.join(module, f) for f in only]
    out = []
    for root, dirs, files in os.walk(module):
        dirs[:] = sorted(d for d in dirs if d not in ("tests", "migrations", "upgrades", "__pycache__", "static"))
        for f in sorted(files):
            if f.endswith(".py") and f not in ("__init__.py", "__manifest__.py"):
                out.append(os.path.join(root, f))
    return out


class Sites(ast.NodeVisitor):
    """Collect mutation sites, only inside function bodies (not decorators, field definitions or defaults)."""

    def __init__(self):
        self.sites = []
        self.depth = 0

    def visit_FunctionDef(self, node):
        self.depth += 1
        for stmt in node.body:
            self.visit(stmt)
        self.depth -= 1

    visit_AsyncFunctionDef = visit_FunctionDef

    def add(self, node, kind):
        if self.depth:
            self.sites.append((node, kind))

    def visit_Compare(self, node):
        for i, op in enumerate(node.ops):
            if type(op) in SWAP_CMP:
                self.add(node, ("cmp", i))
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        self.add(node, ("bool",))
        self.generic_visit(node)

    def visit_UnaryOp(self, node):
        if isinstance(node.op, ast.Not):
            self.add(node, ("not",))
        self.generic_visit(node)

    def visit_BinOp(self, node):
        if type(node.op) in SWAP_BIN and not isinstance(node.left, ast.Constant | ast.JoinedStr):
            self.add(node, ("bin",))  # skips "text %s" % x style formatting
        self.generic_visit(node)

    def visit_Constant(self, node):
        if node.value is True or node.value is False:
            self.add(node, ("bool_const",))
        elif type(node.value) is int:
            self.add(node, ("int",))


def mutate_node(node, kind):
    """Return (before, after) source snippets after changing node in place."""
    before = ast.unparse(node)
    if kind[0] == "cmp":
        node.ops[kind[1]] = SWAP_CMP[type(node.ops[kind[1]])]()
    elif kind[0] == "bool":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind[0] == "bin":
        node.op = SWAP_BIN[type(node.op)]()
    elif kind[0] == "bool_const":
        node.value = not node.value
    elif kind[0] == "int":
        node.value = node.value + 1
    return before, ast.unparse(node)


def mutants(files):
    out = []
    for path in files:
        source = open(path, encoding="utf-8").read()
        tree = ast.parse(source, path)
        finder = Sites()
        finder.visit(tree)
        for index, (node, kind) in enumerate(finder.sites):
            out.append((path, index, kind, node.lineno))
    return out


def build(path, index):
    source = open(path, encoding="utf-8").read()
    tree = ast.parse(source, path)
    finder = Sites()
    finder.visit(tree)
    node, kind = finder.sites[index]
    if kind[0] == "not":
        before = ast.unparse(node)
        operand = node.operand
        for parent in ast.walk(tree):
            for field, value in ast.iter_fields(parent):
                if value is node:
                    setattr(parent, field, operand)
                elif isinstance(value, list):
                    for i, item in enumerate(value):
                        if item is node:
                            value[i] = operand
        after = ast.unparse(operand)
    else:
        before, after = mutate_node(node, kind)
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n", before, after, node.lineno


def run(command, timeout):
    start = time.time()
    try:
        proc = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", time.time() - start, ""
    output = proc.stdout + proc.stderr
    counts = [(int(a), int(b), int(c)) for a, b, c in RESULT_RE.findall(output)]
    failed = any(a or b for a, b, _c in counts)
    if proc.returncode != 0 or failed:
        return "caught", time.time() - start, output
    if not counts or not any(c for _a, _b, c in counts):
        return "no-result", time.time() - start, output  # no result line, or "of 0 tests": nothing ran
    return "survived", time.time() - start, output


def spread(items, limit):
    if not limit or len(items) <= limit:
        return items
    step = len(items) / limit
    return [items[int(i * step)] for i in range(limit)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("module")
    parser.add_argument("--run", help="shell command that runs the module's tests")
    parser.add_argument("--list", action="store_true", help="only list the mutation spots")
    parser.add_argument("--files", nargs="*", help="files relative to the module (default: all but tests)")
    parser.add_argument("--max", type=int, default=30, help="at most this many mutants, spread over the code")
    parser.add_argument("--timeout", type=int, default=900, help="seconds per test run")
    args = parser.parse_args()
    module = args.module.rstrip("/")
    if not os.path.isfile(os.path.join(module, "__manifest__.py")):
        sys.exit(f"{module}: no __manifest__.py, not an Odoo module")
    files = module_files(module, args.files)
    found = mutants(files)
    chosen = spread(found, args.max)
    if args.list or not args.run:
        for path, index, kind, line in found:
            _src, before, after, _ = build(path, index)
            print(f"{os.path.relpath(path, module)}:{line}  {before}  ->  {after}")
        print(f"{len(found)} spots; --max {args.max} would run {len(chosen)}")
        return 0

    originals = {path: open(path, encoding="utf-8").read() for path in files}

    def restore(*_):
        for path, text in originals.items():
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)

    def stop(signum, _frame):
        restore()
        sys.exit(128 + signum)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    print(f"baseline: {args.run}")
    state, seconds, output = run(args.run, args.timeout)
    if state != "survived":
        if state == "no-result":
            print("baseline ran no tests: check --test-tags and that tests/__init__.py imports the test files.")
        print(f"baseline is not green ({state}, {seconds:.0f} s): fix the tests first.")
        print("\n".join(output.splitlines()[-15:]))
        return 2
    print(f"baseline green in {seconds:.0f} s; {len(chosen)} of {len(found)} mutants")
    results = []
    try:
        for number, (path, index, kind, line) in enumerate(chosen, 1):
            text, before, after, line = build(path, index)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            try:
                state, seconds, _output = run(args.run, args.timeout)
            finally:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(originals[path])
            rel = os.path.relpath(path, module)
            results.append((state, rel, line, before, after))
            print(f"[{number}/{len(chosen)}] {state:9} {rel}:{line}  {before}  ->  {after}  ({seconds:.0f} s)",
                  flush=True)
    finally:
        restore()
    caught = sum(1 for r in results if r[0] in ("caught", "timeout"))
    print(f"\ncaught {caught} of {len(results)} mutants")
    survivors = [r for r in results if r[0] in ("survived", "no-result")]
    if survivors:
        print("not caught (add or sharpen a test for each, or accept it as harmless):")
        for state, rel, line, before, after in survivors:
            note = "" if state == "survived" else "  [no test result line: check the command]"
            print(f"  {rel}:{line}  {before}  ->  {after}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
