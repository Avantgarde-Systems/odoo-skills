---
name: odoo-ai-connect
description: Connect Claude or Codex to a live Odoo 17-20 database safely and use it - set up a dedicated least-privilege user with an API key (a read-only key on Odoo 20), keep the key out of chat and git, then query through the external API (JSON-2 on 19-20, JSON-RPC on 17-18) with a small read-only-by-default client - find models and fields, count, search, group and sum. Use when the user wants the agent to look at, answer questions from, check or (with approval) change data in their Odoo instance, or asks how to connect an AI agent or script to Odoo.
argument-hint: "[Odoo URL or question about the data]"
---

# Connect the agent to Odoo

The agent works through Odoo's external API as one Odoo user, so it can see and do exactly what that user can.
That user and its key are the whole safety model.

## 1. A user and a key for the agent

Help the user set this up in Odoo; never use or ask for the administrator's password.

1. A dedicated internal user (for example "AI Reader") with the fewest groups that answer the questions: Sales /
   "All Documents" for sales questions, Accounting / "Read-only" (Billing / "Show Accounting Features - Readonly")
   for finance, and so on. Record rules apply: a salesperson with "Own Documents Only" sees only their own orders,
   which looks like missing data.
2. An API key for that user, created while logged in as that user (Preferences > Account Security > API Keys;
   on 17 the section may need developer mode):
   - **Odoo 20**: use **Create Read-only API Key**. Writes through it fail ("cannot execute UPDATE in a read-only
     transaction"), whatever the user's rights.
   - 18-20: pick a short duration; keys expire.
   - Keys act with the user's full rights on 17-19, so the groups above are the limit.
3. The key goes into a git-ignored file the user writes themselves, for example `.env.odoo` in the project:

   ```
   ODOO_URL=https://erp.example.com
   ODOO_DB=prod
   ODOO_LOGIN=ai.reader
   ODOO_API_KEY=<the key>
   ```

   Add `.env.odoo` to `.gitignore`. Do not ask the user to paste the key into the chat, and do not print, `cat` or
   echo the file: the client reads it.

A staging or neutralized copy (odoo-staging-copy skill in the Odoo DevOps Kit) is the better target for anything
experimental.

## 2. Query

```bash
python3 scripts/odoo_rpc.py check                       # version, database, user
python3 scripts/odoo_rpc.py models invoice              # find model names
python3 scripts/odoo_rpc.py fields account.move amount  # find field names and types
python3 scripts/odoo_rpc.py count sale.order '[["state", "=", "sale"]]'
python3 scripts/odoo_rpc.py search sale.order '[["date_order", ">=", "2026-12-01"]]' --fields name,partner_id,amount_total --order "amount_total desc" --limit 10
python3 scripts/odoo_rpc.py group account.move '[["move_type", "=", "out_invoice"], ["state", "=", "posted"]]' --by invoice_date:month --sum amount_untaxed_signed
python3 scripts/odoo_rpc.py read res.partner 7,9 --fields name,email
```

(`scripts/` is this skill's folder; `--env path` for another env file.) Odoo 19-20 use the JSON-2 API
(`POST /json/2/<model>/<method>`, bearer key, `X-Odoo-Database` header); 17-18 use `/jsonrpc` with login and key.
XML-RPC and JSON-RPC are deprecated since 19 and planned to be removed in 22.

Working rules:

- Discover before you query: `models`, then `fields`; never guess field names across versions (for example
  `groups_id` on 17-18, `group_ids` on 19-20).
- Let Odoo count and sum (`count`, `group`) instead of pulling rows and adding them up yourself; pull rows only to
  show examples, and only the fields you need, with a `--limit`.
- Money: say which field you summed (`amount_untaxed` vs `amount_total`, company currency `*_signed`), the
  states you included (draft, cancelled) and the date field.
- Personal data stays in the answer the user asked for; do not copy contact details into files or other tools.
- Errors: 401 = wrong, expired or (on 20) wrong-scope key, or wrong database; 403 / AccessError = the user lacks
  rights: tell the user which group would be needed, do not look for a way around it.

## 3. Changes need approval, every time

`odoo_rpc.py call <model> <method> '<json kwargs>' --ids ... --allow-write` runs any public method. Before each
call that can change data, show the user the exact call (model, records, values or method) and wait for a yes.
Prefer the records' own actions (`action_confirm`, `action_post`) over writing state fields, test on a copy
first when the effect is unclear, and read the records back afterwards to confirm.
