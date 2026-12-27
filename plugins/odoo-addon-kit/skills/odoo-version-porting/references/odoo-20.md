# Odoo 19.0 -> 20.0

## Access rights: one model, `ir.access`

- 20 removed `ir.model.access` and `ir.rule`. Both are replaced by `ir.access`, loaded from `security/ir.access.csv`:
  ```csv
  id,name,model_id/id,group_id/id,operation,domain
  access_my_model_user,my.model user,model_my_model,base.group_user,crud,
  access_my_model_own,my.model own records,model_my_model,base.group_user,rw,"[('user_id', '=', user.id)]"
  ```
  `operation` is a subset of `crud` (`r`, `ru`, `crud`, ...).
- **An access line without a group is a restriction for everyone, not a grant** (the old global record rule).
- Odoo ships a converter: `odoo-bin upgrade_code` (script `odoo/upgrade_code/19.4-00-ir-access.py`). Run it on the
  20 copy, then read the result.
- Remove `security/*.xml` record-rule files from the 20 manifest when their content moved into `ir.access.csv`.
- `check_access` / `has_access` are final in 20 and no longer call `_check_access`. To filter or restrict records
  per user, override `_access_domain` instead.
- To clear the access cache after changing who may see what: `env["ir.access"]._clear_caches()` on 20,
  `env.registry.clear_cache()` on 17-19.
- Code that must read permissions on both: `if "ir.access" in env: ... else: ir.model.access / ir.rule`.

## System parameters are typed

- `ir.config_parameter.get_param` / `set_param` are gone. Use `get_str`, `get_int`, `get_bool` (and `set_str`, ...).
- Wrap them once in your module (`_get_param` / `_set_param` in a `compat.py`) so the same code runs on 17-20.
- Delete a parameter instead of storing `""`: an empty string breaks selection fields that read it.

## Fields and values

- Binary fields reject `bytes`: write a base64 `str` (also fine on 19). Reading returns a `BinaryValue`; use
  `.content` for the bytes.
- `res.partner.is_company` is computed on 20: tests that write it directly behave differently.
- `_display_address`: 17-19 take `without_company=True`, 20 takes `without_name=True` (try one, catch `TypeError`).
- `stock.move.line` unit field: `uom_id` on 20, `product_uom_id` before.
- Fields users may change on their own user record (preferences): 17-19 list them in
  `SELF_READABLE_FIELDS` / `SELF_WRITEABLE_FIELDS`; 20 uses the field attribute `user_writeable=True`.
- Integer fields with `options="{'enable_formatting': false}"` drop the thousands separator (useful for meters, ids).

## Views and web client

- View buttons use Material Symbols names instead of Font Awesome: `icon="fa-check"` -> `icon="check"`,
  `fa-times` -> `close`, `fa-trash` -> `delete`, `fa-download` -> `download`, `fa-key` -> `key`, `fa-plug` -> `link`,
  `fa-external-link` -> `open_in_new`, `fa-paper-plane` -> `send`, `fa-undo` -> `undo`, `fa-history` -> `history`,
  `fa-refresh` -> `refresh`, `fa-print` -> `print`, `fa-shield` -> `shield`, `fa-tags` -> `sell`,
  `fa-envelope-o` -> `mail`, `fa-clone` -> `content_copy`, `fa-ban` -> `block`, `fa-list` -> `list`,
  `fa-comments` -> `forum`, `fa-check-square-o` -> `task_alt`, `fa-check-circle` -> `check_circle`,
  `fa-repeat` -> `replay`, `fa-file-text-o` -> `description`. Fail your port script on any `icon="fa-` left over.
- Owl 3: `t-esc` is removed (use `t-out`); `useState` became `proxy`; a client action declares
  `props = useProps(standardActionServiceProps)` instead of `static props = { ...standardActionServiceProps }`;
  `@web/webclient/actions/action_service` moved to `.../action_plugin`. Templates must use `this.` (works on 19 too).
- QWeb: values passed to a `t-call` through `t-set` inside its body did not arrive; pass them inline instead.
- `Model._table_query` is removed. SQL reports: 19 uses `_select_additional_fields` / `_select` / `_group_by`,
  20 uses `_select_dict` / `_select_list` (TableSQL).
- `ir.actions.report` has no `report_file` field.

## Python names that moved

| 19 | 20 |
|---|---|
| `from odoo.http import content_disposition` | `from odoo.http.stream import content_disposition` |
| `from odoo.http import serialize_exception` | `from odoo.http.dispatcher import serialize_exception` |
| `http.Request.csrf_token(self)` | `self.csrf_token()` |
| `odoo.http.db_list`, `db_filter` | on `odoo.http.router` |
| `odoo.service.db.dump_db` | `odoo.modules.db.dump` |
| `from odoo.tools import escape_psql` | `from odoo.tools.sql import escape_psql` (no longer re-exported) |

## Hooks with new signatures

- `ir.attachment._file_write`: 17-19 `(bin_value, checksum) -> fname`, 20 `(fname, bin_value)`.
  `_file_read`: 17-19 `(fname)`, 20 `()` on the attachment record.
- `mail.thread._notify_thread(message, *args, **kwargs)`: 20 no longer passes `msg_vals`; accept `*args, **kwargs`.
- Mail has native Cc on 20 (`partner_cc_ids` on the composer, `X-Msg-To-Add` / `X-Msg-Cc-Add` headers).
- `maintenance.request` uses a `state` field on 20.

## Other

- Routes with `auth="none"` open a read-only cursor by default (since 18). A write then fails and Odoo retries the
  request with a read-write cursor, so side effects run twice (a rate limit counted twice, for example). Routes
  that write, such as webhooks, need `readonly=False`.
- A group without a privilege (`res.groups.privilege`) is visible only in developer mode (19 and 20).
- PostgreSQL 16 or later.
- Odoo 19+ picks the database from the `X-Odoo-Database` header when several exist (handy for agents, Prometheus).

## A port script that works

```bash
# copy 19 -> 20, keep version-specific files
rsync -a --delete --exclude __pycache__ --exclude /security --exclude /i18n \
      --exclude '/static/description/*.png' "$SRC/$MODULE/" "$DST/$MODULE/"
sed -i -E 's/"version": "19\.0\./"version": "20.0./;
           s#security/ir\.model\.access\.csv#security/ir.access.csv#' "$DST/$MODULE/__manifest__.py"
# then: icon mapping (list above), Owl 3 renames, moved imports, `odoo-bin upgrade_code`
```
If the script rewrites the manifest, re-check the `data` list afterwards (security XML files that no longer exist).
