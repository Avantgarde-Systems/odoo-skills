# Odoo attack surface: what to check and why

## RPC: every public model method is an endpoint

- Odoo's web client calls model methods over `/web/dataset/call_kw` (and `/json/2/<model>/<method>` on newer
  versions). **Any method whose name does not start with `_` and is not decorated with `@api.private` can be
  called by any logged-in user, portal users included, with arguments they choose.** The dispatcher
  (`odoo/service/model.py`, `call_kw` / `get_public_method`) checks only the name, not the user's access to the
  model: the ORM checks access only when the method itself searches, reads or writes without `sudo()`. A public
  method that runs raw SQL or uses `sudo()` is open to every account.
- Look for public methods that: use `sudo()`, run raw SQL, read or write other records than `self`, take ids,
  domains, field names, model names or file paths as arguments, or send mail / make requests.
- Fix: prefix helpers with `_` or decorate them with `@api.private` (17-20); check access explicitly (`check_access` / `check_access_rights` +
  `check_access_rule` on 17) on the records you act on; validate model and field names against an allow-list.

## Routes

- `auth="public"`: anonymous visitors get the public user; `auth="none"`: no user and no registry-bound checks at all.
  Everything the route does with `sudo()` or `request.env` as the public user must be safe for the whole internet.
- Portal documents: a route that takes a record id must check ownership or a valid `access_token`
  (`_document_check_access` in portal controllers) before showing anything.
- `type="json"` routes take arbitrary JSON: never pass a client-supplied domain, field list or model name to the
  ORM without an allow-list.
- `csrf=False` on `type="http"` POST routes: only for machine-to-machine endpoints with their own authentication
  (signature, token).
- Tokens: compare with `hmac.compare_digest`; store a hash (SHA-256) instead of the token where possible; random
  values from `secrets`, not `random`.
- Rate limits for routes that check tokens or passwords.
- Since 18, `auth="none"` routes open a read-only cursor by default; a write fails and the request is retried.

## Access rights and record rules

- A model without access lines is usable only by the superuser (and `sudo()` code): check whether code reaches it
  through `sudo()` on behalf of users.
- Access lines broader than intended (`base.group_user` with write/unlink on configuration models, portal groups
  with read on internal models).
- Record rules: rules of different groups are OR-ed. A narrow rule for "Sales / User: own documents" is overridden
  for anyone who also has a group with a broad rule. Global rules (no group; on 20 `ir.access` lines without a
  group) restrict everybody.
- Multi-company: company-dependent data needs a rule like `[('company_id', 'in', company_ids)]` (19+:
  `company_ids` in the rule context); missing rules leak data between companies.
- Fields with `groups=` are hidden from users outside those groups; secrets without `groups` are readable by
  everyone who can read the model (via RPC `read`, export, search_read).

## sudo()

- `sudo()` drops access rights and record rules. After it, the code must itself limit what the user gets:
  filter by the user's company, by ownership, by an access token.
- Returning a sudo recordset from a public method hands the caller records they could not read.
- `with_user()` and `with_company()` do not grant rights; `sudo()` does.

## Injection

- SQL: `cr.execute(query, params)` or `SQL("... %s", value)`; never f-strings, `%`, `.format` or `+` with input.
  Identifiers (table/column names) must come from the ORM (`_table`, field names checked against `_fields`) or
  `SQL.identifier`.
- `safe_eval` is safer than `eval` but still evaluates expressions: who writes the expression? Domains from users
  must be parsed (`ast.literal_eval`) and checked, not evaluated.
- QWeb: `t-out` escapes; `Markup(...)` and `|safe` mark text as safe HTML. Only wrap constants or values you
  escaped (`markupsafe.escape`). HTML fields are sanitized on write unless `sanitize=False`.
- Mail templates rendered with user input: inline_template / qweb rendering of user-controlled templates gives code
  execution in older versions; restrict template editing to admins.

## Outgoing requests and files

- Requests to a URL a non-admin user can set: server-side request forgery (internal services, cloud metadata at
  169.254.169.254). Only admins may configure hosts; always set a timeout.
- File paths from input (`open`, `send_file`, attachments with `store_fname`): path traversal. Use the attachment
  model, never paths.
- Public attachments (`public=True`) are downloadable without login by anyone who guesses the id.

## Secrets and logs

- API keys, passwords and tokens: fields with `groups="base.group_system"`, not in `ir.config_parameter` values
  readable by all (system parameters are admin-only, but check how the module reads and exposes them), never in
  logs, error messages, chatter or URLs.
