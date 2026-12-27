---
name: odoo-app-store
description: Prepare and publish Odoo addons on the Odoo Apps store (apps.odoo.com) - manifest keys, repository and branch layout, the static/description page (index.html) that survives the store's sanitizer, icons and banners, prices, licences, Live Preview, and updating a published module. Use when the user wants to sell or publish an Odoo module, write or fix its store page, or asks why the store page looks broken or did not update.
---

# Publishing addons on the Odoo Apps store

Learned from publishing about 75 addons on four Odoo versions. Store rules change: the vendor guidelines at
https://apps.odoo.com/apps/vendor-guidelines are the authority; quote them to the user when a rule matters.

## How the store sees your code

- You register a **git repository and one branch per Odoo version** (`17.0`, `18.0`, ...). The store scans every
  folder with a `__manifest__.py` in that branch and publishes **each one as its own listing**. Keep unfinished
  modules out of the version branches (work on other branches) or they get published.
- Private GitHub repositories work: give the store's GitHub user read access, as the vendor page explains.
- The store re-reads a module when its **`version` changes**. Every change that must reach the store (code, page,
  images, price) needs a version bump: `<odoo>.<major>.<minor>.<patch>`, for example `19.0.1.2.3`. Then rescan the
  branch from the vendor dashboard.
- Odoo Online cannot install custom Python modules. Say "Odoo.sh and on-premise" on the page.

## Manifest keys the store uses

See `references/manifest.md` for a full example. The important ones:

- `name` (the listing title; put the words buyers search for in it), `summary` (subtitle), `category`.
- `author` (vendor name), `website` (the author name links to it), `support` (an e-mail address).
- `license`: `LGPL-3` for free modules is the usual choice; paid modules use `OPL-1` (Odoo Proprietary License).
- `price` and `currency` (`"EUR"` or `"USD"`) only for paid modules.
- `images`: the cover, usually `["static/description/banner.png"]`. An animated GIF works as well.
- `live_test_url`: shows a **Live Preview** button that opens this URL (a demo you host).

## The store page: `static/description/index.html`

The store renders this HTML inside its own page and cleans it first. What works:

- English, plain ASCII text (use HTML entities for anything else).
- Inline `style` attributes and Bootstrap 5 classes (`row`, `col-md-6`, `d-flex`, `rounded`, ...).
- Images from the same folder: `<img src="screenshot_1.png"/>`.
- Links: YouTube (canonical `https://www.youtube.com/watch?v=...`), Microsoft Teams, `mailto:` and `skype:`, and
  pages on apps.odoo.com itself (your other modules).

What does not work:

- **External links.** The guidelines allow only the link types above and say other external links are
  invalidated. No links to your website, GitHub or other stores, and no promotion or advertising of other
  platforms in the description or the manifest. Write your site as plain text if you mention it.
- **JavaScript** of any kind, external stylesheets, `<style>` blocks you rely on, web fonts.
- Some CSS does not survive the sanitizer. In our pages these broke or vanished: the `background:` shorthand (use
  `background-color`), gradients, `box-shadow`, `overflow`, and the `border-left:` shorthand. Prefer simple
  properties: `background-color`, `border`, `border-radius`, `padding`, `margin`, `color`, `font-size`.

`references/page-template.md` has a tested skeleton (hero, cards, steps with screenshots, comparison table, FAQ,
related modules, changelog, contact). Preview it locally before pushing: Odoo shows the same page on the module
form in Apps (with the module list updated), which catches most layout problems.

## Images

- `static/description/icon.png`: a real square PNG, 128 to 140 px (ours are 140 x 140); Odoo also uses it as the
  module icon.
- Banner/cover: 2:1 works well (ours are 1120 x 560); keep text large, it is shown small in the store grid.
- Screenshots: real screens of the module, cropped to the relevant part, with a caption under each.
- Keep files small (quantize flat images to 128-256 colours): the store downloads every image of every version.

## Store rules worth repeating to the user

- No obfuscated code, no license keys, no telemetry, no hidden network calls, no downloads at runtime.
- No new Python dependencies the user would have to install, unless the page says so clearly; better none.
- Document every network call the module makes (to which host, when) on the page.
- Translations do not change the store page (it is English), but they are a selling point inside Odoo.

## Checklist before a release

1. Module installs on a fresh database, tests pass on that version (see `odoo-module-testing`).
2. `version` bumped on every branch you changed.
3. `index.html`: ASCII only, no external links except the allowed kinds, images exist, previewed locally.
4. Square `icon.png`, cover image listed in `images`.
5. Paid: `price`, `currency`, `license: "OPL-1"`. Free: no price, open licence.
6. Push the version branches, rescan them in the vendor dashboard, open the live page and check it.
