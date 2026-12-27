#!/usr/bin/env python3
"""Check every module of an Odoo version branch before it goes to the Odoo Apps store (standard library only).

Usage: store_check.py <branch folder> [--base origin/19.0] [--series 19.0] [--only mod1,mod2] [--json]

Per module: manifest keys and values, version series and bump against --base (git), data files, images and icon
size, and the description page static/description/index.html against the store's rules (allowed links, no
scripts, CSS that the sanitizer drops, local images, ASCII text). Exit 1 on errors.
Part of odoo-addon-kit by Avantgarde Systems (MIT).
"""
import argparse
import ast
import json
import os
import re
import struct
import subprocess
import sys
from html.parser import HTMLParser

LICENSES = {"LGPL-3", "GPL-2", "GPL-2 or later", "GPL-3", "GPL-3 or later", "AGPL-3", "OEEL-1", "OPL-1",
            "Other OSI approved licence", "Other proprietary"}
PAID_LICENSES = {"OPL-1", "Other proprietary"}
BAD_CSS = [(re.compile(r"(^|;)\s*background\s*:", re.I), "the background: shorthand (use background-color)"),
           (re.compile(r"gradient\(", re.I), "gradients"),
           (re.compile(r"box-shadow", re.I), "box-shadow"),
           (re.compile(r"(^|;)\s*overflow", re.I), "overflow"),
           (re.compile(r"(^|;)\s*border-left\s*:", re.I), "the border-left: shorthand"),
           (re.compile(r"position\s*:\s*(fixed|absolute|sticky)", re.I), "fixed/absolute positioning"),
           (re.compile(r"url\(", re.I), "url() in CSS")]
ALLOWED_LINK = re.compile(r"^(#|mailto:|skype:|https://apps\.odoo\.com/|https://www\.youtube\.com/|"
                          r"https://teams\.microsoft\.com/)")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.images, self.styles, self.bad, self.text = [], [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        if tag in ("script", "iframe", "form", "input", "object", "embed", "link", "style", "base", "meta"):
            self.bad.append((line, f"<{tag}> is removed or not allowed on the store"))
        for k in a:
            if k.lower().startswith("on"):
                self.bad.append((line, f"event handler attribute {k}= (no JavaScript allowed)"))
        if tag == "a" and a.get("href") is not None:
            self.links.append((line, a["href"]))
        if tag == "img":
            self.images.append((line, a.get("src") or ""))
        if a.get("style"):
            self.styles.append((line, a["style"]))
        if "javascript:" in " ".join(str(v) for v in a.values()).lower():
            self.bad.append((line, "javascript: URL"))

    def handle_data(self, data):
        if data.strip():
            self.text.append((self.getpos()[0], data))


def git(*args, cwd):
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def check_module(root, mod, series, base):
    path = os.path.join(root, mod)
    errors, warnings = [], []
    try:
        man = ast.literal_eval(open(os.path.join(path, "__manifest__.py"), encoding="utf-8").read())
    except Exception as exc:  # noqa: BLE001 - report any parse problem
        return [f"__manifest__.py cannot be read: {exc}"], []
    if not man.get("installable", True):
        return [], ["installable is False: the store skips it"]
    for key in ("name", "summary", "version", "license", "author", "depends"):
        if not man.get(key) and key != "depends":
            errors.append(f"manifest has no {key}")
    ver = str(man.get("version", ""))
    if series and not ver.startswith(series + "."):
        errors.append(f"version {ver} does not start with the branch series {series}")
    if not re.match(r"^\d+\.\d+\.\d+\.\d+\.\d+$", ver):
        errors.append(f"version {ver} is not <series>.<major>.<minor>.<patch> (e.g. {series or '19.0'}.1.0.0)")
    lic = man.get("license")
    if lic and lic not in LICENSES:
        errors.append(f"license {lic!r} is not one the store knows")
    if man.get("price"):
        if not man.get("currency"):
            errors.append("price without currency")
        if lic not in PAID_LICENSES:
            warnings.append(f"paid module with licence {lic}: paid modules normally use OPL-1")
    if man.get("currency") and man["currency"] not in ("EUR", "USD"):
        errors.append(f"currency {man['currency']} (the store uses EUR or USD)")
    if not man.get("website"):
        warnings.append("no website: the store links the author name to it")
    if man.get("external_dependencies", {}).get("python"):
        warnings.append(f"external Python dependencies {man['external_dependencies']['python']}: buyers must "
                        "install them; say so on the page (or avoid them)")
    for f in man.get("data", []) + man.get("demo", []):
        if not os.path.isfile(os.path.join(path, f)):
            errors.append(f"data file listed but missing: {f}")
    for f in man.get("images", []):
        if not os.path.isfile(os.path.join(path, f)):
            errors.append(f"image listed in images but missing: {f}")
    if not man.get("images"):
        warnings.append("no images key: the listing has no cover")
    icon = os.path.join(path, "static", "description", "icon.png")
    if not os.path.isfile(icon):
        errors.append("static/description/icon.png is missing")
    else:
        size = png_size(icon)
        if not size:
            errors.append("icon.png is not a PNG file")
        elif size[0] != size[1]:
            errors.append(f"icon.png is not square: {size[0]}x{size[1]}")
        elif not 100 <= size[0] <= 256:
            warnings.append(f"icon.png is {size[0]}x{size[1]}; 128-140 px is the usual size")
    if base:
        old = git("show", f"{base}:{mod}/__manifest__.py", cwd=root)
        changed = git("diff", "--name-only", base, "--", mod, cwd=root)
        status = git("ls-files", "--others", "--exclude-standard", "--", mod, cwd=root)
        if old is None:
            warnings.append(f"new module (not on {base}): it will be published as a new listing")
        else:
            try:
                old_ver = ast.literal_eval(old).get("version")
            except Exception:  # noqa: BLE001
                old_ver = None
            if (changed or status) and old_ver == ver:
                errors.append(f"files changed since {base} but version is still {ver}: the store will not update")
    page = os.path.join(path, "static", "description", "index.html")
    if not os.path.isfile(page):
        errors.append("static/description/index.html is missing (the store shows the README instead)")
        return errors, warnings
    raw = open(page, encoding="utf-8", errors="replace").read()
    p = Page()
    p.feed(raw)
    for line, msg in p.bad:
        errors.append(f"index.html:{line}: {msg}")
    for line, href in p.links:
        if not ALLOWED_LINK.match(href.strip()):
            errors.append(f"index.html:{line}: link {href[:80]} is not allowed (only apps.odoo.com, "
                          "https://www.youtube.com/..., Teams, mailto:, skype:)")
    for line, src in p.images:
        if src.startswith(("http://", "https://", "//")):
            errors.append(f"index.html:{line}: remote image {src[:80]}: ship images in static/description")
        elif src.startswith("data:"):
            warnings.append(f"index.html:{line}: inline data: image; a file is safer")
        elif src and not os.path.isfile(os.path.join(path, "static", "description", src.split("?")[0])):
            errors.append(f"index.html:{line}: image {src} not found in static/description")
        elif not src:
            errors.append(f"index.html:{line}: <img> without src")
    seen = set()
    for line, style in p.styles:
        for rx, what in BAD_CSS:
            if rx.search(style) and (what, line) not in seen:
                seen.add((what, line))
                warnings.append(f"index.html:{line}: {what} is dropped or broken by the store sanitizer")
    non_ascii = sorted({ch for ch in raw if ord(ch) > 127})
    if non_ascii:
        warnings.append(f"index.html: non-ASCII characters {''.join(non_ascii[:20])!r}: use HTML entities")
    words = " ".join(t for _, t in p.text).lower()
    for term in ("http://", "https://"):
        if term in words:
            warnings.append(f"index.html: a URL written in the text ({term}): fine as plain text, but it must not "
                            "advertise another store or platform")
            break
    big = [f for f in os.listdir(os.path.join(path, "static", "description"))
           if os.path.getsize(os.path.join(path, "static", "description", f)) > 1024 * 1024]
    if big:
        warnings.append(f"images over 1 MB: {', '.join(big)} (quantize or resize)")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--base")
    ap.add_argument("--series")
    ap.add_argument("--only")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    series = a.series
    if not series:
        branch = (git("rev-parse", "--abbrev-ref", "HEAD", cwd=root) or "").strip()
        series = branch if re.match(r"^\d+\.0$", branch) else None
    mods = sorted(d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, "__manifest__.py")))
    if a.only:
        mods = [m for m in mods if m in a.only.split(",")]
    result, n_err = {}, 0
    for mod in mods:
        errors, warnings = check_module(root, mod, series, a.base)
        result[mod] = {"errors": errors, "warnings": warnings}
        n_err += len(errors)
    if a.json:
        print(json.dumps(result, indent=1))
    else:
        print(f"{len(mods)} modules, series {series or '?'}" + (f", compared with {a.base}" if a.base else ""))
        for mod, r in result.items():
            if not r["errors"] and not r["warnings"]:
                continue
            print(f"\n{mod}")
            for e in r["errors"]:
                print(f"  ERROR {e}")
            for w in r["warnings"]:
                print(f"  warn  {w}")
        print(f"\n{n_err} errors, {sum(len(r['warnings']) for r in result.values())} warnings, "
              f"{sum(1 for r in result.values() if not r['errors'])} modules without errors")
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
