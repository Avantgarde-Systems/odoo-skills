---
name: odoo-frontend
description: Write, port and test Odoo 17-20 web client code - Owl field widgets, patches of existing components, client actions, services, assets bundles - with the differences between Owl 2 (17-19) and Owl 3 (20), plus JavaScript unit tests (QUnit on 17, Hoot on 18-20) and tours, run headless in Docker with Chrome so that they really run. Use when the user builds or fixes a widget, a JS patch or a frontend feature in an Odoo addon, ports JS between Odoo versions, gets a blank web client or an Owl error, or asks for JS tests or tours.
argument-hint: "[module path or widget to build]"
---

# Odoo frontend (17-20)

Odoo's web client changes more between versions than its Python. Write each version's JS against that version's
own source, test it in a real browser, and prove the tests can fail.

## 1. Know the version

| | 17 | 18 | 19 | 20 |
|---|---|---|---|---|
| Owl | 2.8 | 2.8 | 2.8 | 3.0 (beta) |
| Module header `/** @odoo-module **/` | required, else blank web client | optional | optional | optional |
| Component props | `static props = {...}` | same | same | `props = useProps({...})` (static props throw) |
| Local state | `useState({...})` | same | same | `proxy({...})` (no `useState` in Owl 3) |
| Names in templates | bare `text` | bare or `this.text` | bare or `this.text` | `this.text` only: bare names render empty, no error |
| Unit tests | QUnit, bundle `web.qunit_suite_tests` | Hoot, `web.assets_unit_tests`, `*.test.js` | same | same |
| Tour step without `run` | clicks (unless `isCheck: true`; last step never acts) | only checks | only checks | only checks |

Details and the Owl 3 replacements (`signal.ref()` for `useRef`, `useListener`, `useEffect` without deps,
`@web/owl2/utils` for `useEnv`/`useSubEnv`/`useLayoutEffect`): `references/owl-versions.md`.

## 2. Copy the closest example from the same version

Before writing a widget, find Odoo's own one of the same kind in that version's source and follow it:
`addons/web/static/src/views/fields/<type>/`, `.../core/`, `.../webclient/`. On 20 most of `web` is already Owl 3,
so its files show the new style; the same path on 19 shows the old one. Read the matching test in
`addons/web/static/tests/` too: it shows the test helpers that exist in that version.

## 3. Write it per version

- One source per version branch. Keep the logic identical and change only the API surface listed above.
- Register in the manifest `assets`: code in `web.assets_backend`; unit tests in `web.qunit_suite_tests` (17) or
  `web.assets_unit_tests` (18+); tours in `web.assets_tests`.
- Patching an existing component (17-20): `patch(Component.prototype, { setup() { super.setup(...arguments); ... } })`
  from `@web/core/utils/patch`. Never copy a whole Odoo component to change one method.
- Templates: `t-out`, never `t-esc` (removed in Owl 3). Use `this.` in new templates on every version: it works on
  17-19 and is required on 20.
- Ready code for a field widget with state, its unit test and a tour on 17, 18/19 and 20:
  `references/owl-versions.md` and `references/js-tests.md`.

## 4. Test in a browser that really runs

Odoo skips browser tests when Chrome or the Python `websocket-client` package is missing, and still reports
"0 failed". The official `odoo` images have neither. Build a test image once per version:

```bash
docker build -f scripts/Dockerfile.browser --build-arg ODOO_VERSION=19.0 -t odoo-browser:19.0 .
```

(`scripts/` is this skill's folder.) It adds Google Chrome (Ubuntu 24.04's `chromium` package is a snap stub that
does not run in a container) and `python3-websocket`. Then run the module's tests with it:

```bash
docker compose run --rm odoo19 odoo -d js19 -i my_module --test-tags /my_module --stop-after-init
```

Give `/var/lib/odoo` a named volume: with an anonymous one, `compose run` loses the compiled asset files and the
tests hang on missing bundles.

Python side (`tests/test_js.py`, `HttpCase`, tagged `post_install`, `-at_install`):
- 17: `self.browser_js("/web/tests?mod=web&filter=<QUnit module name>", "", "", login="admin")`.
- 18+: `self.browser_js("/web/tests?headless&loglevel=2&preset=desktop&id=<hash of '@my_module'>", "", "",
  login="admin", success_signal="[HOOT] Test suite succeeded")`. The hash function is in `references/js-tests.md`.
- Tours on every version: `self.start_tour(url, "tour_name", login="admin")`.

## 5. Prove the tests can fail

Change one expected value, run again and see the test fail; then restore it. A suite that "passes" because it never
ran (filter wrong, bundle not loaded, browser missing) looks the same as a green one. Check the log for
`[HOOT] Passed N tests` (18+) or `"<QUnit module>" passed N tests` (17) with N above 0, not only for "0 failed".

## 6. Open it in the browser

Open each changed screen once per version with the console open. A missing 17 header, a bare name in a 20
template or a `static props` on 20 show up there at once.
