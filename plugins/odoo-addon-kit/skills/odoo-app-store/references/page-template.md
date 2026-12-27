# A store page skeleton that survives the sanitizer

Inline styles only, Bootstrap 5 classes for layout, ASCII text. Replace the placeholders. Section ids (`id="...-why"`)
let a menu of anchors jump inside the page.

```html
<section style="max-width: 1100px; margin: 0 auto; padding: 8px 12px 32px; color: #1e2235;">

  <!-- Hero -->
  <div style="background-color: #1e2235; border-radius: 18px; padding: 40px 36px; color: #ffffff; text-align: center;">
    <span style="display: inline-block; background-color: #f5a623; color: #1e2235; font-weight: 700; font-size: 13px; padding: 5px 14px; border-radius: 20px;">ODOO 17 &#183; 18 &#183; 19 &#183; 20 &nbsp;|&nbsp; COMMUNITY AND ENTERPRISE</span>
    <h1 style="color: #ffffff; font-size: 40px; font-weight: 700; margin: 18px 0 12px;">Module Name: What It Does</h1>
    <p style="font-size: 19px; line-height: 1.55; color: #d6dae8; max-width: 820px; margin: 0 auto;">The problem in one sentence. What the module does about it in one more.</p>
    <!-- Only with live_test_url in the manifest -->
    <div style="display: inline-block; background-color: #ffffff; color: #1e2235; border-radius: 24px; padding: 10px 22px; margin-top: 24px; font-weight: 600;">Try it now: click <span style="color: #f5a623;">Live Preview</span> at the top of this page.</div>
  </div>

  <!-- Key cards -->
  <div class="row" style="margin-top: 26px;">
    <div class="col-md-3 col-sm-6" style="margin-bottom: 16px;">
      <div style="background-color: #f4f6fa; border-radius: 14px; padding: 22px 18px; height: 100%;">
        <img src="ico_one.png" alt="" style="width: 48px; height: 48px;"/>
        <h4 style="font-size: 18px; font-weight: 700; margin: 14px 0 6px;">Benefit</h4>
        <p style="font-size: 14px; color: #5a6072; margin: 0;">One line about it.</p>
      </div>
    </div>
    <!-- three more cards -->
  </div>

  <!-- Video: a YouTube link with a preview image (no embeds) -->
  <div style="text-align: center; margin: 30px 0;">
    <a href="https://www.youtube.com/watch?v=VIDEO_ID"><img class="img-fluid" src="video_preview.png" alt="Video on YouTube" style="border-radius: 16px; max-width: 860px;"/></a>
  </div>

  <!-- Section heading -->
  <h2 id="mod-how" style="font-size: 30px; font-weight: 700; margin: 40px 0 8px; padding-bottom: 12px; border-bottom: 2px solid #e3e6ee;">How it works</h2>

  <!-- Step with screenshot -->
  <div style="margin: 26px 0;">
    <h3 style="font-size: 21px; font-weight: 700;"><span style="display: inline-block; background-color: #1e2235; color: #f5a623; border-radius: 50%; width: 32px; height: 32px; text-align: center; line-height: 32px; margin-right: 10px;">1</span>Step title</h3>
    <p style="font-size: 16px; line-height: 1.6;">What the user does and sees.</p>
    <img class="img-fluid" src="shot_step1.png" alt="Caption" style="border: 1px solid #e3e6ee; border-radius: 12px;"/>
  </div>

  <!-- Comparison table -->
  <table class="table" style="font-size: 15px;">
    <thead><tr><th></th><th>Odoo without it</th><th style="color: #1e2235;">With the module</th></tr></thead>
    <tbody><tr><td style="font-weight: 600;">Situation</td><td>What happens</td><td>What happens instead</td></tr></tbody>
  </table>

  <!-- FAQ item -->
  <div style="background-color: #f4f6fa; border-radius: 12px; padding: 18px 20px; margin-bottom: 14px;">
    <p style="font-weight: 700; margin: 0 0 6px;">Question?</p>
    <p style="margin: 0; color: #5a6072;">Answer.</p>
  </div>

  <!-- Related module card (links to apps.odoo.com stay clickable) -->
  <div class="col-md-4" style="margin-bottom: 18px;">
    <div style="background-color: #f4f6fa; border-radius: 14px; padding: 10px 10px 18px;">
      <img class="img-fluid" src="related_other_module.png" alt="Other module" style="border-radius: 10px;"/>
      <p style="font-weight: 700; margin: 12px 8px 4px;">Other Module Name</p>
      <a href="https://apps.odoo.com/apps/modules/19.0/other_module/" style="color: #d4890c; font-weight: 600; margin: 0 8px;">View on Odoo Apps &#8594;</a>
    </div>
  </div>

  <!-- Changelog entry -->
  <p style="margin: 0;"><span style="background-color: #fdf0d9; border-radius: 10px; padding: 4px 12px; font-weight: 700;">19.0.1.0.1</span> <span style="color: #5a6072;">2026-01-15</span></p>
  <ul><li>What changed, in the buyer's words.</li></ul>

  <!-- Contact -->
  <p>Questions: <a href="mailto:support@example.com">support@example.com</a>. Website: example.com (plain text, not a link).</p>
</section>
```

Tips:

- Write for the buyer: the problem first, then what changes for them; technical details go into the FAQ.
- A table "Odoo without it / with the module" answers "do I even need this?" faster than prose. Claim only what
  the Odoo source shows.
- Keep the changelog in the buyer's words ("Fix: blank screen on Odoo 17"), newest first, per Odoo version.
