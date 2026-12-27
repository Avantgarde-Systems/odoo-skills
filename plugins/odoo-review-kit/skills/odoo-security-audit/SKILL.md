---
name: odoo-security-audit
description: Security audit of an Odoo module - map its attack surface (models, access lines, record rules, routes, RPC-callable methods, secrets, sudo, raw SQL, eval, outgoing requests, raw HTML), review each item in context, then prove or disprove the risky ones with temporary exploit tests as a normal internal user, a portal user and an anonymous visitor on a local test database, and report findings by severity with fixes. Use when the user asks for a security review, audit, pentest or hardening of an Odoo module, or before publishing or deploying one.
argument-hint: "<module path>"
---

# Security audit of an Odoo module

You audit like an attacker with an account on the system: a normal internal user, a portal customer, or nobody
logged in. You prove findings on a **local test database only**: never send exploit requests to a server the user
did not name as a local or test instance, and never to production.

## 1. Attack surface

```bash
python3 <this skill's folder>/scripts/security_scan.py <module>
```

The JSON lists models (and whether they have access lines), access lines, record rules, HTTP routes with their
`auth`/`csrf`/`readonly`, public model methods (callable over RPC by every logged-in user, portal included, unless `@api.private`), secret-looking
fields without `groups`, and risky code (sudo, raw SQL, eval, subprocess, outgoing requests, Markup/raw HTML, file
access, `==` on secrets, public attachments, disabled CSRF, secrets in logs).

Read the module's `__manifest__.py`, security files and controllers in full; the scan is a map, not a review.

## 2. Review

Go through `references/odoo-attack-surface.md` for each item. For every candidate, write down: who can reach it
(anonymous / portal / internal / admin), what they send, what they get or change, and why the existing checks do
not stop it. Drop candidates where a check really stops it, after reading that check.

Typical high-value targets, in this order:
1. routes with `auth="public"` or `"none"`, and `type="json"` routes that take ids or domains;
2. public methods on models that use `sudo()` or raw SQL, or return data of other records;
3. models without access lines, or with access lines broader than the menus suggest;
4. record rules: group rules combine with OR; multi-company rules missing on company-dependent data;
5. secrets: fields readable by every internal user, tokens compared with `==`, tokens stored in clear text;
6. portal: documents reachable by id without `access_token` / ownership checks;
7. outgoing requests to hosts a user (not an admin) controls (SSRF), file paths from input.

## 3. Prove it on a local test database

Write temporary tests in `<module>/tests/test_tmp_security_audit.py` (see `references/exploit-tests.md`) that act
as the attacker:

- `with_user(<internal or portal user>)` calls of the public methods and ORM operations;
- `HttpCase` requests to the routes, logged out (`self.url_open`) and as a portal user (`self.authenticate`);
- JSON-RPC calls (`/web/dataset/call_kw`) of public methods, as Odoo's client would send them.

A test that **succeeds at the attack** proves the finding. Run the tests with the project's test command on a fresh
database, then delete the file and restore `tests/__init__.py`; confirm with `git status`.

## 4. Report

Severity by impact and who can do it:

- **Critical**: anonymous or portal user reads or changes other people's data, runs SQL/code, or takes over accounts.
- **High**: internal user escalates to admin rights or reads data their groups exclude (other companies,
  restricted models, secrets).
- **Medium**: abuse needs special conditions; information leaks of limited value; missing rate limits on login-like
  routes; secrets stored or compared unsafely without a known path to read them.
- **Low**: hardening (timeouts, logging, defence in depth).

For each finding: title, severity, who, `file:line`, proof (the test or request and its result), fix (code). Then a
short list of what you checked and found safe, so the user knows the coverage. Apply fixes only when the user
agrees; after fixing, rerun the proving tests: each must now fail at the attack.
