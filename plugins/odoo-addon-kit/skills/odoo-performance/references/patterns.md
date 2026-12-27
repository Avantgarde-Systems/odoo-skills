# Performance patterns: before and after (Odoo 17-20)

## Count children per record (N+1 in a compute)

```python
# before: one query per order
def _compute_invoice_count(self):
    for order in self:
        order.invoice_count = self.env["account.move"].search_count([("invoice_origin", "=", order.name)])

# after: one grouped query for all orders on the screen
def _compute_invoice_count(self):
    groups = self.env["account.move"]._read_group(
        [("invoice_origin", "in", self.mapped("name"))], ["invoice_origin"], ["__count"])
    counts = dict(groups)            # {origin: count}
    for order in self:
        order.invoice_count = counts.get(order.name, 0)
```

`_read_group(domain, groupby, aggregates)` returns tuples `(group values..., aggregate values...)`; Many2one
groups come back as records. It is internal (no access rights check on the fields): call it on data the user
may see, or use `formatted_read_group` (19-20) / `read_group` (17-18) when access must be checked.

## Sum a field of children

```python
# before
for order in self:
    order.weight = sum(line.product_id.weight * line.product_uom_qty for line in order.order_line)
```

This is already fine: `order_line` and `product_id` are prefetched for the whole set in a few queries. Prefetch
breaks when you call `browse(id)` per record, `with_context()`/`sudo()` per record, or search inside the loop.

## Filter in the database

```python
# before: loads every partner
partners = self.env["res.partner"].search([]).filtered(lambda p: p.country_id.code == "BE" and p.email)
# after
partners = self.env["res.partner"].search([("country_id.code", "=", "BE"), ("email", "!=", False)])
```

## Existence checks

```python
# before
if len(self.env["sale.order"].search([("partner_id", "=", partner.id)])) > 0:
# after
if self.env["sale.order"].search_count([("partner_id", "=", partner.id)], limit=1):
```

## Create and write in batches

```python
# before
for vals in rows:
    self.env["x.line"].create(vals)
# after
self.env["x.line"].create(rows)          # list of dicts: one INSERT per batch, computes once

# before
for rec in records:
    rec.state = "done"
# after
records.write({"state": "done"})
```

## Index declarations

```python
order_id = fields.Many2one("sale.order", index=True)            # used by One2many / searched
reference = fields.Char(index="trigram")                         # ilike searches on a big table
external_id = fields.Char(index="btree_not_null")                # mostly empty, searched when set
```

## Cron in batches with progress (19-20)

```python
def _cron_sync(self):
    todo = self.search([("synced", "=", False)], limit=500)
    for rec in todo:
        rec._sync_one()
    # tells the cron framework how much is done and left; it commits and reschedules if needed
    self.env["ir.cron"]._commit_progress(len(todo), remaining=self.search_count([("synced", "=", False)]))
```

On 18 the equivalent is `self.env["ir.cron"]._notify_progress(done=..., remaining=...)`; on 17 loop with
`limit` and `self.env.cr.commit()` between batches inside the cron method only.

## Test guard

```python
def test_compute_is_batched(self):
    orders = self.env["sale.order"].create([{"partner_id": self.partner.id} for _ in range(50)])
    orders.invalidate_recordset()
    with self.assertQueryCount(3):     # the number you measured after the fix
        orders.mapped("invoice_count")
```
