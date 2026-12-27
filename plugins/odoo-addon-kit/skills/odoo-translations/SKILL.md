---
name: odoo-translations
description: Translate Odoo 17-20 modules correctly - mark strings in Python, JavaScript, XML and data so they are exported, export the .pot with the right command per version, write and check .po files (placeholders, HTML, plural forms, headers), and load or refresh translations in a database. Use when the user adds or updates translations of an Odoo module, asks why a string stays in English, exports a .pot, reviews .po files, or prepares a module for the Odoo Apps store in several languages.
argument-hint: "[module path] [languages, e.g. uk,de,es,fr,nl]"
---

# Odoo module translations

## 1. Make strings translatable

| Where | How | Exported automatically |
|---|---|---|
| Field labels, help, selection labels | `fields.Char(string="Label", help="...")`, `fields.Selection([("a", "Label")])` | yes |
| Views, menus, actions, QWeb templates | plain text and `string`/`placeholder`/`title`/`help` attributes | yes |
| Data records | fields declared with `translate=True` (names of mail templates, products...) | yes |
| Python messages | `_("Text")` from `odoo` (17-20); in 18+ prefer `self.env._("Text")` | yes |
| Python module-level constants | `_lt("Text")` (lazy, translated when used) | yes |
| JavaScript / Owl | `import { _t } from "@web/core/l10n/translation";` then `_t("Text")` | yes |

Rules that make or break extraction:

- The argument must be a **literal string**: `_("Hello %s", name)`, never `_("Hello " + name)`,
  `_(f"Hello {name}")` or `_(variable)`; those are not exported, or exported with the value baked in.
- Use placeholders, not concatenation: `_("Order %(name)s has %(count)s lines", name=..., count=...)` lets a
  translator reorder words. Keep the same placeholders in every translation.
- One sentence per string; do not split a sentence into pieces that are translated separately.
- `_()` at import time (module level, class attributes) is evaluated once in the server language: use `_lt`.
- Do not translate technical values (selection keys, XML ids, field names, log messages for developers).

## 2. Export the template

Install the module in a database first (export reads it from there), then:

```bash
# Odoo 17-18
odoo -d <db> --i18n-export=/tmp/<module>.pot --modules=<module> --stop-after-init

# Odoo 19-20 (the i18n command reads the database connection from -c, not from --db_host flags)
odoo i18n export -c <config> -d <db> <module> -o /tmp/<module>.pot
```

Copy it to `<module>/i18n/<module>.pot`. Re-export after every change of strings, then update the `.po` files
from the new template (keep existing translations, add new entries, drop removed ones).

## 3. Write the .po files

- File names: `<module>/i18n/<lang>.po` with the language code: `uk.po`, `de.po`, `fr.po`, `pt_BR.po`. Odoo loads
  the base language file first and the country file over it, so `fr.po` serves fr_FR, fr_BE and fr_CA, and
  `fr_BE.po` only needs the differences.
- Header: `"Language: uk\n"`, `"Content-Type: text/plain; charset=UTF-8\n"`, and the `Plural-Forms` line of the
  language (see `references/plural-forms.md`).
- Keep `#.` and `#:` comments from the template: they say where the string is used (field, view, code).
- Translate HTML strings with the same tags; keep `%s`, `%(name)s`, `{name}`, `{{ expr }}` exactly; keep
  leading/trailing spaces and line breaks the source has.
- No `#, fuzzy` entries in a release: Odoo does not look at the flag and loads a fuzzy guess as a final
  translation. Review it and remove the flag.

Check before committing:

```bash
python3 scripts/po_check.py <module path> --langs uk,de,es,fr,nl
```

(`scripts/` is this skill's folder.) It reports missing, empty and fuzzy entries, stale entries, placeholder and
tag differences and header problems per language, and exits 1 when something blocks a release.

## 4. Load and see the result

- Languages must be active in the database (Settings > Languages, or `odoo i18n loadlang -l uk_UA` on 19-20,
  `--load-language=uk_UA` on 17-18).
- Python and JavaScript strings are read from the `.po` files at runtime: restart the server (and reload the
  browser without cache) to see changes.
- Field labels, views and data translations are stored in the database when the module is installed or
  updated. `-u <module>` adds missing translations but keeps existing ones; to replace them, update with
  `--i18n-overwrite` (17-20).
- Test in the user's language: switch the user's language in Preferences, open every screen of the module, and
  look for English leftovers (usually a non-literal `_()` or a missing re-export).

See `references/plural-forms.md` for headers of common languages and `references/pitfalls.md` for the cases that
look translated in the code but stay English on screen.
