# Why a string stays in English

| Symptom | Cause | Fix |
|---|---|---|
| Missing from the .pot | `_()` with a variable, f-string or concatenation | literal string with placeholders |
| In the .pot, English on screen | the .po entry is empty, or its msgid differs by a space or punctuation | `po_check.py`; re-export and copy the exact msgid |
| A wrong or odd translation on screen | a `#, fuzzy` guess: Odoo loads fuzzy entries like final ones | review fuzzy entries before release |
| Field label English after `-u` | the database already had a translation and update does not overwrite | `-u <module> --i18n-overwrite` |
| Python message English | the server was not restarted after the .po change, or `_()` ran at import time | restart; use `_lt` for module-level strings |
| JS string English | `_t` called at import time in a module-level constant, or browser cache | call `_t` inside the component/function; hard reload |
| Selection label English in a filter | selection defined with a non-literal label (computed list) | literal labels, or translate in the method that builds the list |
| Report/QWeb text English | the report renders in the partner's language (`lang` of the record), not the user's | check the partner's language; templates use `t-lang` |
| Mail template English | template fields are per-language data: they need the translation loaded and `lang` set on the template (`{{ object.partner_id.lang }}`) | set `lang`, load translations, `--i18n-overwrite` if the template already existed |
| Only one country gets the text | translation sits in `fr_BE.po`, not `fr.po` | put common text in the base file |
| Text with HTML broken | translation dropped or changed tags | keep the tags (`po_check.py` shows differences) |
| Translation disappears after an update | the template changed the msgid (typo fix, punctuation) | update the msgid in every .po when you change the source |

Store and review tips:

- The Odoo Apps store shows the store page in English only; translations matter inside the product.
- Machine translation is a draft: have UI terms checked against Odoo's own translations of the same language
  (the core `.po` files of `base`, `sale`, `account` show the established words for "Quotation", "Journal Entry"...).
- Keep the same term for the same concept across all strings of the module.
