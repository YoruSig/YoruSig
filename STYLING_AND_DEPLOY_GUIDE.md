# GitHub Profile README Styling & Deployment Guide (`YoruSig`)

This guide explains how the **`YoruSig`** GitHub Profile README (`README.md`) achieves a cohesive Japanese **Washi by Day, Yoru by Night** visual showcase within GitHub's strict Markdown/HTML sanitizer, how it compares to and pairs with the **`yorusig.github.io`** GitHub Pages site, and how to customize and deploy it locally without exposing private or machine-specific paths.

> **Status:** The handle **`YoruSig`** (verified) and Pages domain **`yorusig.github.io`** are in use, and every placeholder in `README.md` and `assets/*.svg` has been filled in. The `[YOUR_...]` / `YOUR_...` token names below are kept only as a reference for which fields exist, in case you ever reuse this template. The tables in Section 4 describe the original template, before the placeholders were filled in.


> **Palette update:** The README's light-mode SVGs now use the **Sakura** palette (blossom cream `#FFF6F7`, plum ink `#33232F`, deep sakura `#A8325B`, plum `#74428A`), and dark mode keeps **Yoru**. GitHub picks one image per colour mode via `<picture>` + `prefers-color-scheme`. The banners also include an ink-brush stroke that draws in, a typing-style reveal of the headline (CSS `clip-path` with `steps()`), and, in dark mode, a brief magenta/cyan glitch flicker on "YoruSig". All of it is pure SVG-internal CSS `@keyframes`, and it stops under `prefers-reduced-motion: reduce`. The full 9-theme picker lives on the GitHub Pages site, where real CSS and JavaScript are allowed.

---

## 1. Why Custom CSS & JS Are Stripped in GitHub Profile READMEs

When GitHub renders any repository `README.md` (including the special profile repository `YoruSig/YoruSig`), it passes the output through its server-side **`html-pipeline`** and **`SanitizationFilter`** (built on top of Ruby's `Sanitize` / GitHub's GFM renderer) before sending HTML to the browser. This exists to prevent Cross-Site Scripting (XSS), clickjacking, UI redressing, and layout interference with GitHub's own page chrome.

As a result, GitHub's sanitizer **strips or neutralizes** the following constructs in `README.md`:

- **Stylesheets & CSS rules:** `<style>...</style>` blocks and `<link rel="stylesheet" ...>` tags are removed completely.
- **Inline styles & CSS hooks:** `style="..."` attributes, `class="..."` attributes, and `id="..."` styling hooks are stripped from elements.
- **JavaScript & event handlers:** `<script>...</script>` tags, inline `on*= ` event attributes (`onclick`, `onload`, `onerror`, etc.), and dangerous URI schemes (`javascript:`, `vbscript:`, `data:text/html`) are stripped.
- **Interactive / embedded elements:** `<iframe>`, `<object>`, `<embed>`, `<form>`, `<input>`, `<button>`, `<textarea>`, and `<select>` are disallowed.
- **Inline `<svg>` markup:** Raw `<svg>...</svg>` pasted directly into `README.md` is stripped by the HTML sanitizer. Custom SVGs must live as separate `.svg` files (such as `assets/banner-light.svg`) and be embedded via `<picture>` or `<img>`.

### GFM's HTML-Block Parsing Rule

GitHub Flavored Markdown (GFM) also enforces a strict separation between Markdown and raw HTML container blocks (`<table>`, `<td>`, `<th>`, `<div>`, `<details>`):

- Once GFM enters an HTML block, **Markdown syntax inside that block is not parsed** (unless isolated by blank lines in specific CommonMark cases, which behaves inconsistently inside tables and `<details>`).
- Writing `**bold**`, `[link](https://example.com)`, `` `code` ``, or `### Heading` inside `<td>...</td>` or `<details>...</details>` risks rendering literal asterisks, brackets, or backticks on GitHub.
- For this reason, `YoruSig/README.md` uses **pure allowed HTML** (`<strong>`, `<em>`, `<code>`, `<a href="...">`, `<ul>`, `<li>`, `<br>`) inside every `<table>`, `<div>`, and `<details>` block.

### Avoiding Fragile Heading `#anchor` Links

GitHub auto-generates heading slugs by lowercasing text and stripping/collapsing punctuation and non-ASCII characters. Headings containing decorative kanji or slashes (for example `## 序 · Overview` or `## 創 · Featured Works`) produce non-obvious or shifting `#anchor` slugs. `YoruSig/README.md` therefore avoids internal `#anchor` links to decorative headings and links directly to external URLs or repository files (`STYLING_AND_DEPLOY_GUIDE.md`).

---

## 2. How GitHub README Styling Alternatives Work (Including Animated SVGs)

Even without `<style>`, `style=`, or `<script>` in `README.md`, you can still build a clean, theme-aware, animated showcase using three GitHub-supported mechanisms:

### A. Automatic Light & Dark Theme Switching (`<picture>` + `prefers-color-scheme`)

GitHub supports the standard HTML5 `<picture>` element with `<source media="(prefers-color-scheme: ...)">` so a single README automatically swaps graphics to match the visitor's GitHub Light or Dark theme:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
  <img src="assets/banner-light.svg" alt="YoruSig — Japanese Sakura Light and Yoru Night Developer Portfolio Banner" width="1200">
</picture>
```

- **Why not `#gh-dark-mode-only` / `#gh-light-mode-only`?** Legacy URL hash suffixes (`image.svg#gh-dark-mode-only`) were deprecated by GitHub in favor of `<picture>` + `<source media="(prefers-color-scheme: ...)">`, which follows standard browser media-query behavior and works reliably across themes.
- **Fallback `<img>` best practices:** Always include exactly one `<img>` fallback inside `<picture>` with a descriptive, non-empty `alt` attribute and a `width` attribute (omitting a mismatched fixed `height` lets mobile viewports scale the image proportionally without distortion).

### B. Permitted HTML Layout Tags & Per-Tag Attributes

GitHub's `SanitizationFilter` allows a focused subset of structural HTML tags and legacy layout attributes:

| Tag(s) | Permitted Styling / Layout Attributes | Notes & Restrictions |
|---|---|---|
| `<p>`, `<div>`, `<h1>`–`<h6>`, `<table>`, `<tr>` | `align` (`left`, `center`, `right`) | Ideal for centering the hero pitch, contact links, and footer; `width`/`height` on `<table>` are stripped. |
| `<th>`, `<td>` | `align`, `valign` (`top`, `middle`, `bottom`), `colspan`, `rowspan` | Used for the 2-column Featured Works grid; `width`/`height` on `<td>`/`<th>` are stripped. |
| `<img>` | `src`, `alt`, `title`, `width`, `height` | Served through GitHub's Camo image proxy. |
| `<source>` | `media`, `srcset` | Used inside `<picture>` for `(prefers-color-scheme: dark)` / `(prefers-color-scheme: light)`. |
| `<a>` | `href`, `title` | **`target` and `rel` are stripped/rewritten** by GitHub — omit them from `README.md`. |
| `<details>`, `<summary>` | `open` (on `<details>`) | Creates native collapsible sections (used for `歴 · Highlights & Journey`) with zero JS. |
| `<kbd>`, `<code>`, `<blockquote>`, `<sub>`, `<sup>`, `<hr>` | *(none needed)* | `<kbd>` renders crisp keycap-style stack pills; `<code>` gives clean monospace tags; `<blockquote>` frames the overview ethos. |

### C. The SVG CSS Loophole (Animated Japanese Graphics Without External CSS)

While GitHub strips `<style>` from `README.md`, **standalone `.svg` files stored in `assets/` and embedded via `<picture>` / `<img>` are rendered as images by the browser (proxied via GitHub's Camo CDN)**. Inside an SVG image document, CSS `<style>` blocks and `@keyframes` animations remain intact:

- **What works inside `assets/*.svg`:**
  - Embedded `<style>` rules with `@keyframes` animations (e.g., drifting sakura petals, gliding ukiyo-e waves, subtle hanko seal breathing, Tokyo neon shimmer, and restrained micro-glitch lines).
  - Cross-platform CJK + Latin system font stacks (`-apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic", "Noto Sans JP", sans-serif`) or vector `<path>` glyphs for critical kanji like the `夜` hanko seal so glyphs never render as missing-font boxes ("tofu").
  - Explicit `xmlns="http://www.w3.org/2000/svg"`, `viewBox`, and generous internal padding so GitHub's Camo raster/image pipeline never clips typography.
  - Full **WCAG AA contrast** between every `<text>` fill and its enclosing canvas `<rect>` across both `*-light.svg` (Sakura `#FFF6F7` / `#FCEAEE` with Plum Ink `#33232F`) and `*-dark.svg` (Yoru Indigo `#0B0E1A` / `#13182B` with Moonlit Ivory `#EDF2FF`).
- **Mandatory safety & accessibility rules inside `assets/*.svg`:**
  - **Reduced motion:** Every animated SVG MUST include `@media (prefers-reduced-motion: reduce)` to disable `@keyframes` animations (`animation: none !important; transform: none !important;`).
  - **Zero active scripts or external fetches:** GitHub Camo and Content Security Policy (CSP) block external fetches and scripting inside SVG images. Never use `<script>`, `<foreignObject>`, `on*=` attributes, `@import`, `url(https://...)`, or `<image href="http...">`.
  - **Self-contained reliability:** Keeping all banners, pillar cards, and dividers as local `assets/*.svg` files also avoids flaky third-party dynamic stat servers (`vercel.app`, external streak cards) that frequently time out or break theme contrast.

---

## 3. GitHub Profile README vs. GitHub Pages (`yorusig.github.io`)

If you want full CSS stylesheets, custom layouts, and interactive JavaScript beyond what GitHub Profile READMEs allow, **GitHub Pages** is the official companion solution.

| Capability | GitHub Profile README (`YoruSig/YoruSig`) | GitHub Pages (`yorusig.github.io`) |
|---|---|---|
| **HTML & CSS Freedom** | Strictly filtered GFM + allowlisted HTML subset; `<style>`, `<link>`, `style=`, `class=`, `id=` stripped | Full semantic HTML5 and unrestricted CSS (`styles.css` with custom properties, `:root`, `:has()`, etc.) |
| **JavaScript & Interactivity** | Completely stripped (`<script>`, `on*=`, `<button>`, `<form>` disallowed) | Full client-side JS (`script.js` for theme toggle, motion Pause/Play, mobile drawer, project filters, scrollspy) |
| **Typography & Vertical Text** | Native Markdown typography + `<kbd>`/`<code>`; vertical kanji marginalia requires standalone SVGs | Full CSS typography scale, `writing-mode: vertical-rl`, `text-orientation: upright`, and custom CSS variables |
| **Animations** | Only inside standalone `assets/*.svg` files via SVG `<style>` + `@keyframes` | Full CSS `@keyframes` animations + JS-controlled ambient motion toggle (`prefers-reduced-motion` aware) |
| **Light / Dark Theme Control** | Automatic OS/GitHub preference only via `<picture>` + `prefers-color-scheme` | Automatic OS `prefers-color-scheme` **plus** interactive `[data-theme]` toggle persisted in `localStorage` |
| **Responsive Layout** | Linear Markdown flow + basic `<table>` columns (`width` on `<td>` stripped) | Mobile-first CSS Grid & `subgrid`, responsive breakpoints, fluid `clamp()` sizing, and sticky header |
| **Custom Domain & Hosting** | Hosted exclusively on `https://github.com/YoruSig` | Hosted on `https://yorusig.github.io` with optional custom domain (`CNAME`) and `.nojekyll` static serving |
| **Setup Effort** | Single `README.md` + `assets/*.svg` in special `YoruSig/YoruSig` repo | Dedicated `YoruSig/yorusig.github.io` repository with `index.html`, `styles.css`, `script.js`, and GitHub Pages enabled |

### How Both Deliverables Work Together

Rather than duplicating or competing with one another, the two repositories act as a **two-stage visitor funnel** under one unified **Washi by Day, Yoru by Night** design system:

1. **Stage 1 — GitHub Profile Funnel (`https://github.com/YoruSig`):** Visitors landing on your GitHub profile see an immediate 15-second visual summary (`banner-*.svg`, `序` Overview, `craft-*.svg`, `創` Featured Works, `技` Stack, `歴` collapsible Journey, `divider-*.svg`, `縁` Connect) with a prominent hero link to **`https://yorusig.github.io`**.
2. **Stage 2 — Full Interactive Portfolio (`https://yorusig.github.io`):** Visitors clicking through arrive at a matching semantic HTML5/CSS/JS site with a 9-palette colour-theme picker (Yoru default, Washi, Sakura, Matcha, Ai-zome, Kurenai, Fuji, Sumi-e, Neon Tokyo), ambient sakura motion controls, filterable project cards, and links right back to **`https://github.com/YoruSig`** and **`https://github.com/YoruSig/YoruSig`**.

---

## 4. Local Customization & Deployment Steps

Nothing in this workspace is pushed to GitHub automatically. Follow these steps locally before publishing.

### Step 1: Case-Sensitive Username & Domain Swap (`YoruSig` and `yorusig.github.io`)

GitHub profile URLs preserve mixed case (`YoruSig`), whereas GitHub Pages user-site domains and repository names are lowercase (`yorusig.github.io`). If your GitHub username is not `YoruSig`, perform **two separate case-sensitive search-and-replaces**:

1. **Mixed-case handle:** `YoruSig` → `<YourHandle>`
2. **Lowercase Pages domain:** `yorusig.github.io` → `<yourhandle>.github.io`

Check every file in the `YoruSig/` profile repository, including **every SVG file in `assets/`**:

| File | Contains `YoruSig` / `yorusig.github.io`? | Contains `[YOUR_...]` / `YOUR_...` Placeholders? | Notes |
|---|---|---|---|
| `README.md` | Yes (`YoruSig`, `yorusig.github.io`) | Yes | Hero, links, project repo URLs, stack, timeline, footer |
| `STYLING_AND_DEPLOY_GUIDE.md` | Yes (`YoruSig`, `yorusig.github.io`) | Yes (documented examples) | Update if adapting this guide to your own handle |
| `assets/banner-light.svg` | Yes (`YoruSig`, `yorusig.github.io`) | Yes (`[YOUR_ROLE_OR_HEADLINE]`) | Sakura Light hero banner |
| `assets/banner-dark.svg` | Yes (`YoruSig`, `yorusig.github.io`) | Yes (`[YOUR_ROLE_OR_HEADLINE]`) | Yoru Night hero banner |
| `assets/craft-light.svg` | No | Yes (`[YOUR_PILLAR_1_TITLE]`..`3`, summaries) | Sakura Light 3-pillar card strip |
| `assets/craft-dark.svg` | No | Yes (`[YOUR_PILLAR_1_TITLE]`..`3`, summaries) | Yoru Night 3-pillar card strip |
| `assets/divider-light.svg` | No | No | Sakura Light ukiyo-e wave divider |
| `assets/divider-dark.svg` | No | No | Yoru Night sakura + cyan wave divider |

*(Also update `../yorusig.github.io/` — see `../yorusig.github.io/README.md` for its matching swap checklist and folder rename to `<yourhandle>.github.io`.)*

### Step 2: Replace All Personal Content Placeholders

All unprovided personal details use two consistent placeholder formats so nothing is fabricated:

- **Display placeholders (`[YOUR_...]`):** Replace bracketed tokens in `README.md` and `assets/banner-*.svg` / `assets/craft-*.svg`, such as:
  - `[YOUR_NAME_OR_TITLE]`, `[YOUR_ROLE_OR_HEADLINE]`, `[YOUR_SHORT_PITCH]`, `[YOUR_SHORT_BIO]`
  - `[YOUR_LOCATION]`, `[YOUR_AVAILABILITY]`, `[YOUR_CURRENT_FOCUS]`, `[YOUR_EXPLORING_OR_LEARNING]`
  - `[YOUR_PILLAR_1_TITLE]`, `[YOUR_PILLAR_1_SUMMARY]` (through pillar 3 in `assets/craft-light.svg` and `assets/craft-dark.svg`)
  - `[YOUR_PROJECT_1_NAME]`, `[YOUR_PROJECT_1_SUMMARY]`, `[YOUR_PROJECT_1_TECH_1]`..`3`, `[YOUR_PROJECT_1_HIGHLIGHT]` (through project 4)
  - `[YOUR_LANG_1]`..`4`, `[YOUR_FRONTEND_1]`..`3`, `[YOUR_BACKEND_1]`..`3`, `[YOUR_TOOLING_1]`..`3`
  - `[YOUR_STAT_1_LABEL]` / `[YOUR_STAT_1]`..`3`, `[YOUR_EXPERIENCE_1_PERIOD]`..`IMPACT`..`3`, `[YOUR_CONNECT_CTA]`
- **URL / handle placeholders (`YOUR_...`, bracket-free inside `href`):** Replace unbracketed tokens in `README.md` links so URLs stay syntactically valid:
  - `YOUR_EMAIL@example.com`
  - `YOUR_PROJECT_1_REPO`..`YOUR_PROJECT_4_REPO`, `YOUR_PROJECT_1_DEMO_URL`..`YOUR_PROJECT_4_DEMO_URL`
  - `YOUR_LINKEDIN_HANDLE`, `YOUR_X_HANDLE`

### Step 3: Validate Locally Before Pushing

Run the automated test suite from inside your local `YoruSig` directory (replace `<your-workspace>` with your parent folder):

```bash
cd "$HOME/<your-workspace>/YoruSig"
python3 -m unittest discover -s tests -p "test_*.py" -v
```

This verifies GitHub `SanitizationFilter` tag/attribute compliance, balanced `<picture>` elements, zero raw Markdown inside HTML blocks, valid SVG XML, `prefers-reduced-motion` rules, WCAG AA contrast across light/dark SVGs, and zero local path leaks.

### Step 4: Create `YoruSig/YoruSig` on GitHub & Push

GitHub only displays a repository as your Profile README when the repository name **exactly matches your GitHub username** (`YoruSig/YoruSig`), is **Public**, and contains a `README.md` at the root.

1. **Create the special profile repository on GitHub:**
   - Open `https://github.com/new` while signed in as `YoruSig` (or your swapped handle).
   - Set **Repository name** to `YoruSig` (GitHub will show a banner confirming *"YoruSig/YoruSig is a special repository that you can use to add a README.md to your GitHub profile"*).
   - Set visibility to **Public**.
   - Leave **Add a README file** unchecked (so your local `README.md` commits cleanly without a merge conflict).
   - Click **Create repository**.
2. **Initialize, commit, and push from your local `YoruSig` directory:**

   ```bash
   cd "$HOME/<your-workspace>/YoruSig"
   git init -b main
   git add README.md STYLING_AND_DEPLOY_GUIDE.md assets
   git commit -m "feat: add Japanese-style GitHub Profile README for YoruSig"
   git remote add origin https://github.com/YoruSig/YoruSig.git
   git push -u origin main
   ```

   *(Note: `tests/` can be included or kept local — it does not affect how GitHub renders `README.md`.)*

### Step 5: Verify Light & Dark Themes on GitHub

After pushing:

1. Visit **`https://github.com/YoruSig`** and confirm the banner, `序` craft pillars, `創` 2-column project table, `技` stack pills, `歴` collapsible `<details>` block, and `縁` wave divider all render cleanly with zero raw HTML or Markdown artifacts.
2. **Test both themes:**
   - Open GitHub **Settings → Appearance → Theme mode**.
   - Switch between **Day (Light default)** to verify the **Sakura** SVGs (`banner-light.svg`, `craft-light.svg`, `divider-light.svg`) and **Night (Dark default)** to verify the **Yoru Night** SVGs (`banner-dark.svg`, `craft-dark.svg`, `divider-dark.svg`), or use **Sync with system** and toggle your OS appearance.
3. **Test reduced motion:** Enable your OS *Reduce motion* accessibility setting and reload `https://github.com/YoruSig` to confirm SVG wave, sakura petal, and micro-glitch animations pause cleanly.
4. **Deploy the companion Pages site:** Follow `../yorusig.github.io/README.md` to publish `https://yorusig.github.io` so every portfolio link in your Profile README resolves live.
