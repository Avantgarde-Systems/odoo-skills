# Test patterns that run on Odoo 17-20

A small module and its tests, run green on Odoo 17.0 and 20.0. `mutate.py` then caught 6 of 7 mutants; the
survivor (`days_left` for a task without a deadline: `0` -> `1`) showed a missing case, and one more test made it
7 of 7.

## The module under test: `models/demo_task.py`

```python
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class DemoTask(models.Model):
    _name = "demo.task"
    _description = "Demo Task"

    name = fields.Char(required=True)
    deadline = fields.Date()
    days_left = fields.Integer(compute="_compute_days_left")
    budget = fields.Float()
    priority = fields.Selection([("0", "Normal"), ("1", "Urgent")], default="0")
    state = fields.Selection([("open", "Open"), ("done", "Done")], default="open")

    @api.depends("deadline")
    def _compute_days_left(self):
        today = fields.Date.context_today(self)
        for task in self:
            task.days_left = (task.deadline - today).days if task.deadline else 0

    @api.constrains("budget")
    def _check_budget(self):
        if any(task.budget < 0 for task in self):
            raise ValidationError("The budget cannot be negative.")

    @api.onchange("name")
    def _onchange_name(self):
        if self.name and "urgent" in self.name.lower():
            self.priority = "1"

    def action_done(self):
        if any(task.state == "done" for task in self):
            raise UserError("Already done.")
        self.state = "done"
```

`controllers/main.py`:

```python
from odoo import http
from odoo.http import request


class DemoTaskController(http.Controller):
    @http.route("/demo_task/open_count", type="http", auth="user")
    def open_count(self):
        return str(request.env["demo.task"].search_count([("state", "=", "open")]))
```

Manifest: `"depends": ["web"]`. With only `base`, `Form` fails on 17 with
`NotImplementedError: onchange() is implemented in module 'web'`; a real module depends on an app that brings
`web` anyway.

Access: users read, administrators do everything. 17-19 `security/ir.model.access.csv`:

```csv
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
access_demo_task_user,demo.task user,model_demo_task,base.group_user,1,0,0,0
access_demo_task_admin,demo.task admin,model_demo_task,base.group_system,1,1,1,1
```

20 `security/ir.access.csv` (listed in the manifest instead):

```csv
id,name,model_id,group_id/id,operation,domain
access_demo_task_user,demo.task user,demo.task,base.group_user,r,
access_demo_task_admin,demo.task admin,demo.task,base.group_system,crud,
```

## The tests: `tests/test_demo_task.py`

```python
from datetime import date

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, HttpCase, TransactionCase, new_test_user, tagged

try:
    from odoo.tests import freeze_time  # 18+
except ImportError:
    from freezegun import freeze_time  # 17


class TestDemoTask(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.task = cls.env["demo.task"].create({"name": "Write report", "deadline": date(2026, 3, 10)})
        cls.user = new_test_user(cls.env, login="demo_task_user", groups="base.group_user")

    @freeze_time("2026-03-01")
    def test_days_left(self):
        self.assertEqual(self.task.days_left, 9)

    def test_days_left_without_deadline(self):
        self.assertEqual(self.env["demo.task"].create({"name": "No deadline"}).days_left, 0)

    def test_negative_budget_refused(self):
        with self.assertRaises(ValidationError):
            self.task.budget = -1
            self.task.flush_recordset()

    def test_onchange_sets_priority(self):
        with Form(self.env["demo.task"]) as form:
            form.name = "URGENT: call the bank"
            self.assertEqual(form.priority, "1")

    def test_done_twice_refused(self):
        self.task.action_done()
        self.assertEqual(self.task.state, "done")
        with self.assertRaises(UserError):
            self.task.action_done()

    def test_user_cannot_write(self):
        with self.assertRaises(AccessError):
            self.task.with_user(self.user).write({"name": "Changed"})
        self.assertEqual(self.task.with_user(self.user).name, "Write report")


@tagged("post_install", "-at_install")
class TestDemoTaskHttp(HttpCase):
    def test_open_count_route(self):
        self.env["demo.task"].create([{"name": "A"}, {"name": "B", "state": "done"}])
        expected = self.env["demo.task"].search_count([("state", "=", "open")])
        new_test_user(self.env, login="route_user", password="route_user_pw1", groups="base.group_user")
        self.authenticate("route_user", "route_user_pw1")
        response = self.url_open("/demo_task/open_count")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, str(expected))
```

Notes:
- `from odoo.tests import Form, new_test_user, ...` works on 17-20; `odoo.tests.common.Form` is gone on 20.
- Constraints run on flush: write, then `flush_recordset()` inside `assertRaises`.
- `freeze_time` on a test method also freezes `fields.Date.context_today`.
- `HttpCase.authenticate(login, password)` needs the password given to `new_test_user`.
- The result line counts every test that ran, including other modules' suites on some versions: compare it with
  the tests you expect, not with a fixed number across versions.
