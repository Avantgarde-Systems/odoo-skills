#!/usr/bin/env python3
"""Check an Odoo module's translations against its template (standard library only).

Usage: po_check.py <module path> [--langs uk,de,es,fr,nl]

Reads <module>/i18n/<module>.pot and every <lang>.po there and reports, per language:
missing and empty translations, fuzzy entries, entries no longer in the template, placeholders that differ
(%s, %(name)s, %d, {name}, {{ }}), HTML tags that differ, and header problems (Language, Plural-Forms, charset).
Exit code 1 when anything blocks a release. Part of odoo-addon-kit by Avantgarde Systems (MIT).
"""
import argparse
import os
import re
import sys

PH = re.compile(r"%\([^)]+\)[sdfr]|%[sdfr]|\{\{.*?\}\}|\{[A-Za-z_][\w.]*\}|\$\{[^}]+\}")
TAG = re.compile(r"</?([a-zA-Z][\w-]*)")


ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "r": "\r"}


def unquote(s):
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    return re.sub(r'\\(.)', lambda m: ESC.get(m.group(1), "\\" + m.group(1)), s)


def parse(path):
    """Return (header dict, {msgid: (msgstr, fuzzy, line)})."""
    entries, cur, key, fuzzy, line_no = {}, {}, None, False, 0
    text = open(path, encoding="utf-8").read().splitlines()

    def flush():
        nonlocal cur, fuzzy
        if "msgid" in cur:
            entries[cur["msgid"]] = (cur.get("msgstr", ""), fuzzy, cur.get("line", 0))
        cur, fuzzy = {}, False

    for i, raw in enumerate(text, 1):
        line = raw.strip()
        if not line:
            flush()
            key = None
            continue
        if line.startswith("#,") and "fuzzy" in line:
            fuzzy = True
        if line.startswith("#"):
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+(".*")$', line)
        if m:
            key = m.group(1)
            if key == "msgid" and "msgid" in cur:
                flush()
            if key.startswith("msgstr["):
                key = "msgstr" if key == "msgstr[0]" else key
            cur[key] = unquote(m.group(2))
            if key == "msgid":
                cur["line"] = i
        elif line.startswith('"') and key:
            cur[key] = cur.get(key, "") + unquote(line)
    flush()
    header = {}
    for hl in entries.pop("", ("", False, 0))[0].split("\n"):
        if ":" in hl:
            k, v = hl.split(":", 1)
            header[k.strip()] = v.strip()
    return header, entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module")
    ap.add_argument("--langs")
    a = ap.parse_args()
    mod = os.path.basename(os.path.abspath(a.module))
    i18n = os.path.join(a.module, "i18n")
    pot = os.path.join(i18n, f"{mod}.pot")
    if not os.path.isfile(pot):
        sys.exit(f"no template {pot}: export it first")
    _, template = parse(pot)
    langs = a.langs.split(",") if a.langs else sorted(f[:-3] for f in os.listdir(i18n) if f.endswith(".po"))
    blocking = 0
    print(f"{mod}: {len(template)} strings in the template")
    for lang in langs:
        path = os.path.join(i18n, f"{lang}.po")
        if not os.path.isfile(path):
            print(f"\n[{lang}] MISSING FILE {path}")
            blocking += 1
            continue
        header, po = parse(path)
        problems = []
        if header.get("Language", "").replace("-", "_") not in (lang, lang.split("_")[0]):
            problems.append(f"header Language is {header.get('Language')!r}, file is {lang}.po")
        if "Plural-Forms" not in header:
            problems.append("header has no Plural-Forms")
        if "charset=UTF-8" not in header.get("Content-Type", "charset=UTF-8").replace("utf-8", "UTF-8"):
            problems.append("Content-Type is not charset=UTF-8")
        missing = [m for m in template if m not in po]
        empty = [m for m in template if m in po and not po[m][0]]
        fuzzy = [m for m in template if m in po and po[m][1]]
        stale = [m for m in po if m not in template]
        ph, tags = [], []
        for m, (s, _, line) in po.items():
            if not s or m not in template:
                continue
            if sorted(PH.findall(m)) != sorted(PH.findall(s)):
                ph.append(f"line {line}: {PH.findall(m)} -> {PH.findall(s)} in {m[:60]!r}")
            if sorted(TAG.findall(m)) != sorted(TAG.findall(s)):
                tags.append(f"line {line}: {sorted(TAG.findall(m))} -> {sorted(TAG.findall(s))} in {m[:60]!r}")
        done = len(template) - len(missing) - len(empty)
        print(f"\n[{lang}] {done}/{len(template)} translated"
              + (f", {len(fuzzy)} fuzzy" if fuzzy else "") + (f", {len(stale)} not in the template" if stale else ""))
        for p in problems:
            print(f"  HEADER {p}")
        for title, rows in (("MISSING", missing), ("EMPTY", empty), ("FUZZY", fuzzy)):
            for m in rows[:15]:
                print(f"  {title} {m[:100]!r}")
            if len(rows) > 15:
                print(f"  ... {len(rows) - 15} more {title.lower()}")
        for row in ph[:15]:
            print(f"  PLACEHOLDER {row}")
        for row in tags[:15]:
            print(f"  TAGS {row}")
        for m in stale[:5]:
            print(f"  STALE {m[:100]!r} (re-export the .po from the template)")
        blocking += len(missing) + len(empty) + len(fuzzy) + len(ph) + len(problems)
    print(f"\n{blocking} blocking problems")
    sys.exit(1 if blocking else 0)


if __name__ == "__main__":
    main()
