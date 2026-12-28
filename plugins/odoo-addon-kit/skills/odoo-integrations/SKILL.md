---
name: odoo-integrations
description: Connect Odoo 17-20 with other systems and test it without the other system - call Odoo from outside (XML-RPC, JSON-RPC, JSON-2 with API keys), receive webhooks in Odoo (native "On webhook" automation or an own signed controller), and send calls or webhooks from Odoo reliably (queue, cron, retries, HMAC signature, timeouts). Use when the user integrates Odoo with a shop, a payment or shipping service, a CRM, a script or any external API, writes an Odoo controller for callbacks, or asks why a webhook runs twice, is lost on rollback, or why a test fails on a real HTTP call.
argument-hint: "<what to connect, which way>"
---

# Odoo integrations

First decide the direction, then use the matching section. Each pattern here was run on Odoo 17, 19 and 20.

| Direction | Use |
|---|---|
| Another system reads or writes Odoo data | section 1, the Odoo API with an API key |
| Another system tells Odoo that something happened | section 2, a webhook into Odoo |
| Odoo tells or asks another system | section 3, a queued call out of Odoo |

## 1. Calling Odoo from outside

| | 17 | 18 | 19 | 20 |
|---|---|---|---|---|
| XML-RPC `/xmlrpc/2/...`, JSON-RPC `/jsonrpc` | yes | yes | deprecated, warning per call, removal planned in 22 | same as 19 |
| JSON-2 `POST /json/2/<model>/<method>` | no (404) | no (404) | yes | yes |
| API key | Preferences > Account Security, global | same | same | scope `rpc`, an expiry date unless the user is an administrator |

JSON-2: header `Authorization: bearer <key>` plus `X-Odoo-Database: <db>`, body = the method's named arguments,
`ids` for record methods (`read`, `write`, buttons); recordsets come back as id lists. Positional arguments are
refused (422 "missing a required argument"), unknown methods give 404, a bad key 401. XML-RPC/JSON-RPC take the API
key in place of the password.

`scripts/odoo_call.py` calls any method with JSON-2 and falls back to JSON-RPC on 17/18, key from the
environment (`ODOO_API_KEY`), never on the command line:

```bash
ODOO_API_KEY=... python3 scripts/odoo_call.py --url https://erp.example.com --db prod --login bot@example.com \
    res.partner search_read --kw '{"domain": [["is_company", "=", true]], "fields": ["name"], "limit": 5}'
```

Give integrations their own user with only the rights they need, and one key per integration.

## 2. Receiving webhooks in Odoo

**Native, no code:** an automation rule with trigger "On webhook" (17+) gives the URL `/web/hook/<uuid>`. It
accepts GET/POST, reads JSON or query parameters into `payload`, finds the record with "Record getter" (default:
`payload["_model"]` and `payload["_id"]`) and runs the actions as superuser. There is no signature check: the URL
is the only secret (rotate it from the rule). Good for trusted senders and simple updates.

**Own controller** when the sender signs its calls, the payload needs mapping, or the answer matters. Full tested
module in `references/webhook-example.md`. The rules:

- `type="http"` and read the raw body (`request.httprequest.get_data()`): the signature is over the exact bytes.
  `type="json"` is JSON-RPC wrapped, not plain JSON, and is a deprecated alias of `type="jsonrpc"` since 19.
- `auth="none"` (no session), `csrf=False`, `save_session=False`, `methods=["POST"]`.
- **`readonly=False` on 18+ when the route writes.** Since 18, `auth="none"` routes default to a read-only
  cursor; a write fails with "cannot execute INSERT in a read-only transaction, retrying with a read/write
  cursor" and the whole handler runs a second time (counters, outgoing calls, logs happen twice). 17 accepts the
  argument too.
- Check the signature with `hmac.compare_digest` on bytes (`given.encode()`, `expected.encode()`) before
  parsing; answer 403 without details. On `str` it raises `TypeError` for non-ASCII text, so a junk header
  becomes a 500.
- Several databases on one server: 19+ pick the database from the `X-Odoo-Database` header; 17/18 need a
  `dbfilter` that leaves one database for the host name.
- Answer fast: store the event and do slow work in a cron (section 3).

## 3. Calling out of Odoo

Never make the remote call in the middle of the user's transaction: if the transaction rolls back after the call,
the other system has seen something that never happened in Odoo; if the remote is slow, the user waits and
holds database locks. Pattern (code in `references/webhook-example.md`):

1. Write a row in an outbox model (url, JSON body, state, attempts, next try) in the same transaction.
2. Wake the sending cron with `self.env.ref("<module>.<cron>")._trigger()`: it runs after the commit.
3. The cron sends due rows with `requests.post(..., timeout=20)`, signs the body (HMAC-SHA256 header), marks
   done or schedules a retry with a growing delay, gives up after N attempts, and commits after each row
   (`if not odoo.modules.module.current_test: self.env.cr.commit()`).

Delivery is at least once: a call that timed out may have arrived. Send a unique event id (uuid4 stored on the
outbox row) so the receiver can ignore repeats, and keep the rows of one record in order.

For fire-and-forget calls `self.env.cr.postcommit.add(func)` runs `func` after a successful commit only.

Odoo's native "Send Webhook Notification" server action posts selected fields as JSON with a 1 s timeout, no
signature and no retry; on 17 and 18 it sends during the transaction (even when it later rolls back), on 19+
after the commit.

## 4. Testing without the other system

- Odoo tests block real HTTP to other hosts: an unmocked `requests` call raises "External requests verboten"
  (a `requests` exception), and the log shows "Blocking un-mocked external HTTP request". Localhost is allowed.
- The blocker raises timeouts below 10 s to 10 and compares with `<`: a tuple timeout `(5, 20)` crashes it with
  `TypeError: '<' not supported between instances of 'tuple' and 'int'`. Use one number.
- Mock where the module looks it up: `patch("odoo.addons.<module>.models.<file>.requests.post", ...)`, then
  assert the URL, body, signature header and timeout from `call_args`.
- Incoming routes: `HttpCase` + `self.url_open(url, data=body, headers=...)`; test the good signature, a wrong
  one (403, nothing stored) and a broken body.
- Retries: a failing fake response, then check attempts, state, next try and that a later success clears the
  error. `odoo-test-writer`'s `mutate.py` shows which of these checks are still missing.
