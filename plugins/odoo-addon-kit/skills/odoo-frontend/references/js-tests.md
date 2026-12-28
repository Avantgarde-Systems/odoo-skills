# JavaScript tests on Odoo 17-20

All files below ran green on 17.0, 18.0, 19.0 and 20.0 and failed when an expected value was changed.

## Manifest assets

```python
# 18, 19, 20
"assets": {
    "web.assets_backend": ["my_module/static/src/**/*"],
    "web.assets_unit_tests": ["my_module/static/tests/**/*.test.js"],
    "web.assets_tests": ["my_module/static/tests/tours/**/*"],
},
# 17
"assets": {
    "web.assets_backend": ["my_module/static/src/**/*"],
    "web.qunit_suite_tests": ["my_module/static/tests/*_tests.js"],
    "web.assets_tests": ["my_module/static/tests/tours/**/*"],
},
```

## Unit test, 18-20 (Hoot): `static/tests/badge_field.test.js`

```js
import { expect, test } from "@odoo/hoot";
import { contains, defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";

class Partner extends models.Model {
    _name = "res.partner";
    name = fields.Char();
    _records = [{ id: 1, name: "alpha" }];
}
defineModels([Partner]);

test("badge shows the value in capitals, a click shows it as typed", async () => {
    await mountView({
        type: "form",
        resModel: "res.partner",
        resId: 1,
        arch: `<form><field name="name" widget="demo_badge"/></form>`,
    });
    expect(".o_demo_badge").toHaveText("ALPHA");
    await contains(".o_demo_badge").click();
    expect(".o_demo_badge").toHaveText("alpha");
});
```

`defineModels` replaces the server: the test never touches the database. `contains(selector).click()` waits for
the element and clicks it. Odoo's own tests in `addons/web/static/tests/views/fields/*.test.js` show more helpers
(`onRpc`, `clickSave`, `fieldInput`).

## Unit test, 17 (QUnit): `static/tests/badge_field_tests.js`

```js
/** @odoo-module **/

import { click, getFixture } from "@web/../tests/helpers/utils";
import { makeView, setupViewRegistries } from "@web/../tests/views/helpers";

let serverData;
let target;

QUnit.module("demo_badge", (hooks) => {
    hooks.beforeEach(() => {
        serverData = {
            models: {
                partner: {
                    fields: { name: { string: "Name", type: "char" } },
                    records: [{ id: 1, name: "alpha" }],
                },
            },
        };
        setupViewRegistries();
        target = getFixture();
    });

    QUnit.test("badge shows the value in capitals, a click shows it as typed", async (assert) => {
        await makeView({
            type: "form",
            resModel: "partner",
            resId: 1,
            serverData,
            arch: `<form><field name="name" widget="demo_badge"/></form>`,
        });
        assert.strictEqual(target.querySelector(".o_demo_badge").textContent, "ALPHA");
        await click(target, ".o_demo_badge");
        assert.strictEqual(target.querySelector(".o_demo_badge").textContent, "alpha");
    });
});
```

## Tour: `static/tests/tours/demo_badge_tour.js`

```js
// 17: add the /** @odoo-module **/ header, and mark check-only steps with isCheck: true
// (on 17 a step without `run` clicks, except the last one).
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("demo_badge_tour", {
    steps: () => [
        { trigger: ".o_demo_badge:contains('DEMO BADGE CUSTOMER')", run: "click" },
        { trigger: ".o_demo_badge:contains('Demo Badge Customer')" },
    ],
});
```

## Python runner: `tests/test_js.py`

18-20:

```python
from odoo.tests import HttpCase, tagged


def hoot_id(text):
    """The id the Hoot runner gives a suite or test; '@<module>' selects all tests of a module."""
    value = 0
    for char in text:
        value = ((value << 5) - value + ord(char)) & 0xFFFFFFFF
    return f"{value:08x}"


@tagged("post_install", "-at_install")
class TestDemoBadgeJs(HttpCase):
    def test_unit(self):
        self.browser_js(
            f"/web/tests?headless&loglevel=2&preset=desktop&timeout=15000&id={hoot_id('@demo_badge')}",
            "", "", login="admin", timeout=600, success_signal="[HOOT] Test suite succeeded",
        )

    def test_tour(self):
        partner = self.env["res.partner"].create({"name": "Demo Badge Customer"})
        self.start_tour(f"/odoo/action-base.action_partner_form/{partner.id}", "demo_badge_tour", login="admin")
```

17 (QUnit filter = the QUnit module name; old URLs):

```python
class TestDemoBadgeJs(HttpCase):
    def test_unit(self):
        # QUnit: run the web suite filtered to the module's QUnit.module name.
        self.browser_js("/web/tests?mod=web&filter=demo_badge", "", "", login="admin", timeout=600)

    def test_tour(self):
        partner = self.env["res.partner"].create({"name": "Demo Badge Customer"})
        self.start_tour(f"/web#model=res.partner&id={partner.id}&view_type=form", "demo_badge_tour", login="admin")
```

What a real run logs:
- 18-20: `[HOOT] Passed 1 tests (2 assertions, ...)` then `[HOOT] Test suite succeeded`.
- 17: `"demo_badge > demo_badge" passed 2 tests.` (QUnit counts assertions).
- Tours: `Tour demo_badge_tour on step: ...` per step (17); `[1/2] Tour demo_badge_tour → Step ...` per step and
  then `tour succeeded` (19).

On 20, installing the module with `-i` and `--test-tags /my_module` also runs Odoo's own `WebSuite`, which picks
the Hoot tests of the modules installed in that run. Keep your own `test_unit` anyway: it also runs on `-u` and on
18 and 19.
