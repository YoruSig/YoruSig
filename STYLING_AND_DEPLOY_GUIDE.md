# GitHub Profile Styling & Deployment Guide (`YoruSig`)

This explains how the **`YoruSig/YoruSig`** profile README is built to look like the website at **`https://yorusig.github.io`**, even though GitHub READMEs can't use custom CSS, and how to edit and redeploy it.

---

## 1. Why custom CSS & JS don't work in a README

GitHub renders `README.md` through its **`html-pipeline`** and **`SanitizationFilter`**, which prevents XSS and stops README content from breaking GitHub's own page. The sanitizer removes:

- `<style>…</style>` blocks and `<link rel="stylesheet">` tags
- inline `style="…"` attributes, plus `class` and `id` styling hooks
- `<script>` tags, `on*=` event handlers, and `javascript:` URLs
- inline `<svg>` markup, `<iframe>`, `<form>`, `<input>` and `<button>`

What survives: Markdown, a small set of HTML tags (`<p align>`, `<a>`, `<img>`, `<picture>`, `<source>`, `<details>`, `<sub>`, …) and **images**.

## 2. The trick: the page is made of SVG "components"

An SVG file shown as an image **can** carry its own `<style>`, CSS `@keyframes` animations and even fonts, because GitHub serves it as an isolated image. So every section of the website is redrawn as an SVG:

| Component | Mirrors on the website |
|---|---|
| `hero` | header bar, kanji badge, Mincho "YoruSig", typing headline, Identity/Focus box, moon art frame with hanko seal and petals |
| `overview`, `workshop`, `stack`, `focus`, `connect` | the 序 創 技 歴 縁 sections: kanji stamp, kicker, Mincho title, ink-brush stroke, vertical text, cards and tag chips |
| `now` | 今 card built from `data/now.json` |
| `btn-*`, `seal-*` | the buttons and the 9-theme picker (each seal opens `yorusig.github.io/?theme=…`) |
| `divider`, `footer` | seigaiha wave divider and footer |
| `stats`, `haiku`, `snake` | living cards rebuilt daily (see §4) |

All the static components live in **`assets/ui/`** as pairs, and the README picks one per GitHub theme:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/ui/stack-dark.svg">
  <img src="assets/ui/stack-light.svg" width="100%" alt="技 Technical Stack: …">
</picture>
```

- `*-light.svg` uses the **Sakura** palette (`#FFF6F7` / `#33232F` / `#A8325B` / `#74428A`).
- `*-dark.svg` uses the **Yoru** palette (`#0B0E1A` / `#EDF2FF` / `#F48FB1` / `#38BDF8`).

**Fonts:** headings use **Shippori Mincho** (SIL OFL, `assets/fonts/OFL.txt`). Each SVG embeds a tiny subset containing *only its own characters* as a `data:` font, which is allowed inside an image. Body text uses the visitor's system sans and mono fonts, just like the website.

**Motion:** the typing headline, brush draw-in, falling petals, haiku ink-in and the dark-mode glitch are CSS `@keyframes` inside each SVG, and they're all wrapped in `prefers-reduced-motion` rules. If a visitor asks for reduced motion, they see the complete static text.

**Accessibility:** every image has descriptive alt text. A collapsible **Text version** at the bottom of the README repeats all the content as real text.

## 3. Editing content

1. Edit the data:
   - `data/profile.json`: hero, sections, workshop cards, stack, focus areas, connect text, themes
   - `data/now.json`: the 今 Now card
   - `data/haiku.json`: the haiku rotation
2. Regenerate (needs `fonttools[woff]`):
   ```bash
   uv run --with 'fonttools[woff]' python3 scripts/build_profile.py --static --readme
   ```
   Or with pip: `pip install "fonttools[woff]"`, then `python3 scripts/build_profile.py --static --readme`.
3. Run the tests: `python3 -m unittest discover -s tests -v` (the tests stay local and aren't published).
4. Commit and push. Pushing also triggers the living-card workflow.

> If you add new Japanese characters to Mincho text, they must exist in `assets/fonts/shippori-mincho-*.woff2`. That file is a subset: Latin, all kana, and the characters in `data/*.json` at build time. Missing glyphs fall back to the system Mincho/serif font.

## 4. Living cards (stats, haiku, snake)

**`.github/workflows/profile-cards.yml`** runs daily at 03:17 UTC, on every push to `main`, and on demand (Actions → *Profile cards* → *Run workflow*, or `gh workflow run profile-cards.yml`). It:

1. draws the contribution snake with `Platane/snk/svg-only@v3` in Sakura and Yoru colours;
2. runs `scripts/build_profile.py --dynamic` to fetch public GitHub data (GraphQL, using the built-in `GITHUB_TOKEN`) and render the **統 stats** card (contributions, streaks, repos, stars, top languages) and the **句 haiku of the day**;
3. publishes `dist/` to the **`output`** branch. `main` gets no daily bot commits.

The README loads these from `https://raw.githubusercontent.com/YoruSig/YoruSig/output/…`.

## 5. README vs. GitHub Pages

| | Profile README (`YoruSig/YoruSig`) | Website (`yorusig.github.io`) |
|---|---|---|
| Styling | SVG components (CSS inside images) | Real CSS, JavaScript and web fonts |
| Themes | Sakura (light) / Yoru (dark), automatic | 9-theme picker, saved per visitor |
| Text | In images, plus a text version | Real, selectable text |
| Interactivity | Links on images | Full: picker, menus, scroll effects |

If you ever want full CSS control in one place, the website is the right tool. The README is a GitHub-friendly mirror of it.
