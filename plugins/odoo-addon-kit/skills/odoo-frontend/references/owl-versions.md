# Owl and the web client on Odoo 17-20

Checked by running the same field widget, unit test and tour on Odoo 17.0, 18.0, 19.0 and 20.0 (December 2026).
Owl versions shipped: 2.8.4 on 17, 18 and 19; 3.0.0-beta.2 on 20.

## The same field widget on each version

A `char` field widget that shows the value in capitals and shows it as typed after a click (local state).

### 17 (Owl 2, module header required)

```js
/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class BadgeField extends Component {
    static template = "demo_badge.BadgeField";
    static props = { ...standardFieldProps };

    setup() {
        this.state = useState({ raw: false });
    }

    get text() {
        const value = this.props.record.data[this.props.name] || "";
        return this.state.raw ? value : value.toUpperCase();
    }

    toggle() {
        this.state.raw = !this.state.raw;
    }
}

export const badgeField = {
    component: BadgeField,
    supportedTypes: ["char"],
};

registry.category("fields").add("demo_badge", badgeField);
```

### 18 and 19 (Owl 2)

The 17 file without the header line. Templates for 17-19:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="demo_badge.BadgeField">
        <span class="badge text-bg-primary o_demo_badge" t-on-click="this.toggle" t-out="this.text"/>
    </t>
</templates>
```

### 20 (Owl 3)

```js
import { Component, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class BadgeField extends Component {
    static template = "demo_badge.BadgeField";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.state = proxy({ raw: false });
    }

    get text() {
        const value = this.props.record.data[this.props.name] || "";
        return this.state.raw ? value : value.toUpperCase();
    }

    toggle() {
        this.state.raw = !this.state.raw;
    }
}

export const badgeField = {
    component: BadgeField,
    supportedTypes: ["char"],
};

registry.category("fields").add("demo_badge", badgeField);
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates xml:space="preserve">
    <t t-name="demo_badge.BadgeField">
        <span class="badge text-bg-primary o_demo_badge" t-on-click="this.toggle" t-out="this.text"/>
    </t>
</templates>
```

What breaks on 20 if you keep the Owl 2 style (seen in the test run):
- `static props = {...}` -> `Error: Component "BadgeField" defines a static "props" or "defaultProps", which Owl 3
  ignores. Declare the props schema through "useProps" instead`.
- `t-out="text"` (no `this.`) -> renders nothing, no error. A Hoot test waiting for the text times out.
- `import { useState } from "@odoo/owl"` -> Owl 3 does not export it.

## Owl 3 (Odoo 20) API

Exports of `@odoo/owl` on 20: `Component`, `xml`, `mount`, `App`, `EventBus`, `markup`, `markRaw`, `toRaw`,
`proxy`, `signal`, `computed`, `asyncComputed`, `effect`, `batched`, `untrack`, `useProps`, `t` and `types`
(prop schema), `useEffect`, `useImmediateEffect`, `useListener`, `useOnChange`, `onWillStart`, `onMounted`,
`onWillUpdateProps`, `onWillPatch`, `onPatched`, `onWillUnmount`, `onWillDestroy`, `onError`, `Portal`,
`Suspense`, `ErrorBoundary`, `Plugin`, `usePlugin`, `providePlugins`, `useScope`, `useApp`, `useConfig`.

| Owl 2 (17-19) | Odoo 20 |
|---|---|
| `static props = { ...standardFieldProps }` | `props = useProps({ ...standardFieldProps })`; typed props with `t`: `t.string().optional()`, `t.object().optional({})` |
| `useState({...})` | `proxy({...})` |
| `useRef("input")` + `t-ref="input"` | `input = signal.ref()` + `t-ref="this.input"` |
| `useExternalListener(target, "click", fn)` | `useListener(target, "click", fn)` |
| `useEffect(fn, () => [deps])` | `useEffect(fn)` re-runs when the reactive values it read change; the Owl 2 form is `useLayoutEffect` from `@web/owl2/utils` |
| `useEnv()`, `useSubEnv()`, `onWillRender` | from `@web/owl2/utils` (compatibility layer); `this.env` still works in components |
| `t-esc` | `t-out` (`t-esc` is removed) |
| bare names in templates | `this.` prefix |

Odoo 20 loads `web/static/src/owl2/owl3_compatibility_layer.js` after Owl, so `this.env` and the helpers above keep
working; new code should still use the native Owl 3 forms. Odoo's own field widgets in
`addons/web/static/src/views/fields/` are the best examples (char, boolean, badge, datetime).

## The same on every version

- Registries: `registry.category("fields").add(name, { component, supportedTypes, extractProps })`, also
  `"actions"`, `"systray"`, `"services"`, `"web_tour.tours"`.
- `patch(Target.prototype, { setup() { super.setup(...arguments); ... } })` from `@web/core/utils/patch`
  (object form, no patch name).
- `useService("orm")`, `useService("action")`, `useService("notification")` from `@web/core/utils/hooks`.
- Website/public pages: 19 and 20 have the `Interaction` class (`@web/public/interaction`, registry
  `public.interactions`); 19 still has the legacy `publicWidget`, 20 does not. 17 and 18 have only `publicWidget`.
- Odoo 20 ships no jQuery, no QUnit and no underscore in the backend.
