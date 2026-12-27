# Writing temporary tests during a review

Temporary tests answer one question: does the changed code do what the commits say, also in the cases the author
may not have tried? They are deleted at the end unless the user wants to keep them.

## File and registration

```python
# <module>/tests/test_tmp_branch_review.py
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestTmpBranchReview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["res.users"].create({
            "name": "Review User",
            "login": "review_user",
            "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],   # 17/18: "groups_id"
        })

    def test_claimed_behaviour(self):
        ...

    def test_normal_user_access(self):
        records = self.env["my.model"].with_user(self.user).search([])
        ...
```

Add `from . import test_tmp_branch_review` to `<module>/tests/__init__.py` (create the file with that line if the
module has no tests yet, and delete both files afterwards).

## What to test

- The main claim of each commit: "invoices get the default Cc" -> create an invoice for a partner with a default Cc,
  send it, assert the Cc.
- Edge cases of the changed code: empty values, several companies, archived records, other languages, a large
  batch (`create` with a list), records the user may not read.
- Access: run the changed actions `with_user()` a normal internal user and, for portal/public features, a portal
  user. Expect `AccessError` where it should be refused.
- Migrations when fields changed: create records as the old code would have left them, call the migration
  function (or the method the `migrations/` script calls) directly and assert the result.
- Routes: `HttpCase` with `self.url_open(...)`, checking status codes and that unauthenticated calls are refused.

## Rules

- Do not mock the code under review; mock only the outside world (HTTP, SMTP, file transfer).
- Keep each test independent; no reliance on test order.
- A failing temporary test means: re-read the test, re-read the code, then decide. Report the input, the expected
  and the actual result.
- Clean up even when a run fails or is interrupted: delete the file, restore `tests/__init__.py`, check
  `git status`.
