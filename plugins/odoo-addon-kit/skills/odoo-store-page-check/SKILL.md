---
name: odoo-store-page-check
description: Check an Odoo version branch before pushing it to the Odoo Apps store - every module's manifest (keys, version series and bump against the published branch, licence and price, data files, images), icon, and the static/description/index.html page against the store's rules (allowed links only, no scripts, CSS the sanitizer drops, local images, ASCII text) - then preview the pages and fix what blocks a clean release. Use before pushing or rescanning a store branch, when a store page looks broken or did not update, or when the user asks to review store listings.
argument-hint: "[branch folder] [published branch, e.g. origin/19.0]"
---

# Check a store branch before release

The store publishes every folder with a `__manifest__.py` in the branch, updates a listing only when its
`version` changes, and sanitizes the description page. One forgotten bump or link costs a rescan cycle.

## 1. Run the check

```bash
python3 scripts/store_check.py <branch folder> --base origin/19.0
```

(`scripts/` is this skill's folder; `git fetch` first so the base is current; `--series 19.0` when the folder is
not on a branch named like `19.0`; `--only mod_a,mod_b` to limit.) Per module it reports:

- **Errors** (block the release): missing manifest keys, version not `<series>.x.y.z` or not matching the branch,
  **files changed since the base but version not bumped**, unknown licence, price without currency, listed data
  files or images missing, icon missing / not PNG / not square, page missing, scripts, event handlers, forms,
  iframes, `<style>`/`<link>` tags, links other than apps.odoo.com, `https://www.youtube.com/...`, Teams,
  `mailto:` and `skype:`, remote or missing images.
- **Warnings**: CSS the sanitizer drops (`background:` shorthand, gradients, `box-shadow`, `overflow`,
  `border-left:` shorthand, fixed positioning, `url()`), non-ASCII characters (use entities such as `&#183;`),
  URLs written as text, missing `website`/`images`, external Python dependencies, new modules (they become new
  listings), images over 1 MB.

## 2. Fix

- Bump `version` (patch for page or text changes) in every module whose files changed; never bump without a
  change, and never lower a version.
- Replace forbidden links: your website and GitHub become plain text; other modules of yours link to
  `https://apps.odoo.com/apps/modules/<series>/<module>/`; videos to `https://www.youtube.com/watch?v=...`.
- Move images next to `index.html` and reference them by file name.
- Replace dropped CSS with simple properties (`background-color`, `border`, `border-radius`, `padding`, `color`).
- Unfinished modules do not belong on the version branch: move them to a work branch before pushing.

See the odoo-app-store skill for the page template, manifest keys and the store's rules in full.

## 3. Preview

For pages you changed, render them the way buyers will see them: install the module list in a local database
of that version (Apps > Update Apps List), open the module's form in Apps, and look at the description; or open
`index.html` in a browser with Bootstrap 5 loaded. Check images, the hero and the tables on a narrow window too.

## 4. Report

List per module: errors fixed, warnings left on purpose, version before and after. Then the push and the rescan
are the user's steps: push the branch, open the vendor dashboard on apps.odoo.com, rescan the repository branch,
and open the live page of each changed module.
