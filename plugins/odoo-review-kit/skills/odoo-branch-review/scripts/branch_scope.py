#!/usr/bin/env python3
"""Collect the scope of an Odoo branch review as JSON: base, commits, changed modules and quick findings.

Usage: branch_scope.py [BASE]      run inside the git repository; BASE is a branch or commit (optional)

Without BASE the script picks the closest of origin/HEAD, main, master and the Odoo version branches (17.0, 18.0,
...): the candidate with the fewest commits between it and HEAD. It reads git only and changes nothing.
Part of odoo-review-kit by Avantgarde Systems (MIT).
"""
import ast
import json
import os
import re
import subprocess
import sys


def git(*args, check=True):
    res = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and res.returncode:
        sys.exit(f"git {' '.join(args)} failed: {res.stderr.strip()}")
    return res.stdout


def exists(ref):
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref + "^{commit}"],
                          capture_output=True).returncode == 0


def pick_base(arg, current):
    if arg:
        if not exists(arg):
            sys.exit(f"base {arg!r} not found")
        return arg
    cands = []
    head = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False).strip()
    if head:
        cands.append(head)
    cands += ["main", "master", "origin/main", "origin/master"]
    for ref in git("for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes").split():
        if re.fullmatch(r"(origin/)?\d+\.0", ref):
            cands.append(ref)
    best = None
    for ref in dict.fromkeys(cands):
        if ref in (current, f"origin/{current}") or not exists(ref):
            continue
        ahead = int(git("rev-list", "--count", f"{ref}..HEAD").strip())
        if best is None or ahead < best[1]:
            best = (ref, ahead)
    if not best:
        sys.exit("no base branch found: pass one, e.g. branch_scope.py 19.0")
    return best[0]


def manifest_at(ref, path):
    src = git("show", f"{ref}:{path}", check=False) if ref else (open(path).read() if os.path.exists(path) else "")
    try:
        return ast.literal_eval(src) if src else None
    except (ValueError, SyntaxError):
        return None


def stored_models(path):
    """{_name: True for classes that need access lines (Model, TransientModel), False for abstract ones}."""
    try:
        tree = ast.parse(open(path).read())
    except (OSError, SyntaxError):
        return {}
    out = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = {getattr(b, "attr", getattr(b, "id", "")) for b in node.bases}
        for stmt in node.body:
            if isinstance(stmt, ast.Assign) and any(getattr(t, "id", "") == "_name" for t in stmt.targets) \
                    and isinstance(stmt.value, ast.Constant):
                out[stmt.value.value] = bool(bases & {"Model", "TransientModel"})
    return out


def module_of(path, ref_trees):
    parts = path.split("/")
    for i in range(len(parts) - 1, 0, -1):
        cand = "/".join(parts[:i])
        if any(f"{cand}/__manifest__.py" in tree for tree in ref_trees):
            return cand
    return None


def main():
    root = git("rev-parse", "--show-toplevel").strip()
    os.chdir(root)
    current = git("rev-parse", "--abbrev-ref", "HEAD").strip()
    base = pick_base(sys.argv[1] if len(sys.argv) > 1 else None, current)
    mbase = git("merge-base", base, "HEAD").strip()
    commits = [line.split(" ", 1) for line in git("log", "--format=%h %s", f"{mbase}..HEAD").splitlines()]
    head_tree = set(git("ls-tree", "-r", "--name-only", "HEAD").splitlines())
    base_tree = set(git("ls-tree", "-r", "--name-only", mbase).splitlines())
    changed = [line.split("\t") for line in git("diff", "--name-status", "-M", mbase, "HEAD").splitlines()]
    dirty = [line[3:] for line in git("status", "--porcelain").splitlines()]

    modules = {}
    for row in changed:
        status, path = row[0][0], row[-1]
        mod = module_of(path, (head_tree, base_tree)) or "(outside modules)"
        modules.setdefault(mod, {"files": []})["files"].append(f"{status} {path}")

    findings = []

    def find(mod, kind, text):
        findings.append({"module": mod, "kind": kind, "text": text})

    for mod, info in modules.items():
        if mod.startswith("("):
            continue
        new = manifest_at(None, f"{mod}/__manifest__.py")
        old = manifest_at(mbase, f"{mod}/__manifest__.py")
        info["version_base"] = old and old.get("version")
        info["version_head"] = new and new.get("version")
        info["new_module"] = old is None
        info["deleted_module"] = new is None
        if not new:
            continue
        series = (new.get("version") or "").split(".")[0]
        info["series"] = series
        if old and old.get("version") == new.get("version"):
            find(mod, "manifest", "code changed but the manifest version was not bumped")
        for f in new.get("data", []) + new.get("demo", []):
            if not os.path.exists(f"{mod}/{f}"):
                find(mod, "manifest", f"data file listed but missing: {f}")
        diff = git("diff", "-U0", mbase, "HEAD", "--", mod)
        cur = None
        added = []
        for line in diff.splitlines():
            if line.startswith("+++ "):
                cur = line[6:] if line.startswith("+++ b/") else None
            elif line.startswith("+") and cur:
                added.append((cur, line[1:]))
        security = " ".join(open(os.path.join(mod, "security", f)).read()
                            for f in (os.listdir(os.path.join(mod, "security"))
                                      if os.path.isdir(os.path.join(mod, "security")) else [])
                            if f.endswith(".csv"))
        for path, line in added:
            if path.endswith(".py"):
                m = re.search(r"""_name\s*=\s*['"]([\w.]+)['"]""", line)
                if m and stored_models(path).get(m.group(1)) \
                        and "model_" + m.group(1).replace(".", "_") not in security:
                    find(mod, "security", f"new model {m.group(1)} has no line in security/*.csv ({path})")
                if re.search(r"""\.execute\(\s*(f['"]|['"][^'"]*['"]\s*(%|\.format))""", line):
                    find(mod, "sql", f"SQL built with string formatting: {path}: {line.strip()[:120]}")
                if re.search(r"\bsudo\(", line):
                    find(mod, "sudo", f"sudo() added, check why: {path}: {line.strip()[:120]}")
                if re.search(r"^\s*(print\(|breakpoint\(|import pdb|pdb\.set_trace)", line):
                    find(mod, "debug", f"debug code: {path}: {line.strip()[:120]}")
                if re.search(r"""auth\s*=\s*['"](none|public)['"]""", line):
                    find(mod, "route", f"public route added, check access and readonly: {path}: {line.strip()[:120]}")
        if series == "17":
            for path in {p for p, _ in added if p.endswith(".js") and "/static/src/" in p}:
                with open(path) as fh:
                    if "@odoo-module" not in fh.read(300):
                        find(mod, "js", f"Odoo 17 needs /** @odoo-module **/ at the top of {path}")
        info["has_tests"] = any(p.startswith(f"{mod}/tests/") for p in head_tree)
        info["tests_changed"] = any(f.split(" ", 1)[1].startswith(f"{mod}/tests/") for f in info["files"])

    json.dump({
        "repository": root,
        "branch": current,
        "base": base,
        "merge_base": mbase[:10],
        "commits": [{"hash": h, "subject": s} for h, s in commits],
        "uncommitted": dirty,
        "modules": modules,
        "findings": findings,
    }, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
