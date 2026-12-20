---
name: "Bangalore Restaurant Finder"
description: "A warm, calm, dark-mode-only editorial utility design system for discovering Bangalore restaurants with high contrast and scannable hierarchy."
---

## Overview

Bangalore Restaurant Finder is designed to feel like a warm, unhurried evening at a great neighbourhood restaurant—calm, appetising, and effortless to scan. The aesthetic pairs deep espresso-charcoal surfaces with crisp cream typography and a restrained coral accent reserved strictly for primary actions, selected states, and keyboard focus rings.

The system is **dark-mode only**, relying on subtle tonal surface steps and thin `1px` borders rather than heavy drop shadows, gradients, glassmorphism, or neon glows. Every interactive control meets a minimum `44px` touch target and WCAG AA contrast, and colour is never used alone to carry meaning.

## Colors

The palette is anchored in warm dark neutrals (`#121110` ground, `#1C1A19` cards, `#272422` inputs) with warm cream text (`#F5F1EC`) and muted stone secondary text (`#B5ADA5`).

- **Coral (`#FF6B5E`)**: Used exclusively for the primary submit button, selected filter states, and visible focus rings, always paired with `#121110` dark text.
- **Amber (`#F5B841`)**: Used for rating stars, warnings, and delivery-only status indicators.
- **Muted Blue (`#7FB2E5`)**: Used for informational notices and dietary caveats.

```yaml
colors:
  primary: "#FF6B5E"
  on-primary: "#121110"
  surface: "#121110"
  on-surface: "#F5F1EC"
  on-surface-variant: "#B5ADA5"
  surface-container-low: "#171514"
  surface-container: "#1C1A19"
  surface-container-high: "#272422"
  surface-tint: "#23201E"
  outline: "#3A3532"
  outline-subtle: "#2E2A27"
  amber: "#F5B841"
  on-amber: "#121110"
  amber-surface: "#292216"
  info: "#7FB2E5"
  on-info: "#121110"
  info-surface: "#1A232D"
```

## Typography

Headings use **Outfit** for geometric warmth and clear hierarchy. All body copy, form controls, and metadata use **Inter** with a minimum `16px` body size for comfortable reading in low-light environments. Numeric ratings, vote counts, and prices use `tabular-nums`.

```yaml
typography:
  headline-lg:
    fontFamily: "Outfit"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 40px
    letterSpacing: -0.5px
  headline-lg-mobile:
    fontFamily: "Outfit"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Outfit"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-sm:
    fontFamily: "Outfit"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Inter"
    fontSize: 18px
    fontWeight: 400
    lineHeight: 28px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  label-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.2px
```

## Layout & Spacing

Desktop (`1440px`) uses a centered `max-w-7xl` container with a slim top header and a two-column split: a sticky `380px` left preferences panel and a fluid right results column separated by a `32px` gutter. On mobile, the layout collapses to a single column with the preferences form first and results below. Spacing follows a strict `4px`/`8px` grid.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
  2xl: 48px
```

## Elevation & Depth

Depth is communicated strictly through surface luminance steps (`#121110` → `#1C1A19` → `#272422`) and crisp `1px` `#3A3532` borders. Do not use heavy box shadows, gradients, backdrop blurs, or neon glows. The #1 ranked recommendation card distinguishes itself through slightly brighter border emphasis or subtle inner highlight, never a heavy shadow or neon ring.

## Shapes

Cards use generous `16px` corners (`rounded-card`), while form inputs, textareas, and buttons use `10px` corners (`rounded-input`). Filter chips and status badges use pill (`9999px`) or `10px` corners depending on density, maintaining consistent visual nesting.

```yaml
rounded:
  sm: 6px
  input: 10px
  DEFAULT: 10px
  card: 16px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are subtle and immediate (`120ms` ease-out) on color, border, and focus ring changes. No layout-shifting animations, no pulsing dots, and full respect for `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
```

## Voice & Content Strategy

Copy is warm, plain-spoken, and honest about data limitations. Sentence case is used across headings, form labels, and buttons. Ratings appear as `★ 4.4 (1,830 votes)`, costs as `₹900 for two`, and missing fields explicitly state `Not rated` or `Cost not listed`.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
