# Odoo log patterns (17-20): cause and fix

## Workers and limits

| Log line | Meaning | Fix |
|---|---|---|
| `Worker (N) virtual memory limit (X) reached.` (20: `Virtual memory limit (X) reached.`) | the worker finished its request above `limit_memory_soft` and was recycled; often normal | frequent: find the request that grows memory (big exports, reports, `read()` of many records with binary fields); raise the limits only if RAM allows |
| `Server memory limit (X) reached.` | threaded mode (`workers = 0`) passed the soft limit | use workers on production |
| `WorkerHTTP (N) timeout after Ns` / `Thread ... virtual real time limit (a/b s) reached.` | a request ran longer than `limit_time_real`; the worker was killed and the user saw an error | find the request in the slow list; optimise it, move it to a cron or queue, or raise the limit for that use |
| `Worker (N) CPU time limit (X) reached.` | CPU-bound Python: loops over many records, heavy computes, PDF rendering | profile on staging; batch the work |
| `max request (N) reached` | normal recycling after `limit_request` requests | ignore |
| `WorkerCron (N) max age (Ns) reached` | normal cron worker recycling | ignore |
| repeated `Worker ... (pid) spawned`/killed with OOM in `dmesg` | the kernel OOM killer: the limits are above the RAM | lower workers or `limit_memory_hard`, add RAM |

## Database

| Log line | Meaning | Fix |
|---|---|---|
| `could not serialize access due to concurrent update`, `deadlock detected`, `canceling statement due to lock timeout` | two transactions touched the same rows; Odoo retries an RPC call up to 5 times (`MAX_TRIES_ON_CONCURRENCY_FAILURE`) before it fails | many: a cron and users writing the same records, or a long transaction holding locks; shorten transactions, commit in batches in crons, avoid writing to shared records (counters, settings) on every request |
| `bad query: ...` followed by `ERROR: ...` | SQL error; the message under it is the real cause | `relation does not exist` on a fresh or restored DB: module not installed or not updated; `column does not exist`: module code newer than the database, run `-u <module>` |
| `connection pool is full` / `PoolError` | more cursors than `db_maxconn` in one process | usually a leak (cursors opened without `with`) or long requests; check `db_maxconn` |
| `remaining connection slots are reserved` / `too many clients already` | PostgreSQL `max_connections` reached | lower `db_maxconn` x processes or raise `max_connections` |
| `server closed the connection unexpectedly`, `connection already closed` | PostgreSQL restarted, was killed (OOM) or a proxy/pooler cut the connection | check the PostgreSQL log and `dmesg` at that time |
| `database "x" does not exist` | a request, cron or bookmark names a dropped database | `dbfilter`, old links, or a cron of a removed database |

## Modules and code

| Log line | Meaning | Fix |
|---|---|---|
| `Some modules are not loaded, some dependencies or manifest may be missing: [...]` | installed modules whose code is not on the addons path | fix `addons_path`, or uninstall them properly |
| `Some modules have inconsistent states` | modules left in `to install`/`to upgrade` | run `-u` for them or reset the state after checking why |
| `Exception during request handling.` + traceback | an unhandled error answered as "Internal Server Error"/RPC error | the deepest custom frame is the place to fix |
| `AccessError` / `MissingError` / `ValidationError` / `UserError` at WARNING or INFO | errors shown to users on purpose | ignore unless frequent; frequent `AccessError` = a missing access line or rule |
| `KeyError: 'some.model'` at startup or in a request | a module defines or uses a model whose module is not loaded | dependencies in the manifest |
| `odoo.addons.base.models.ir_qweb: ... Error while render the template` | a QWeb template error; the line below names the template | check the view inheritance after an update |
| `Missing \`author\` key in manifest` and similar `odoo.modules.module` warnings | manifest hygiene | harmless |
| `Field ... cannot be ... / unknown parameter / Two fields have the same label` | field definition warnings from custom modules | fix in the module before the next version |

## Crons

| Log line | Meaning | Fix |
|---|---|---|
| `Exception in cron:` + traceback | the cron framework failed on that database (often a database that is not fully installed or restored) | read the exception; databases in restore/test states are noise |
| `Call from cron ... failed` (17) / `Job 'x' (id) server action #n failed` (18+) | the scheduled action itself raised | fix the action; on 18+ a cron that fails 5 times in a row (and for long enough) is deactivated (`failure_count`) |
| `Job 'x' (id) timed out` (18+) | the job ran longer than allowed | batch it (report progress with `_notify_progress` on 18, `_commit_progress` on 19-20) or raise `limit_time_real_cron` |
| `Skipping database X as its base version is not ...` | another Odoo version's database on the same PostgreSQL | ignore, or give each version its own server/`dbfilter` |

## Assets, mail and others

- `Could not get content for /web/assets/...`, `Style compilation failed`: a broken SCSS/JS file in a module; the
  next lines name it. Clear the assets (`ir.attachment` named `/web/assets/%`) after fixing.
- `Mail delivery failed via SMTP server`, `SMTPAuthenticationError`, `Connection unexpectedly closed`: outgoing mail
  server settings or the provider's limits; mail stays in the queue (Settings > Technical > Emails).
- `Failed to fetch the IAP ...`, OCR/SMS/partner autocomplete errors: Odoo IAP services, credits or network.
- `wkhtmltopdf` / `Unable to find Wkhtmltopdf` or rendering errors: the PDF tool is missing or the
  `report.url` / `web.base.url` is unreachable from the server itself.
- Many `Login failed for db:... login:... from <ip>` (17-18) / `Login failed for login:... from <ip>` (19-20) lines
  from a few IPs: password guessing against `/web/login`; Odoo slows repeated failures per IP, add rate limits in
  the proxy and 2FA for administrators. Without `proxy_mode` every IP is the proxy's.

## Slow requests

The werkzeug lines end with `<query count> <SQL seconds> <other seconds>`.

- Thousands of queries: N+1 loop (a compute or `for rec in records` without prefetch, `search` in a loop). Batch
  with `read_group`/`_read_group`, `mapped`, `search` once with `in`.
- Few queries, high SQL time: a missing index or a heavy domain (`ilike` on big tables, `child_of`, unstored
  computed fields in domains). `EXPLAIN ANALYZE` the query on staging; add `index=True` or a trigram index.
- Low SQL time, high other time: Python work, rendering (PDF, QWeb) or an outgoing HTTP call inside the request.
