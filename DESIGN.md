# MaskDock Design Constitution

## 1. Brand Color Tokens (60-30-10)
- **60% Deep Obsidian (`#0B1220`)**: Primary background canvas, brand icon container, Shadow DOM airlock base.
- **30% Ice White (`#F8FAFC`)**: Primary dark-mode typography, light-mode canvas, crisp geometric "M" monogram.
- **10% Electric Cobalt (`#2563EB`)**: Primary CTAs, active segmented controls, dock-lock accent bar, Pro badges.
- **Active Shield Emerald (`#10B981`)**: Active pulse dot, protection notch, ghost-rehydration underline (`#34D399` text on dark / `#065F46` text on light / `#047857` solid buttons for WCAG AA >= 4.5:1).
- **Surfaces & Borders**: Dark card `#111827`, surface `#1E293B`; Light card `#FFFFFF`, surface `#F1F5F9`.

## 2. Single-Source Logo (`extension/icons/logo.svg`)
- Rounded obsidian square (`#0B1220`, `#334155` border) for crisp separation on both light and dark Chrome toolbars.
- High-contrast Ice White geometric "M" mask-lock monogram + Electric Cobalt dock-lock base bar + top-right Cobalt/Emerald protection notch.
- Deterministic PNG rasterization (`16/32/48/128`) via `python tools/generate_icons.py`.
- Shared across extension icons, `popup.html`, `options.html`, `onboarding.html`, `playground/index.html`, `dist/site/` favicon, and store showcase assets.

## 3. Layout, Typography & Zero-Cloud Rules
- **Radii**: Concentric `14px` outer cards (`--md-r-out`) and `8px` inner controls (`--md-r-in`).
- **Accessibility**: WCAG AA contrast >= 4.5:1 across dark and light themes; `0` horizontal overflow at `360px`, `390px`, `1280px`, `1440px`.
- **Popup & Navigation**: Single-line `flex-nowrap` status header with ellipsis; 5-tab sidebar in `options.html`; 1-line plain-language explanations under every mode and rule.
- **DOM & Security**: Zero external CDNs, zero `innerHTML`/`eval`, pure `createElement` + `textContent`.
